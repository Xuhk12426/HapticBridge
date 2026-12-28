using System.Diagnostics;
using System.Text.Json;
using HapticBridge.Core.Spatial;

static class AdditionalTests
{
    private static void Require(bool value, string detail)
    {
        if (!value) throw new Exception("Additional SpatialLab test failed: " + detail);
    }
    private static short Sine(double phase, double gain = 1) => (short)Math.Clamp(Math.Round(Math.Sin(phase) * gain * 15000), -32768, 32767);
    private static SpatialEvent Render(SpatialEngine engine, short[] input, short[] output, long? ms = null, params Emitter[] events) => engine.Render(input, output, events, ms);

    public static void Run()
    {
        CalibrationPulseFixtures();
        StereoCueFixtures();
        SemanticApproximationFixtures();
        EventLifecycle();
        StrictGraphAndMigration();
        LibraryDedupAndRollback();
        RuntimeBenchmarks();
        Console.WriteLine("PASS independent DSP and SDK tests: delay/matrix limits, moving/mixed fixtures, event updates/stops, strict schema, dedup and rollback");
    }

    private static void CalibrationPulseFixtures()
    {
        var quiet = DiagnosticLab.CalibrationPulse(120, .1, -1);
        var loud = DiagnosticLab.CalibrationPulse(120, .4, -1);
        var right = DiagnosticLab.CalibrationPulse(120, .4, 1);
        var both = DiagnosticLab.CalibrationPulse(120, .4, 0);
        var silent = DiagnosticLab.CalibrationPulse(120, 0, 0);
        Require(loud.Length == 28800 && loud[^1] == 0 && loud[0] == 0 &&
            DiagnosticLab.Peaks(loud.AsSpan(11520)) == (0,0), "bounded pulse has silence tail and starts at zero");
        Require(DiagnosticLab.Peaks(quiet) == (1600, 0) && DiagnosticLab.Peaks(loud) == (6400, 0),
            "pulse strengths preserve relative digital amplitude, inactive grip is zero");
        Require(DiagnosticLab.Peaks(right) == (0, 6400) && DiagnosticLab.Peaks(both) == (6400, 6400) &&
            DiagnosticLab.Peaks(silent) == (0,0), "right/both/silent controls");
        foreach(var hz in new[]{45d,80,120,160,200})
        {
            var pulse=DiagnosticLab.CalibrationPulse(hz,.5,0);
            int rising=0;
            for(int f=720; f<5040; f++)
                if(pulse[(f-1)*2]<=0 && pulse[f*2]>0) rising++;
            Require(Math.Abs(rising-hz*.09) <= 1, "carrier digital frequency is distinguishable");
            Require(DiagnosticLab.Peaks(pulse).Left<=8000, "bounded direct PCM");
        }
        foreach(var invalid in new[]{double.NaN,double.PositiveInfinity,-1,.51})
        {
            try { DiagnosticLab.CalibrationPulse(120,invalid,0); throw new Exception("Invalid pulse accepted."); }
            catch(ArgumentOutOfRangeException) { }
        }
        var rendered=DiagnosticLab.Render(SpatialProfile.Universal with { Strength=.25 },loud);
        Require(rendered.Output.Length==loud.Length && DiagnosticLab.Peaks(rendered.Output).Left>0,
            "spatial pulse runs through production renderer");
        Console.WriteLine("PASS calibration PCM: bounded duration, tail silence, grip isolation, intensity ratios, carrier frequency, invalid strengths and production spatial render");
    }

