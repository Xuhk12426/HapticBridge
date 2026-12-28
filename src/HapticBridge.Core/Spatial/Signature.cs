namespace HapticBridge.Core.Spatial;

// Deliberately coarse, deterministic clusters. IDs are not claims of sound identity.
public static class Signature
{
    public static int Code(int band, Feature feature)
    {
        int direction = Math.Clamp((int)((feature.Pan + 1) * 4), 0, 8);
        int confidence = Math.Clamp((int)(feature.Direct * 4), 0, 4);
        int magnitude = Math.Clamp((int)(feature.Energy * 30), 0, 9);
        return band * 1000 + direction * 100 + confidence * 10 + magnitude;
    }
    public static int Strongest(ReadOnlySpan<Feature> features)
    {
        int best = 0;
        for (int j = 1; j < 4; j++) if (features[j].Flux > features[best].Flux) best = j;
        return best;
    }
}
