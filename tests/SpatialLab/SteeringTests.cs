using System.Diagnostics;
using HapticBridge.Core.Spatial;

static class SteeringTests
{
    public static void Run()
    {
        void Require(bool valid, string what) { if (!valid) throw new Exception(what); }
        var p = SpatialProfile.Universal;
        var rightCue = DiagnosticLab.Render(p, new short[480 * 20], 1);
        var peaks = DiagnosticLab.Peaks(rightCue.Output);
        Require(peaks.Left == 0 && peaks.Right > 0, "Lab event should drive the right channel only");
        Require(DiagnosticLab.Peaks([short.MinValue, 1]) == (32768, 1), "Meter signed range");
        var route = p.Graph!.Routes[0];
        foreach (var bad in new[]{route with{Voice=99},route with{Source=(SourceBand)80},route with{Minimum=double.NaN},
                route with{Match=Sound.Music},route with{EventId="dig"},route with{AttackMs=0}})
        {
            try { new SpatialEngine(p with { Graph = new([bad]) }); throw new Exception("Bad route accepted"); }
            catch (InvalidDataException) { }
        }
        try { new SpatialEngine(p with { Graph = new(Enumerable.Repeat(route, 17).ToArray()) }); throw new Exception("Excess routes"); }
        catch (InvalidDataException) { }
        var old = new SpatialEngine(SpatialProfile.Default);
        var engine = new SpatialEngine(p);
        var mono = new SpatialEngine(p with { Graph = p.Graph with { Device = Projection.Mono } });
        short[] data = new short[480], output = new short[480];
        double error = 0;
        for (int j = 0; j <= 20; j++)
        {
            double pan = j / 10d - 1;
            for (int b = 0; b < 20; b++)
            {
                for (int i = 0; i < 240; i++)
                {
                    double x = 12000 * Math.Sin(Math.Tau * 90 * (b * 240 + i) / 48000);
                    data[i * 2] = (short)(x * Math.Sqrt((1 - pan) / 2)); data[i * 2 + 1] = (short)(x * Math.Sqrt((1 + pan) / 2));
                }
                engine.Render(data, output);
                mono.Render(data, output);
                Require(output[200] == output[201], "mono output");
            }
            error += Math.Abs(pan - engine.Features[0].Pan);
        }
        Require(error / 21 < .05, "motion error");
        SpatialEvent baseline = default;
        for (int b = 0; b < 30; b++)
        {
            for (int i = 0; i < 240; i++)
            {
                data[i * 2] = (short)(12000 * Math.Sin(Math.Tau * 82 * (240 * b + i) / 48000));
                data[i * 2 + 1] = (short)(12000 * Math.Sin(Math.Tau * 310 * (240 * b + i) / 48000));
            }
            engine.Render(data, output); baseline = old.Render(data, output);
        }
        Console.WriteLine($"Pan MAE {error / 21:F4}, simultaneous v1 {baseline.Pan:F3} v2 {engine.Features[0].Pan:F3}/{engine.Features[1].Pan:F3}");
        Require(engine.Features[0].Pan < -.55 && engine.Features[1].Pan > .55, "overlap");
        for (int i = 0; i < 240; i++) data[i * 2 + 1] = (short)-data[i * 2];
        for (int i = 0; i < 30; i++) engine.Render(data, output);
        Require(engine.Features[0].Direct < .02, "anti-phase confidence");
        var random = new Random(71);
        double direct = 0;
        for (int i = 0; i < 200; i++)
        {
            for (int j = 0; j < data.Length; j++) data[j] = (short)random.Next(-7000, 7000);
            engine.Render(data, output); direct += engine.Features[3].Direct;
        }
        Require(direct / 200 < .4, "diffuse field");
        var e = new Emitter("dig", 7, Phase.Start, 0, Sound.Dig, 1, 1, .2, "fixture");
        Array.Clear(data);
        engine = new(p);
        engine.Render(data, output, [e], 0);
        Require(output.Where((_, i) => i % 2 == 0).All(x => x == 0) && output.Max() > 500, "event right");
        for (int i = 1; i <= 60; i++) engine.Render(data, output, [], i * 5);
        Require(output.Max() < 3, "stale event release");
        foreach (var kind in new[] { Sound.Music, Sound.Dialogue })
        {
            engine.Render(data, output, [e with { Category = kind, Milliseconds = 310 }], 310);
            Require(output.Max() < 3, "irrelevant metadata");
        }
        var arbitration = new NativePriority();
        Require(!arbitration.Observe([1, -2, 8], 0) && arbitration.Observe([9], 1) && arbitration.Active(300) && !arbitration.Active(301), "native hold");
        foreach (var profile in new[] { SpatialProfile.Default, p })
        {
            engine = new(profile); var sample = DiagnosticLab.Motion(90, true);
            for (int i = 0; i < 200; i++) engine.Render(sample.AsSpan(i * 480, 480), output);
            var clock = Stopwatch.StartNew(); long start = GC.GetAllocatedBytesForCurrentThread();
            for (int i = 0; i < 5000; i++) engine.Render(sample.AsSpan(i % 600 * 480, 480), output);
            long bytes = GC.GetAllocatedBytesForCurrentThread() - start;
            Console.WriteLine($"v{profile.Version} {clock.Elapsed.TotalMicroseconds / 5000:F2} us/block {bytes} allocated bytes over 5000 blocks, diffuse direct {direct / 200:F3}");
            Require(bytes < 512, "hot path allocations");
        }
        Console.WriteLine(Validation.Check(p, p));
    }
}