    private static void StereoCueFixtures()
    {
        var engine = new SpatialEngine(SpatialProfile.Universal); var output = new short[480]; var input = new short[480];
        // A 5-sample right-channel delay at 1.3 kHz supplies phase/coherence evidence without an ILD.
        // It is intentionally ambiguous for left/right and must not become fabricated direction.
        for (int b = 0; b < 60; b++)
        {
            for (int i = 0; i < 240; i++)
            {
                int n = b * 240 + i;
                input[i * 2] = Sine(Math.Tau * 1300 * n / 48000d, .5);
                input[i * 2 + 1] = Sine(Math.Tau * 1300 * (n - 5) / 48000d, .5);
            }
            engine.Render(input, output);
        }
        var delayed = engine.Features[2];
        Require(Math.Abs(delayed.Pan) < .03, "phase-only binaural delay does not invent an ILD position");
        Require(delayed.Correlation is > .45 and < .9, "known interaural delay is visible in signed coherence");

        // Lt/Rt-style anti-phase surround component is distinguishable from coherent center.
        for (int b = 0; b < 80; b++) for (int i = 0; i < 240; i++)
        {
            int n = b * 240 + i;
            double center = Math.Sin(Math.Tau * 430 * n / 48000d) * 5000;
            double surround = Math.Sin(Math.Tau * 3900 * n / 48000d) * 10000;
            input[2 * i] = (short)(center + surround);
            input[2 * i + 1] = (short)(center - surround);
        }
        for (int b = 0; b < 80; b++) engine.Render(input, output);
        var matrix = engine.Features[3];
        Require(Math.Abs(matrix.Pan) < .08, "matrix encoded anti-phase cue does not claim lateral location");
        Require(matrix.Direct < .2 && matrix.Correlation < -.7, "matrix surround anti-phase cue is retained as low directness");
        Console.WriteLine($"Stereo fixtures: 5-sample ITD pan {delayed.Pan:F3}, coherence {delayed.Correlation:F3}; Lt/Rt high-band direct {matrix.Direct:F3}, correlation {matrix.Correlation:F3}");

        // Moving hard pan sweep should follow only the direction that is present in the stereo signal.
        engine = new(SpatialProfile.Universal);
        double err = 0;
        for (int step = 0; step <= 20; step++)
        {
            double pan = step / 10d - 1;
            for (int b = 0; b < 20; b++)
                for (int i = 0; i < 240; i++)
                {
                    double s = Math.Sin(Math.Tau * 82 * (b * 240 + i) / 48000d) * 12000;
                    input[2 * i] = (short)(s * Math.Sqrt((1 - pan) / 2));
                    input[2 * i + 1] = (short)(s * Math.Sqrt((1 + pan) / 2));
                }
            for (int b = 0; b < 20; b++) engine.Render(input, output);
            err += Math.Abs(engine.Features[0].Pan - pan);
        }
        Require(err / 21 < .06, "moving stereo pan fixture remains bounded");
        Console.WriteLine($"Moving-source pan MAE: {err / 21:F4}");
    }

    private static void SemanticApproximationFixtures()
    {
        var engine = new SpatialEngine(SpatialProfile.Universal); var output = new short[480]; var input = new short[480];
        // Harmonic and amplitude-modulated "voice-like" signal. The test exercises signal handling only.
        for (int b = 0; b < 100; b++)
        {
            for (int i = 0; i < 240; i++)
            {
                int n = b * 240 + i; double envelope = .35 + .65 * Math.Sin(Math.Tau * 4 * n / 48000d) * Math.Sin(Math.Tau * 4 * n / 48000d);
                double voice = envelope * (Math.Sin(Math.Tau * 120 * n / 48000d) + .45 * Math.Sin(Math.Tau * 240 * n / 48000d) + .2 * Math.Sin(Math.Tau * 360 * n / 48000d));
                input[2 * i] = (short)(voice * 6500); input[2 * i + 1] = (short)(voice * 6000);
            }
            engine.Render(input, output);
        }
        double speechLow = engine.Features[0].Energy;
        Require(speechLow > 0 && double.IsFinite(engine.Features[0].Pan), "voice-like harmonic input produces bounded low-band features");

        // Sustained multi-tone bed plus decorrelated low-level noise approximates music/ambience.
        var random = new Random(773);
        for (int b = 0; b < 120; b++)
        {
            for (int i = 0; i < 240; i++)
            {
                int n = b * 240 + i;
                input[2 * i] = (short)(3200 * Math.Sin(Math.Tau * 220 * n / 48000d) + 1400 * Math.Sin(Math.Tau * 440 * n / 48000d) + random.Next(-400, 401));
                input[2 * i + 1] = (short)(3200 * Math.Sin(Math.Tau * 220 * n / 48000d) + 1400 * Math.Sin(Math.Tau * 660 * n / 48000d) + random.Next(-400, 401));
            }
            engine.Render(input, output);
        }
        double diffuseDirect = engine.Features[2].Direct;
        Require(double.IsFinite(diffuseDirect) && diffuseDirect is >= 0 and <= 1, "mixed music-like and diffuse features remain normalized");

        // High-band right transient in the presence of a low centered bed.
        for (int b = 0; b < 30; b++)
        {
            for (int i = 0; i < 240; i++)
            {
                int n = b * 240 + i; double bed = Math.Sin(Math.Tau * 82 * n / 48000d) * 3000;
                double hit = b == 29 && i < 18 ? Math.Sin(Math.Tau * 3900 * n / 48000d) * 12500 : 0;
                input[2 * i] = (short)(bed * .7); input[2 * i + 1] = (short)(bed * .7 + hit);
            }
            engine.Render(input, output);
        }
        var impact = engine.Features[3];
        Require(impact.Energy > 0 && impact.Pan > .05 && impact.Flux >= 0, "mixed impact approximation yields finite high-band evidence");
        Require(output.All(s => Math.Abs((int)s) <= 5600), "spatial output honors profile strength limiter");
        Console.WriteLine($"Mixed audio fixtures: speech-like low energy {speechLow:F4}, ambient direct {diffuseDirect:F3}, impact high pan {impact.Pan:F3} flux {impact.Flux:F4}");
    }

