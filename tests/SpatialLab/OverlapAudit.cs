using HapticBridge.Core.Spatial;

internal static class OverlapAudit
{
    public static void Run()
    {
        foreach (var (name, profile) in new[] {
            ("V1", SpatialProfile.Default),
            ("coarse", SpatialProfile.Universal with { Graph = ProgramGraph.Universal with { FineSteering = false } }),
            ("fine", SpatialProfile.Universal) })
        {
            var random = new Random(7501);
            double error = 0, reference = 0, motion = 0;
            int hits = 0, falseHits = 0, moving = 0;
            var input = new short[480];
            var output = new short[480];
            var control = new short[480];
            var isolated = new short[480];
            for (int trial = 0; trial < 48; trial++)
            {
                var mix = new SpatialEngine(profile);
                var solo = new SpatialEngine(profile);
                double bass = random.Next(48, 102), burst = random.Next(240, 481);
                double phase = Math.Tau * random.NextDouble(), amplitude = random.Next(1600, 4000);
                int noise = trial % 3 * 150;
                for (int block = 0; block < 100; block++)
                {
                    double pan = Math.Clamp((block - 65) / 15d, -1, 1);
                    for (int i = 0; i < 240; i++)
                    {
                        double t = Math.Tau * (240 * block + i) / 48000;
                        double a = 9000 * Math.Sin(bass * t);
                        double b = block is >= 20 and < 26 ? amplitude * Math.Sin(burst * t + phase) : 0;
                        input[i*2] = (short)(a * Math.Sqrt((1-pan)/2) + random.Next(-noise,noise+1));
                        input[i*2+1] = (short)(a * Math.Sqrt((1+pan)/2) + b + random.Next(-noise,noise+1));
                        control[i*2+1] = (short)b;
                        if (block >= 80) // anti-phase veto after a moving source
                        {
                            input[i*2] = (short)a;
                            input[i*2+1] = (short)-input[i*2];
                        }
                    }
                    mix.Render(input, output);
                    solo.Render(control, isolated);
                    double l = 0, r = 0, expected = 0;
                    for (int i = 0; i < 480; i += 2)
                    {
                        double x = output[i], y = output[i+1], z = isolated[i+1];
                        l += x*x; r += y*y; expected += z*z;
                        if (Math.Max(Math.Abs(x), Math.Abs(y)) > 5600) throw new Exception("Ceiling");
                    }
                    if (block is >= 20 and < 45)
                    {
                        error += Math.Pow(Math.Sqrt(r) - Math.Sqrt(expected), 2);
                        reference += expected;
                        if (block == 21 && r > 240*50*50) hits++;
                    }
                    if (block is >= 50 and < 80 && l+r > 1e5)
                    {
                        motion += Math.Abs((r-l)/(r+l) - pan);
                        moving++;
                    }
                    if (block >= 95 && l+r > 240*50*50) falseHits++;
                }
            }
            if (name == "fine" && (!(Math.Sqrt(error/reference) < .65) || falseHits != 0 ||
                hits < 45 || moving < 1400 || motion/moving > .21))
                throw new Exception("Fine steering lost attack, envelope, motion or anti-phase rejection");
            Console.WriteLine($"{name} burst envelope NRMSE {Math.Sqrt(error/reference):F3}, second-hop active {hits}/48, motion MAE {motion/Math.Max(1,moving):F3} ({moving}), late anti-phase active {falseHits}/240");
        }
    }
}
