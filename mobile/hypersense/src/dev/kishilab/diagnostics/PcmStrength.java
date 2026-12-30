package dev.kishilab.diagnostics;

/** Shared digital signal magnitude reference, not an actuator response curve. */
public final class PcmStrength {
    public static final int FULL_SCALE = 32768;
    private PcmStrength() { }

    // Preserve the exact existing meter definition: independent absolute PCM16
    // peaks, including the negative rail. No gain, smoothing or normalization.
    static long stereoPeaks(short[] samples, int offset, int count) {
        int left = 0, right = 0, end = Math.min(samples.length, offset + count);
        for (int i = offset; i + 1 < end; i += 2) {
            left = Math.max(left, Math.abs((int)samples[i]));
            right = Math.max(right, Math.abs((int)samples[i + 1]));
        }
        return ((long)left << 32) | right;
    }

    static int codeForPeak(double pcmMagnitude, int maximum) {
        return codeForNormalized(pcmMagnitude / FULL_SCALE, maximum);
    }

    static int codeForNormalized(double magnitude, int maximum) {
        // Only protocol quantization and the documented representable rails.
        if (!Double.isFinite(magnitude)) return 0;
        return (int)Math.max(0, Math.min(maximum, Math.round(magnitude * maximum)));
    }
}
