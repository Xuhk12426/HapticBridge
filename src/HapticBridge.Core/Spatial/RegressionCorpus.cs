namespace HapticBridge.Core.Spatial;

// Held-out deterministic signal/event cases. This validates declared software
// behavior, not real-world recognition accuracy or physical tactile perception.
public static class RegressionCorpus
{
    public readonly record struct Score(double Left, double Right, int Peak, double Final);
    private static Score Measure(SpatialProfile profile, double leftHz, double rightHz, bool moving = false, bool metadata = false)
    {
        var engine = new SpatialEngine(profile);
        var input = new short[480];
        var output = new short[480];
        double l = 0, r = 0, end = 0;
        int peak = 0;
        for (int block = 0; block < 100; block++)
        {
            double pan = moving ? (block < 12 ? -1 : 1) : 1;
            for (int i = 0; i < 240; i++)
            {
                double t = (block * 240 + i) / 48000d;
                input[i * 2] = block >= 24 || leftHz == 0 || metadata ? (short)0 :
                    (short)(11000 * Math.Sin(Math.Tau * leftHz * t) * (moving && pan > 0 ? 0 : 1));
                input[i * 2 + 1] = block >= 24 || rightHz == 0 || metadata ? (short)0 :
                    (short)(11000 * Math.Sin(Math.Tau * rightHz * t) * (moving && pan < 0 ? 0 : 1));
            }
            Emitter[] events = metadata && block < 24 ?
                [new("cue", 1, block == 0 ? Phase.Start : Phase.Update, block * 5, Sound.Impact, pan, 1, .4, "fixture")] : [];
            engine.Render(input, output, events, block * 5);
            for (int i = 0; i < 480; i += 2)
            {
                if (block < 24) { l += Math.Abs((int)output[i]); r += Math.Abs((int)output[i + 1]); }
                if (block >= 95) end += Math.Abs((int)output[i]) + Math.Abs((int)output[i + 1]);
                peak = Math.Max(peak, Math.Max(Math.Abs((int)output[i]), Math.Abs((int)output[i + 1])));
            }
        }
        return new(l, r, peak, end);
    }

    public static string Check(SpatialProfile candidate, SpatialProfile baseline)
    {
        var current = candidate with { Strength = .35 };
        var old = baseline with { Strength = .35 };
        var cases = new[] {
            ("left 65Hz", 65d, 0d, false, false, -1),
            ("right 117Hz", 0d, 117d, false, false, 1),
            ("left 230Hz", 230d, 0d, false, false, -1),
            ("right 410Hz", 0d, 410d, false, false, 1),
            ("overlap 65/117Hz", 65d, 117d, false, false, 0),
            ("moving acoustic", 90d, 90d, true, false, 0),
            ("moving cue", 0d, 0d, true, true, 0)
        };
        foreach (var (name, left, right, moving, metadata, direction) in cases)
        {
            var b = Measure(old, left, right, moving, metadata);
            var a = Measure(current, left, right, moving, metadata);
            if (a.Peak > 5600) throw new InvalidDataException("Clipping in " + name);
            // Protect previously meaningful outputs. Quiet baselines never force
            // a candidate to create vibrations in an ambiguous signal.
            double oldTotal = b.Left + b.Right, newTotal = a.Left + a.Right;
            if (oldTotal > 120000 && newTotal < oldTotal * .55)
                throw new InvalidDataException("Lost previously working effect: " + name);
            if (direction != 0 && oldTotal > 120000)
            {
                double wanted = direction < 0 ? a.Left : a.Right, unwanted = direction < 0 ? a.Right : a.Left;
                double previousWanted = direction < 0 ? b.Left : b.Right, previousUnwanted = direction < 0 ? b.Right : b.Left;
                if (previousUnwanted < previousWanted * .35 && unwanted > wanted * .55)
                    throw new InvalidDataException("Directional leakage in " + name);
            }
            if (a.Final > Math.Max(1500, b.Final * 1.5 + 250))
                throw new InvalidDataException("Excess release tail in " + name);
        }
        return $"{cases.Length} held-out directional, overlap, sustained and moving-event cases";
    }
}
