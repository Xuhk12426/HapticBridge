using HapticBridge.Core.Spatial;
using HapticBridge.Neural;
using System.Security.Cryptography;
using System.Text.Json;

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

    public static void Run(byte[] bytes)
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

        var root = Directory.CreateTempSubdirectory("NeuralLab-");
        try
        {
            var store = new ModelStore(root.FullName, allowResearchRuntime: true);
            var path = Path.Combine(root.FullName,"fixture.onnx");
            File.WriteAllBytes(path,bytes);
            var sha256 = Convert.ToHexStringLower(SHA256.HashData(bytes));
            void Manifest(bool qualified) => File.WriteAllText(path+".json",JsonSerializer.Serialize(new {abi=1,sha256,qualified}));
            Manifest(false);
            bool rejected = false;
            try { store.Install(path, sha256); } catch (InvalidDataException) { rejected = true; }
            Require(rejected,"accepted unqualified model");
            Manifest(true);
            store.Install(path,sha256);
            var suspended = new ModelStore(root.FullName);
            Require(suspended.Open(SpatialProfile.Universal)==null && suspended.Status.Contains("paused"), "production research suspension failed");
            Require(store.Open(SpatialProfile.Default) == null,"legacy changed");
            using (var live = store.Open(SpatialProfile.Universal))
            {
                Require(live!=null,"valid model failed");
                var engine = Engine(live);
                for (int i=0; i<100; i++)
                {
                    engine.Render(input,output);
                    Thread.Sleep(5);
                }
                Require(live!.Hits > 0 && !live.Failed,"no real-time completions");
                Console.WriteLine($"Worker hits {live.Hits}, fallbacks {live.Misses}");
            }
            store.Remove();
            Require(store.Open(SpatialProfile.Universal)==null,"remove failed");
            store.Rollback();
            store.Install(path,sha256);
            var active = Path.Combine(root.FullName,"active.hbn");
            var package = File.ReadAllBytes(active);
            package[^1]^=1;
            File.WriteAllBytes(active,package);
            Require(store.Open(SpatialProfile.Universal)==null,"accepted corruption");
            store.Rollback();
            using var restored = store.Open(SpatialProfile.Universal);
            Require(restored != null,"rollback failed");
        }
        finally { root.Delete(true); }
        Console.WriteLine("PASS mask, arbitration isolation, delay, discontinuity, integrity, CPU execution and rollback");
    }
}
