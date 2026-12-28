using System.Diagnostics;
using System.Runtime.InteropServices;
using HapticBridge.Core.Spatial;

// Controlled application using OpenAL Soft ALC_SOFT_loopback. No interception of another application.
internal static class OpenAlFixture
{
    private const string Library = "libopenal.so.1";
    [DllImport(Library)] static extern nint alcLoopbackOpenDeviceSOFT(nint name);
    [DllImport(Library)] static extern nint alcCreateContext(nint device, int[] attributes);
    [DllImport(Library)] static extern byte alcMakeContextCurrent(nint context);
    [DllImport(Library)] static extern void alcDestroyContext(nint context);
    [DllImport(Library)] static extern byte alcCloseDevice(nint device);
    [DllImport(Library)] static extern void alcRenderSamplesSOFT(nint device, [Out] short[] samples, int frames);
    [DllImport(Library)] static extern void alGenBuffers(int count, out uint buffer);
    [DllImport(Library)] static extern void alGenSources(int count, out uint source);
    [DllImport(Library)] static extern void alBufferData(uint buffer, int format, short[] samples, int size, int rate);
    [DllImport(Library)] static extern void alSourcei(uint source, int parameter, int value);
    [DllImport(Library)] static extern void alSource3f(uint source, int parameter, float x, float y, float z);
    [DllImport(Library)] static extern void alSourcePlay(uint source);
    [DllImport(Library)] static extern void alDeleteSources(int count, ref uint source);
    [DllImport(Library)] static extern void alDeleteBuffers(int count, ref uint buffer);
    [DllImport(Library)] static extern int alGetError();

    internal static async Task Render(string root)
    {
        var game = Game.Manual(Path.Combine(root, "openal.exe"));
        var profile = new ProfileStore(root).Load(game.Id) ?? throw new InvalidDataException("Missing fixture profile");
        await using var cache = new Observations(Path.Combine(root, "cache"), game);
        nint device = alcLoopbackOpenDeviceSOFT(0);
        if (device == 0) throw new IOException("ALC_SOFT_loopback unavailable");
        nint context = alcCreateContext(device, [0x1007, 48000, 0x1990, 0x1501, 0x1991, 0x1402, 0]);
        try
        {
            if (context == 0 || alcMakeContextCurrent(context) == 0) throw new IOException("Stereo PCM16 context failed");
            short[] tone = new short[4800], input = new short[480], output = new short[480];
            for (int i = 0; i < tone.Length; i++) tone[i] = (short)(12000 * Math.Sin(Math.Tau * 90 * i / 48000));
            alGenBuffers(1, out uint buffer);
            alBufferData(buffer, 0x1101, tone, tone.Length * 2, 48000);
            foreach (int side in new[] { -1, 1 })
            {
                alGenSources(1, out uint source);
                alSourcei(source, 0x1009, (int)buffer);
                alSource3f(source, 0x1004, side, 0, 0);
                alSourcePlay(source);
                var engine = new SpatialEngine(profile);
                double left = 0, right = 0;
                for (int block = 0; block < 24; block++)
                {
                    alcRenderSamplesSOFT(device, input, 240);
                    engine.Render(input, output);
                    cache.Offer(engine.Features, input, Environment.TickCount64);
                    for (int i = 0; i < 480; i += 2) { left += Math.Abs((int)output[i]); right += Math.Abs((int)output[i + 1]); }
                }
                alDeleteSources(1, ref source);
                if (alGetError() != 0 || (right - left) * side <= 0) throw new IOException("OpenAL routing mismatch");
                Console.WriteLine($"OpenAL source x={side}, absolute PCM sums L={left} R={right}");
            }
            alDeleteBuffers(1, ref buffer);
        }
        finally
        {
            alcMakeContextCurrent(0);
            if (context != 0) alcDestroyContext(context);
            alcCloseDevice(device);
        }
    }

    private sealed class FixtureWorker(double width) : IProfilerWorker
    {
        int turn;
        public long PeakBytes => 0;
        public Task Start(string path, CancellationToken stop) => Task.CompletedTask;
        public Task<string> Ask(string system, string evidence, object schema, CancellationToken stop) =>
            Task.FromResult(++turn switch
            {
                1 => """{"first":"spectrum","second":"compare","skill":"acoustics"}""",
                2 => """{"tool":"voice","index":42,"width":1,"carrierHz":99}""",
                3 when evidence.Contains("Rejected") => System.Text.Json.JsonSerializer.Serialize(new { tool = "voice", index = 1, width, carrierHz = 82 }),
                4 when evidence.Contains("pass attack") => """{"action":"activate"}""",
                _ => throw new InvalidDataException("Incomplete feedback")
            });
        public ValueTask DisposeAsync() => ValueTask.CompletedTask;
    }

    internal static async Task Run()
    {
        var work = Directory.CreateTempSubdirectory();
        try
        {
            string root = work.FullName;
            string exe = Path.Combine(root, "openal.exe");
            File.Copy(Path.Combine(AppContext.BaseDirectory, "SpatialLab"), exe);
            foreach (string name in new[] { "SpatialLab.dll", "SpatialLab.runtimeconfig.json", "SpatialLab.deps.json", "HapticBridge.Core.dll" })
                File.Copy(Path.Combine(AppContext.BaseDirectory, name), Path.Combine(root, name));
            var catalog = new Catalog(root);
            catalog.Change(Game.Manual(exe), false);
            Game game = catalog.Manual().Single();
            using var gate = new PlayGate();
            var store = new ProfileStore(root);
            foreach (double width in new[] { .91, .97 })
            {
                gate.Observe(false);
                await gate.Profile(async token => await new Profiler(root, game, "", Console.WriteLine, () => new FixtureWorker(width)).Run(token));
                if (Directory.EnumerateFiles(Path.Combine(root, "cache"), "*.hbobs").Any()) throw new IOException("Unprocessed fixture samples");
                await gate.Barrier();
                var start = new ProcessStartInfo(exe) { UseShellExecute = false };
                start.Environment["DOTNET_ROOT"] = Path.GetFullPath(Path.Combine(RuntimeEnvironment.GetRuntimeDirectory(), "../../.."));
                start.ArgumentList.Add("openal-render"); start.ArgumentList.Add(root);
                using var child = Process.Start(start)!;
                gate.Observe(true);
                await child.WaitForExitAsync();
                if (child.ExitCode != 0 || !Directory.EnumerateFiles(Path.Combine(root, "cache"), "*.hbobs").Any())
                    throw new IOException("Controlled game did not capture an attack");
                if (width == .91)
                {
                    // Independent session after the controlled launch holdoff expires.
                    await Task.Delay(TimeSpan.FromSeconds(30));
                }
            }
            var backup = store.Load(game.Id, true)!;
            if (backup.Voices[1].Width != .91 || store.Load(game.Id)!.Voices[1].Width != .97) throw new IOException("Wrong generation");
            store.Save(game.Id, backup);
            Console.WriteLine("PASS mock profiling → OpenAL loopback → incremental commit → cleanup → relaunch → restore");
        }
        finally { work.Delete(true); }
    }
}
