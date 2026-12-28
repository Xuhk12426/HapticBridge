namespace HapticBridge.Core.Spatial;

// A positive delay means right arrived first. Never interpret an ambiguous or periodic peak as direction.
public readonly record struct Interchannel(int Samples, double Confidence)
{
    public static Interchannel Estimate(ReadOnlySpan<short> pcm)
    {
        if (pcm.Length != 480) throw new ArgumentException("Expected 240 stereo frames.");
        // Silence, a single active channel and exact centered/antiphase
        // signals cannot furnish unambiguous interchannel delay. Avoid the
        // 65-lag search entirely for these common blocks.
        long leftEnergy = 0, rightEnergy = 0;
        bool identical = true, opposite = true;
        for (int i = 2; i < pcm.Length; i += 2)
        {
            int l = pcm[i] - pcm[i-2], r = pcm[i+1] - pcm[i-1];
            leftEnergy += (long)l*l; rightEnergy += (long)r*r;
            identical &= l == r; opposite &= l == -r;
        }
        if (identical || opposite || leftEnergy < 256L * 239 || rightEnergy < 256L * 239) return default;
        Span<double> scores = stackalloc double[65];
        int best = 32;
        for (int lag = -32; lag <= 32; lag++)
        {
            double xy = 0, xx = 0, yy = 0;
            for (int i = 33; i < 208; i++)
            {
                int a = 2 * i, b = 2 * (i - lag) + 1;
                double x = pcm[a] - pcm[a - 2], y = pcm[b] - pcm[b - 2];
                xy += x * y; xx += x * x; yy += y * y;
            }
            scores[lag + 32] = xy / Math.Sqrt(xx * yy + 1);
        }
        for (int i = 0; i < 65; i++) if (scores[i] > scores[best]) best = i;
        double runner = 0;
        for (int i = 0; i < 65; i++) if (Math.Abs(i - best) > 2) runner = Math.Max(runner, scores[i]);
        if (scores[best] < .65 || scores[best] - runner < .17) return default;
        return new(best - 32, Math.Clamp(scores[best] - runner, 0, 1));
    }
}
