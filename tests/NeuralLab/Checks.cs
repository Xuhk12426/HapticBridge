using HapticBridge.Core.Spatial;

internal static class Checks
{
    private static void Require(bool ok, string name)
    {
        if (!ok) throw new InvalidDataException(name);
    }

    public static void Run()
    {
        var profile = SpatialProfile.Universal;
        var direct = new SpatialEngine(profile);
        var observer = new SpatialEngine(profile);
        var replay = new SpatialEngine(profile);
        short[] input = new short[480], output = new short[480], reference = new short[480],
            silence = new short[480], expected = new short[480];
        double[] evidence = new double[TactileEvidence.Length];
        int maxPcmDifference = 0, activeFrames = 0;
        // Same raw input drives independent waveform and observation paths.
        // Mix frequencies, phases, amplitudes, handedness, silence and resets.
        for (int b = 0; b < 120; b++)
        {
            if (b is 0 or 47 or 83)
            {
                direct.Discontinuity();
                observer.Discontinuity();
                replay.Discontinuity();
            }
            for (int i = 0; i < 240; i++)
            {
                double t = (b*240+i)/48000d;
                input[2*i] = b % 7 == 0 ? (short)0 : (short)(15000*Math.Sin(Math.Tau*70*t));
                input[2*i+1] = b % 5 == 0 ? (short)0 : (short)(7000*Math.Sin(Math.Tau*9000*t+.7));
            }
            var copy = input.ToArray();
            direct.Render(input, reference, default, b*5L);
            observer.ObserveTactile(input, evidence);
            Require(TactileEvidence.Valid(evidence), "invalid observer evidence");
            replay.RenderTactile(evidence, output, default, b*5L);
            for(int i=0;i<480;i++)
                maxPcmDifference = Math.Max(maxPcmDifference, Math.Abs((int)reference[i]-output[i]));
            Require(input.SequenceEqual(copy), "private rendering changed listening PCM");
            if (reference.Any(x=>x!=0)) activeFrames++;
        }
        Require(activeFrames > 50, "test failed to activate renderer");
        Require(maxPcmDifference <= 1, "tactile replay differs by more than PCM quantization");
        direct.Discontinuity(); observer.Discontinuity(); replay.Discontinuity();
        direct.Render(silence,reference);
        observer.ObserveTactile(silence,evidence);
        replay.RenderTactile(evidence,output);
        Require(reference.All(v=>v==0) && output.All(v=>v==0), "discontinuity left stale waveform or evidence");
        Require(evidence.All(v=>v==0), "discontinuity left stale analysis");

        // Engine-owned playback ignores unrelated mixed PCM, but retains exact
        // event start/update/stop independently of input activity. Reset clears live voice.
        var primary = profile with { Graph = profile.Graph! with { StereoFallback = false } };
        var engine = new SpatialEngine(primary);
        var engineReference = new SpatialEngine(primary);
        var cue = new Emitter("cue", 1, Phase.Start, 0, Sound.Impact, 1, 1, .5, "test");
        foreach (var phase in new[] { Phase.Start, Phase.Update, Phase.Stop })
        {
            var current = cue with { Phase = phase, Milliseconds = (int)phase*5 };
            engine.Render(input, output, [current], current.Milliseconds);
            engineReference.Render(silence, expected, [current], current.Milliseconds);
            Require(output.SequenceEqual(expected), "engine event affected by mixed audio");
            if (phase==Phase.Start) Require(output.Any(v=>v!=0), "engine cue did not activate");
        }
        var second = cue with { Instance = 2, Milliseconds = 15 };
        engine.Render(input,output,[second],15);
        Require(output.Any(v=>v!=0), "second cue did not activate");
        engine.Discontinuity();
        engine.Render(input,output,default,20);
        Require(output.All(v=>v==0), "stale engine cue after discontinuity");
        var native = new NativePriority();
        Require(!native.Observe([1,-8,8],0) && native.Observe([0,-9],1) &&
            native.Active(300) && !native.Active(301), "native haptics threshold/hold changed");
        Console.WriteLine($"PASS deterministic reference/replay max PCM difference {maxPcmDifference}; listening PCM unchanged");
        Console.WriteLine("PASS fine-bank reset, engine event ownership/discontinuity, native priority threshold/hold; no inference");
    }
}