    private static void EventLifecycle()
    {
        var engine = new SpatialEngine(SpatialProfile.Universal); var input = new short[480]; var output = new short[480];
        var start = new Emitter("dig", 501, Phase.Start, 0, Sound.Dig, .9, 1, .9, "fixture");
        Render(engine, input, output, 0, start);
        double r = output.Where((_, i) => i % 2 == 1).Sum(x => Math.Abs((int)x));
        double l = output.Where((_, i) => i % 2 == 0).Sum(x => Math.Abs((int)x));
        Require(r > l, "source start renders right-side event");
        var update = start with { Phase = Phase.Update, Milliseconds = 5, Pan = -.9 };
        for (int tick = 1; tick <= 12; tick++)
            Render(engine, input, output, tick * 5, update with { Milliseconds = tick * 5 });
        r = output.Where((_, i) => i % 2 == 1).Sum(x => Math.Abs((int)x)); l = output.Where((_, i) => i % 2 == 0).Sum(x => Math.Abs((int)x));
        Require(l > r, "same event instance updates its direction");
        var stop = update with { Phase = Phase.Stop, Milliseconds = 65 };
        Render(engine, input, output, 65, stop);
        double peak = 0, tailPeak = 0;
        for (int b = 0; b < 60; b++)
        {
            engine.Render(input, output, ReadOnlySpan<Emitter>.Empty, 70 + b * 5);
            peak = Math.Max(peak, output.Max(s => Math.Abs((int)s)));
            if (b >= 50) tailPeak = Math.Max(tailPeak, output.Max(s => Math.Abs((int)s)));
        }
        Require(peak > tailPeak && tailPeak < 4, $"stop phase releases event route and decays to silence (peak {peak:F1}, tail {tailPeak:F1})");
        Console.WriteLine($"Spatial event lifecycle: updated left {l:F0}, release peak {peak:F0}, tail peak {tailPeak:F0}");
    }

    private static void StrictGraphAndMigration()
    {
        var old = SpatialProfile.Parse("{\"Version\":1,\"Strength\":0.35,\"Voices\":[{\"Match\":\"Impact\",\"Gain\":1,\"Width\":1,\"CarrierHz\":125}]}");
        Require(old.Version == 1 && old.Graph == null, "v1 profile migration remains accepted");
        var profile = SpatialProfile.Universal; string json = JsonSerializer.Serialize(profile, SpatialProfile.Options);
        Require(SpatialProfile.Parse(json).Graph!.Routes.Length == profile.Graph!.Routes.Length, "v2 graph round-trips through strict schema");
        foreach (string malformed in new[]{
            json.Replace("\"Version\":2","\"Version\":2,\"Executable\":\"evil\""),
            json.Replace("\"Source\":\"Low\"","\"Source\":\"UnknownNode\""),
            json.Replace("\"Voice\":0","\"Voice\":999"),
            json.Replace("\"AttackMs\":1","\"AttackMs\":0")})
        {
            bool rejected = false; try { SpatialProfile.Parse(malformed); } catch (Exception e) when (e is InvalidDataException or JsonException) { rejected = true; }
            Require(rejected, "strict profile/graph rejects unknown nodes, unsafe voice indices and invalid envelopes");
        }
        var tooMany = profile with { Graph = profile.Graph with { Routes = Enumerable.Repeat(profile.Graph.Routes[0], 17).ToArray() } };
        bool limit = false; try { tooMany.Validate(); } catch (InvalidDataException) { limit = true; }
        Require(limit, "graph node count is bounded");
        Console.WriteLine("Graph SDK fixtures: v1 read, v2 round-trip, unknown property/node, invalid edge target and node limit rejected");
    }

