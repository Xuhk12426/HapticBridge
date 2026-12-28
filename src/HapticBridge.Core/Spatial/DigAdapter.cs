using System.Globalization;
using System.Text;

namespace HapticBridge.Core.Spatial;

/// <summary>Private Minetest devtest adapter. Install only in a disposable, offline world.</summary>
public static class DigAdapter
{
    // Kept verbatim so already-installed V1 worlds can be recognized and migrated safely.
    private const string ScriptV1 = """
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

    // V2 adds privacy-preserving listener lifecycle/orientation telemetry. It keeps the
    // V1 dig marker for readers that have not yet updated.
    private const string ScriptV2 = """
        local tracked = nil
        local last_yaw, last_pitch = 0, 0
        local last_emit = 0
        local function emit(phase, player)
            local yaw = player:get_look_horizontal()
            local pitch = player:get_look_vertical()
            minetest.log("action", string.format("HB_PLAYER_V2 %s %.5f %.5f", phase, yaw, pitch))
            last_yaw, last_pitch = yaw, pitch
        end
        minetest.register_on_joinplayer(function(player)
            if tracked then return end
            tracked = player
            last_emit = minetest.get_us_time()
            emit("START", player)
            local pos = player:get_pos()
            local yaw = player:get_look_horizontal()
            local cue = {x=pos.x+math.cos(yaw), y=pos.y+1, z=pos.z+math.sin(yaw)}
            minetest.sound_play("soundstuff_mono", {pos=cue, gain=0.5, max_hear_distance=16})
            minetest.log("action", "HB_CUE_V1 1.00000")
        end)
        minetest.register_globalstep(function()
            if not tracked or not tracked:is_player() then return end
            local now = minetest.get_us_time()
            if now - last_emit < 250000 then return end
            last_emit = now
            local yaw = tracked:get_look_horizontal()
            local pitch = tracked:get_look_vertical()
            if math.abs(yaw-last_yaw) > 0.015 or math.abs(pitch-last_pitch) > 0.015 then
                emit("UPDATE", tracked)
            end
        end)
        minetest.register_on_leaveplayer(function(player)
            if player == tracked then
                emit("STOP", player)
                tracked = nil
            end
        end)
        local last_dig = 0
        minetest.register_on_dignode(function(pos, node, player)
            if not player or not player:is_player() then return end
            local now = minetest.get_us_time()
            if now - last_dig < 50000 then return end
            last_dig = now
            local p = player:get_pos()
            local x, z = pos.x - p.x, pos.z - p.z
            local radius = math.sqrt(x*x + z*z)
            if radius < 0.01 then return end
            local yaw = player:get_look_horizontal()
            local pan = (x*math.cos(yaw) + z*math.sin(yaw)) / radius
            minetest.log("action", string.format("HB_DIG_V1 %.5f", pan))
        end)
        """;

    private const string StageName = ".hb-stage";
    private const string RemovingName = ".hb-removing";
    private const string PendingName = ".hb-next";
    private const string PreviousName = ".hb-previous";

    public static string Manage(string world, string operation)
    {
        var root = new DirectoryInfo(Path.GetFullPath(world));
        for (var p = root; p != null; p = p.Parent)
            if (p.Exists && p.Attributes.HasFlag(FileAttributes.ReparsePoint))
                throw new IOException("Linked path");
        var settings = new FileInfo(Path.Combine(root.FullName, "world.mt"));
        if (!settings.Exists || settings.Length > 65536 || settings.LinkTarget != null ||
            !File.ReadLines(settings.FullName).Any(line => line.Trim() == "gameid = devtest"))
            throw new InvalidDataException("Expected a private devtest world");
        var mods = new DirectoryInfo(Path.Combine(root.FullName, "worldmods"));
        if (!mods.Exists || mods.Attributes.HasFlag(FileAttributes.ReparsePoint))
            throw new IOException("Expected existing local worldmods directory");
        var target = Path.Combine(mods.FullName, "hapticbridge");

        if (operation == "recover") return Recover(mods, target);
        if (operation is "install" or "remove") Recover(mods, target);

        if (operation == "install")
        {
            if (Directory.Exists(target))
            {
                var version = VersionOf(target);
                if (version == 2) return "Already installed HB spatial V2";
                if (version != 1) throw new IOException("Mod conflict. Leave it intact for manual review.");
                MigrateV1(target);
                return "Migrated HB_DIG_V1 to HB spatial V2";
            }
            if (File.Exists(target)) throw new IOException("Mod path is a file");
            var stage = Path.Combine(mods.FullName, StageName);
            if (File.Exists(stage) || Directory.Exists(stage))
                throw new IOException("Interrupted install exists. Run recover first.");
            Directory.CreateDirectory(stage);
            WriteDurable(Path.Combine(stage, "init.lua"), ScriptV2);
            if (VersionOf(stage) != 2) throw new IOException("Staging verification failed");
            Directory.Move(stage, target);
            return "Installed HB spatial V2";
        }

        if (!Directory.Exists(target))
        {
            if (operation == "verify") return "Not installed";
            if (operation == "remove") return "Already removed";
            throw new ArgumentException("Unknown operation");
        }
        var current = VersionOf(target);
        if (current == 0) throw new IOException("Mod changed. Leave it intact for manual review.");
        if (operation == "verify") return current == 2 ? "Verified HB spatial V2" : "Verified HB_DIG_V1 (migration available)";
        if (operation != "remove") throw new ArgumentException("Unknown operation");

        var removing = Path.Combine(mods.FullName, RemovingName);
        if (Directory.Exists(removing) || File.Exists(removing))
            throw new IOException("Interrupted removal exists. Run recover first.");
        Directory.Move(target, removing);
        try
        {
            if (VersionOf(removing) != current) throw new IOException("Changed during removal");
            File.Delete(Path.Combine(removing, "init.lua"));
            Directory.Delete(removing);
        }
        catch
        {
            if (!Directory.Exists(target) && Directory.Exists(removing)) Directory.Move(removing, target);
            throw;
        }
        return "Removed HB spatial adapter";
    }

    private static string Recover(DirectoryInfo mods, string target)
    {
        var stage = Path.Combine(mods.FullName, StageName);
        var removing = Path.Combine(mods.FullName, RemovingName);
        foreach (string dir in new[]{stage,removing,target})
        {
            var info=new DirectoryInfo(dir);
            if (File.Exists(dir) || info.LinkTarget!=null || info.Exists && info.Attributes.HasFlag(FileAttributes.ReparsePoint))
                throw new IOException("Recovery paths must be ordinary directories.");
        }

        if (Directory.Exists(stage))
        {
            if (VersionOf(stage) != 2) throw new IOException("Unknown staged adapter. Leave it intact.");
            if (!Directory.Exists(target)) Directory.Move(stage, target);
            else if (VersionOf(target) is 1 or 2) DeleteOwnedDirectory(stage);
            else throw new IOException("Target changed. Leave staged adapter intact.");
        }
        if (Directory.Exists(removing))
        {
            if (VersionOf(removing) == 0)
            {
                if (Directory.EnumerateFileSystemEntries(removing).Any())
                    throw new IOException("Changed removal backup. Leave it intact.");
                Directory.Delete(removing);
            }
            else
            {
            if (!Directory.Exists(target)) Directory.Move(removing, target);
            else if (VersionOf(target) is 1 or 2) DeleteOwnedDirectory(removing);
            else throw new IOException("Target changed. Leave removal backup intact.");
            }
        }

        if (Directory.Exists(target))
        {
            var current = VersionOf(target);
            var pending = Path.Combine(target, PendingName);
            var previous = Path.Combine(target, PreviousName);
            bool restoringMissing=current==0 && !File.Exists(Path.Combine(target,"init.lua")) &&
                VersionOfFile(previous)==1 && Directory.EnumerateFileSystemEntries(target)
                    .All(entry=>Path.GetFileName(entry) is PendingName or PreviousName);
            if(current==0 && !restoringMissing)throw new IOException("Target changed. Preserve backup for manual review.");
            if (File.Exists(pending))
            {
                if (FileInfoSafe(pending) && File.ReadAllText(pending) == ScriptV2) File.Delete(pending);
                else throw new IOException("Unknown pending file. Leave it intact.");
            }
            if (File.Exists(previous))
            {
                if (!FileInfoSafe(previous) || VersionOfFile(previous) == 0)
                    throw new IOException("Unknown migration backup. Leave it intact.");
                var init = Path.Combine(target, "init.lua");
                if (current == 0 && !File.Exists(init)) File.Move(previous, init);
                else File.Delete(previous);
            }
            else if (current == 0) throw new IOException("Target changed. Leave it intact.");
        }
        return "Recovery complete";
    }

    private static void MigrateV1(string target)
    {
        var init = Path.Combine(target, "init.lua");
        var pending = Path.Combine(target, PendingName);
        var previous = Path.Combine(target, PreviousName);
        if (File.Exists(pending) || File.Exists(previous))
            throw new IOException("Interrupted migration exists. Run recover first.");
        WriteDurable(pending, ScriptV2);
        WriteDurable(previous, ScriptV1);
        try
        {
            File.Move(pending, init, overwrite: true);
            if (VersionOf(target) != 2) throw new IOException("Atomic migration verification failed");
            File.Delete(previous);
        }
        catch
        {
            // The previous file remains available to the explicit recovery operation.
            throw;
        }
    }

    private static void WriteDurable(string path, string contents)
    {
        using var stream = new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.None,
            4096, FileOptions.WriteThrough);
        var bytes = Encoding.UTF8.GetBytes(contents);
        stream.Write(bytes);
        stream.Flush(flushToDisk: true);
    }

    private static bool FileInfoSafe(string path)
    {
        var info = new FileInfo(path);
        return info.Exists && info.LinkTarget == null && info.Length < 8192;
    }

    private static int VersionOfFile(string path)
    {
        if (!FileInfoSafe(path)) return 0;
        string source = File.ReadAllText(path);
        return source == ScriptV2 ? 2 : source == ScriptV1 ? 1 : 0;
    }

    private static int VersionOf(string directory)
    {
        var info = new DirectoryInfo(directory);
        if (!info.Exists || info.LinkTarget != null || info.Attributes.HasFlag(FileAttributes.ReparsePoint)) return 0;
        bool foundInit = false;
        foreach (string entry in Directory.EnumerateFileSystemEntries(directory))
        {
            string name = Path.GetFileName(entry);
            if (name == "init.lua") foundInit = true;
            else if (name is not (PendingName or PreviousName)) return 0;
            else if (VersionOfFile(entry)!=(name==PendingName?2:1)) return 0;
        }
        return foundInit ? VersionOfFile(Path.Combine(directory, "init.lua")) : 0;
    }

    private static void DeleteOwnedDirectory(string directory)
    {
        if (VersionOf(directory) == 0) throw new IOException("Changed adapter directory. Leave it intact.");
        File.Delete(Path.Combine(directory, "init.lua"));
        Directory.Delete(directory);
    }

    public static double Parse(string message)
    {
        const string marker = "HB_DIG_V1 ";
        if (message.StartsWith(marker, StringComparison.Ordinal) && message.Length <= 24 &&
            double.TryParse(message.AsSpan(marker.Length), NumberStyles.Float, CultureInfo.InvariantCulture, out var pan)
            && double.IsFinite(pan) && pan is >= -1 and <= 1) return pan;
        throw new InvalidDataException("Invalid dig direction");
    }

    internal static bool TryParseLive(string text, long sequence, long observedAt, out Emitter emitter)
    {
        emitter = default;
        int start = text.IndexOf("HB_PLAYER_V2 ", StringComparison.Ordinal);
        if (start >= 0)
        {
            string[] parts = text[start..].Trim().Split(' ', StringSplitOptions.RemoveEmptyEntries);
            if (parts.Length != 4 || !double.TryParse(parts[2], NumberStyles.Float, CultureInfo.InvariantCulture, out double yaw) ||
                !double.TryParse(parts[3], NumberStyles.Float, CultureInfo.InvariantCulture, out double pitch) ||
                !double.IsFinite(yaw) || !double.IsFinite(pitch) || yaw is < -2 * Math.PI or > 2 * Math.PI ||
                pitch is < -Math.PI / 2 or > Math.PI / 2) return false;
            Phase phase = parts[1] switch { "START" => Phase.Start, "UPDATE" => Phase.Update, "STOP" => Phase.Stop, _ => (Phase)(-1) };
            if ((int)phase < 0) return false;
            emitter = new("player.orientation", 1, phase, observedAt, Sound.Unknown, null, 1, 0,
                "Minetest.devtest.listener-v2", Version: 1, ListenerYawRadians: yaw, ListenerPitchRadians: pitch);
            return true;
        }
        start = text.IndexOf("HB_CUE_V1 ", StringComparison.Ordinal);
        if (start >= 0 && text.Contains("ACTION[Server]", StringComparison.OrdinalIgnoreCase))
        {
            try
            {
                double pan = ParseCue(text[start..]);
                emitter = new("cue", sequence, Phase.Start, observedAt, Sound.Impact, pan, 1, .45,
                    "Minetest.devtest.cue-v2");
                return true;
            }
            catch (InvalidDataException) { return false; }
        }
        start = text.IndexOf("HB_DIG_V1 ", StringComparison.Ordinal);
        if (start < 0 || !text.Contains("ACTION[Server]", StringComparison.OrdinalIgnoreCase)) return false;
        try
        {
            double pan = Parse(text[start..]);
            emitter = new("dig", sequence, Phase.Start, observedAt, Sound.Dig, pan, 1, .16, "HB_DIG_V1");
            return true;
        }
        catch (InvalidDataException) { return false; }
    }

    private static double ParseCue(string message)
    {
        const string marker = "HB_CUE_V1 ";
        if (message.StartsWith(marker, StringComparison.Ordinal) && message.Length <= 24 &&
            double.TryParse(message.AsSpan(marker.Length), NumberStyles.Float, CultureInfo.InvariantCulture, out var pan) &&
            double.IsFinite(pan) && pan is >= -1 and <= 1) return pan;
        throw new InvalidDataException("Invalid cue direction");
    }
}
