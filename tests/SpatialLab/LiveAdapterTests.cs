using HapticBridge.Core.Spatial;

internal static class LiveAdapterTests
{
    private static void Check(bool value, string message)
    {
        if (!value) throw new Exception("Live adapter: " + message);
    }

    public static async Task Run()
    {
        Check(LiveDig.TryParseLine("ACTION[Server]: HB_PLAYER_V2 START 1.25000 -0.20000", 1, 10, out var start) &&
            start.Phase == Phase.Start && start.Version == 1 && start.ListenerYawRadians == 1.25 &&
            start.ListenerPitchRadians == -.2, "listener start and radians");
        Check(LiveDig.TryParseLine("ACTION[Server]: HB_PLAYER_V2 UPDATE 6.10000 0.20000", 2, 11, out var update) &&
            update.Phase == Phase.Update, "wrapped listener yaw");
        Check(LiveDig.TryParseLine("ACTION[Server]: HB_PLAYER_V2 STOP 0.00000 0.00000", 3, 12, out var stop) &&
            stop.Phase == Phase.Stop, "listener stop");
        Check(LiveDig.TryParseLine("ACTION[Server]: HB_CUE_V1 1.00000", 4, 13, out var cue) &&
            cue.Id == "cue" && cue.Pan == 1 && cue.Category == Sound.Impact &&
            cue.Provenance == "Minetest.devtest.cue-v2", "live positioned cue");
        Check(LiveDig.TryParseLine("ACTION[Server]: HB_DIG_V1 -0.75000", 5, 14, out var dig) &&
            dig.Version == 1 && dig.Pan == -.75, "V1 dig compatibility");
        Check(!LiveDig.TryParseLine("ACTION[Server]: HB_PLAYER_V2 START 9 0", 1, 10, out _),
            "reject out-of-range yaw");
        Check(!LiveDig.TryParseLine("CHAT: HB_CUE_V1 1.0", 1, 10, out _),
            "reject markers outside server action log");

        var tmp = Directory.CreateTempSubdirectory();
        try
        {
            using var cancel = new CancellationTokenSource();
            var live = new LiveDig();
            string log = Path.Combine(tmp.FullName, "not-created-yet.log");
            var follower = live.Follow(log, cancel.Token);
            await Task.Delay(100);
            await File.WriteAllTextAsync(log, "");
            await Task.Delay(100);
            await File.AppendAllTextAsync(log, "ACTION[Server]: HB_PLAYER_V2 START 0.75000 -0.10000\n");
            Emitter[] found = [];
            for (int i = 0; i < 100 && found.Length == 0; i++)
            {
                await Task.Delay(10);
                found = live.Drain().ToArray();
            }
            var engine = new SpatialEngine(SpatialProfile.Universal);
            int callbacks = 0, peak = 0;
            var clock = new EventClock(live, (input, events, now) =>
            {
                callbacks++;
                var output = new short[480];
                engine.Render(input, output, events, now);
                peak = Math.Max(peak, DiagnosticLab.Peaks(output).Right);
            });
            await File.AppendAllTextAsync(log, "ACTION[Server]: HB_CUE_V1 1.00000\n");
            for (int n = 0; n < 100 && peak == 0; n++)
            {
                await Task.Delay(10);
                clock.Tick(Environment.TickCount64);
            }
            Check(peak > 0, "event clock drives silence without capture packets");
            long stamp = Environment.TickCount64;
            clock.Submit(new short[480], stamp);
            int before = callbacks;
            clock.Tick(stamp + 5);
            clock.Tick(stamp + 500);
            Check(callbacks == before, "no duplicate while audio active or after release");
            cancel.Cancel();
            try { await follower; } catch (OperationCanceledException) { }
            Check(found.Length == 1 && found[0].Id == "player.orientation", "wait for and tail a fresh server log");
        }
        finally { tmp.Delete(true); }

        var migration = Directory.CreateTempSubdirectory();
        var donor = Directory.CreateTempSubdirectory();
        try
        {
            var mods = migration.CreateSubdirectory("worldmods");
            File.WriteAllText(Path.Combine(migration.FullName, "world.mt"), "gameid = devtest");
            var old = mods.CreateSubdirectory("hapticbridge");
            string v1 = """
                local last = 0
                minetest.register_on_dignode(function(pos, node, player)
                    if not player or not player:is_player() then return end
                    local now = minetest.get_us_time()
                    if now - last < 50000 then return end
                    last = now
                    local p = player:get_pos()
                    local x, z = pos.x - p.x, pos.z - p.z
                    local radius = math.sqrt(x*x + z*z)
                    if radius < 0.01 then return end
                    local yaw = player:get_look_horizontal()
                    local pan = (x*math.cos(yaw) + z*math.sin(yaw)) / radius
                    minetest.log("action", string.format("HB_DIG_V1 %.5f", pan))
                end)
                """;
            File.WriteAllText(Path.Combine(old.FullName, "init.lua"), v1);
            Check(DigAdapter.Manage(migration.FullName, "verify").Contains("V1"), "recognize V1 adapter");

            var donorMods = donor.CreateSubdirectory("worldmods");
            File.WriteAllText(Path.Combine(donor.FullName, "world.mt"), "gameid = devtest");
            DigAdapter.Manage(donor.FullName, "install");
            string pending = Path.Combine(old.FullName, ".hb-next");
            string previous = Path.Combine(old.FullName, ".hb-previous");
            File.Copy(Path.Combine(donorMods.FullName, "hapticbridge", "init.lua"), pending);
            File.WriteAllText(previous, v1);
            Check(DigAdapter.Manage(migration.FullName, "recover").Contains("Recovery"),
                "recover interrupted V1 migration with known sidecars");
            Check(!File.Exists(pending) && !File.Exists(previous) &&
                DigAdapter.Manage(migration.FullName, "verify").Contains("V1"),
                "migration recovery retains working V1 and cleans own staged files");

            Check(DigAdapter.Manage(migration.FullName, "install").Contains("Migrated"),
                "safely migrate V1 to V2");
            Check(DigAdapter.Manage(migration.FullName, "verify").Contains("V2"),
                "migrated adapter validates");
            string target = Path.Combine(mods.FullName, "hapticbridge");
            string removing = Path.Combine(mods.FullName, ".hb-removing");
            Directory.Move(target, removing);
            Check(DigAdapter.Manage(migration.FullName, "recover").Contains("Recovery"),
                "recover an interrupted removal by restoring the adapter");
            Check(DigAdapter.Manage(migration.FullName, "verify").Contains("V2"),
                "interrupted removal did not lose active adapter");
            DigAdapter.Manage(migration.FullName, "remove");
            Check(!mods.EnumerateFileSystemInfos().Any(), "remove only owned adapter files");
            if (!OperatingSystem.IsWindows())
            {
                string outside = Path.Combine(donor.FullName, ".hb-previous");
                File.WriteAllText(outside, v1);
                Directory.CreateSymbolicLink(target, donor.FullName);
                try { DigAdapter.Manage(migration.FullName, "recover"); throw new Exception("Linked recovery accepted"); }
                catch (IOException) { Check(File.Exists(outside), "recovery must not touch linked sidecars"); }
                Directory.Delete(target);
            }
        }
        finally { migration.Delete(true); donor.Delete(true); }
        Console.WriteLine("PASS live adapter V2 protocol, log tail, V1 migration, recovery and removal");
    }
}
