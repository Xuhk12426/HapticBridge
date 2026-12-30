using HapticBridge.Core.Spatial;

internal static class Checks
{
    private static void Require(bool ok, string name)
    {
        if (!ok) throw new InvalidDataException(name);
    }

    private sealed class Fake(float value, bool delayed = false, bool miss = false) : ITactileMask
    {
        public bool Delayed => delayed;
        public long Submitted;
        public bool EmptyHistory;
        public void Submit(long sequence, ReadOnlySpan<float> history)
        {
            EmptyHistory = history[..^42].IndexOfAnyExcept(0f) == -1;
            Submitted = sequence;
        }
        public bool TryGet(long sequence, Span<float> gains)
        {
            Require(sequence == Submitted, "mismatched audio hop");
            gains.Fill(value);
            return !miss;
        }
    }

    public static void Run()
    {
        var input = new short[480];
        for (int i = 0; i < 240; i++)
            input[2*i] = input[2*i+1] = (short)(24000*Math.Sin(Math.Tau*80*i/48000));
        var copy = input.ToArray();
        var output = new short[480];
        SpatialEngine Engine(ITactileMask? mask = null) => new(SpatialProfile.Universal, mask);
        var reference = new short[480];
        Engine().Render(input, reference);
        Require(reference.Any(v=>v!=0), "test needs audible haptic source");
        foreach (var value in new[] {1f, -1f, 1.01f, float.NaN, float.PositiveInfinity})
        {
            Engine(new Fake(value)).Render(input,output);
            Require(output.SequenceEqual(reference), "identity or invalid mask fallback");
        }
        Engine(new Fake(0)).Render(input,output);
        Require(output.All(v=>v==0), "zero mask leak");
        var bright = new short[480];
        for (int i=0; i<240; i++) bright[2*i+1] = (short)(20000*Math.Sin(Math.Tau*19000*i/48000));
        Engine().Render(bright,output);
        Require(output.Any(v=>v!=0), "test needs high-detail output");
        Engine(new Fake(0)).Render(bright, output);
        Require(output.All(v=>v==0), "detail bypassed mask");
        var emitter = new Emitter("cue",1,Phase.Start,0,Sound.Impact,1,1,.5,"test");
        Engine(new Fake(0)).Render(input,output,[emitter]);
        Require(output.Any(v=>v!=0), "authored event masked");
        var authored = Engine(new Fake(0,true));
        var eventReference = Engine();
        var silence = new short[480];
        var expected = new short[480];
        foreach (var phase in new[] { Phase.Start, Phase.Update, Phase.Stop })
        {
            var current = emitter with { Phase=phase, Milliseconds=(int)phase*5 };
            eventReference.Render(silence,expected,[current]);
            authored.Render(input,output,[current]);
            Require(output.SequenceEqual(expected), "event delayed or attenuated");
        }
        var fake = new Fake(0,true,true);
        var delayed = Engine(fake);
        delayed.Render(input,output);
        Require(output.All(v=>v==0), "startup leak");
        delayed.Render(input,output);
        Require(output.SequenceEqual(reference), "fallback wrong block");
        Require(!fake.EmptyHistory, "history unavailable");
        delayed.Discontinuity();
        delayed.Render(input,output);
        Require(fake.EmptyHistory && output.All(v=>v==0), "discontinuity leaked");
        delayed.Render(input,output,default,1000);
        Require(fake.EmptyHistory && output.All(v=>v==0), "stale gap leaked");
        Require(copy.SequenceEqual(input), "listening input modified");

        Console.WriteLine("PASS deterministic mask boundary, authored arbitration, delay and discontinuity; no model inference");
    }
}