    private static void LibraryDedupAndRollback()
    {
        string root = Directory.CreateTempSubdirectory("hb-library-tests-").FullName;
        try
        {
            string apps = Path.Combine(root, "steamapps"); Directory.CreateDirectory(apps);
            File.WriteAllText(Path.Combine(apps, "appmanifest_48152.acf"), "\"AppState\" { \"appid\" \"48152\" \"name\" \"Fixture\" \"buildid\" \"10\" \"installdir\" \"Fixture\" }");
            File.WriteAllText(Path.Combine(apps, "appmanifest_48152_copy.acf"), "\"AppState\" { \"appid\" \"48152\" \"name\" \"Duplicate\" \"buildid\" \"10\" \"installdir\" \"Fixture\" }");
            var found = GameLibrary.Steam(root).ToArray();
            Require(found.Length == 1 && found[0].Id == "steam-48152", "duplicate Steam app manifests resolve to one identity");
            var store = new ProfileStore(Path.Combine(root, "profiles"));
            var initial = SpatialProfile.Universal; var edited = initial with { Strength = .6, Graph = initial.Graph! with { Device = Projection.Mono } };
            store.Save(found[0].Id, initial); store.Save(found[0].Id, edited);
            Require(store.Load(found[0].Id)?.Strength == .6, "candidate profile becomes active");
            Require(store.Load(found[0].Id, previous: true)?.Strength == initial.Strength, "rollback backup restores previous known-good profile");
            store.Save(found[0].Id, initial);
            Require(store.Load(found[0].Id)?.Graph?.Device == Projection.Stereo, "saving rollback result restores original graph");
            Console.WriteLine("Library/rollback fixtures: Steam duplicate count 1; profile rollback and restore pass");
        }
        finally { Directory.Delete(root, true); }
    }

    private static void RuntimeBenchmarks()
    {
        var profiles = new[] { SpatialProfile.Default, SpatialProfile.Universal };
        foreach (var profile in profiles)
        {
            var engine = new SpatialEngine(profile); var input = new short[480]; var output = new short[480];
            for (int n = 0; n < 400; n++) FillMixed(input, n);
            for (int n = 0; n < 300; n++) { FillMixed(input, n); engine.Render(input, output); }
            long before = GC.GetAllocatedBytesForCurrentThread(); var sw = Stopwatch.StartNew();
            int blocks = 2500;
            for (int n = 0; n < blocks; n++) { FillMixed(input, n); engine.Render(input, output); }
            sw.Stop(); long bytes = GC.GetAllocatedBytesForCurrentThread() - before;
            Console.WriteLine($"Additional benchmark v{profile.Version}: {sw.Elapsed.TotalMicroseconds / blocks:F1} us/block, {bytes} allocated bytes/2500 blocks");
            Require(bytes < 1024, "bounded DSP hot-path allocations");
        }
    }
    private static void FillMixed(short[] input, int block)
    {
        for (int i = 0; i < 240; i++)
        {
            int n = block * 240 + i; double low = Math.Sin(Math.Tau * 82 * n / 48000d) * 4500;
            double voice = Math.Sin(Math.Tau * 180 * n / 48000d) * 1200;
            double hit = block % 80 == 79 && i < 16 ? Math.Sin(Math.Tau * 3900 * n / 48000d) * 6000 : 0;
            input[2 * i] = (short)(low + voice); input[2 * i + 1] = (short)(low + voice + hit);
        }
    }
}
