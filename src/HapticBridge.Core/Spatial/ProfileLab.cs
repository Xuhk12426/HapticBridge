namespace HapticBridge.Core.Spatial;

// Single callback writer. Hand off to ProfileLab only after the listener has stopped.
public sealed class SessionEvidence(string gameId)
{
    public string GameId { get; } = gameId;
    public long Blocks { get; private set; }
    public long Sustained { get; private set; }
    public long Impacts { get; private set; }
    public double BassSum { get; private set; }

    public void Observe(SpatialEvent sample)
    {
        if (Blocks >= 200 * 3600 * 4) return;
        Blocks++;
        if (sample.Kind == Texture.Sustained)
        {
            Sustained++;
            BassSum += Math.Clamp(sample.Bass, 0, 1);
        }
        if (sample.Kind == Texture.Impact) Impacts++;
    }
}

public readonly record struct ReplayScore(double Attack, double Tail, double Leakage);

public static class ProfileLab
{
    // Keep impact response and direction while reducing persistent high-duty rumble.
    public static SpatialProfile Tune(SpatialProfile baseline, SessionEvidence evidence)
    {
        baseline.Validate();
        if (evidence.Blocks < 1000 || evidence.Sustained < 200)
            throw new InvalidOperationException("Need 5 seconds of observations including 1 second of sustained bass.");
        double duty = (double)evidence.Sustained / evidence.Blocks;
        double pressure = duty * Math.Min(1, 5 * evidence.BassSum / evidence.Sustained);
        var before = Replay(baseline);
        if (before.Attack == 0 || before.Tail == 0) throw new InvalidOperationException("No measurable impact or sustained output.");
        for (int attempt = 0; attempt < 4; attempt++)
        {
            double factor = 1 - Math.Min(.35, pressure) / (1 << attempt);
            var candidate = baseline with
            {
                Voices = baseline.Voices.Select(v => v.Match == Texture.Sustained ?
                    v with { Gain = Math.Max(Math.Min(.1, v.Gain), v.Gain * factor) } : v).ToArray()
            };
            var after = Replay(candidate);
            if (after.Attack >= .95 * before.Attack && after.Tail < before.Tail &&
                after.Leakage <= before.Leakage + .001) return candidate;
        }
        throw new InvalidOperationException("No candidate improved sustained output within replay limits.");
    }

    public static ReplayScore Replay(SpatialProfile profile)
    {
        var engine = new SpatialEngine(profile);
        Span<short> input = stackalloc short[480];
        Span<short> output = stackalloc short[480];
        input.Clear();
        engine.Render(input, output);
        if (output.ContainsAnyExcept((short)0)) throw new InvalidDataException("Non-silent startup.");
        double attack = 0, tail = 0, leakage = 0;
        for (int block = 0; block < 40; block++)
        {
            for (int i = 0; i < 240; i++)
                input[2*i] = (short)(12000 * Math.Sin(Math.Tau * (block*240+i) / 480));
            engine.Render(input, output);
            for (int i = 0; i < 480; i += 2)
            {
                double power = output[i] * (double)output[i];
                if (block < 2) attack += power;
                if (block >= 20) tail += power;
                leakage += output[i+1] * (double)output[i+1];
            }
        }
        return new(Math.Sqrt(attack/480), Math.Sqrt(tail/4800), leakage/(attack+tail+1));
    }
}
