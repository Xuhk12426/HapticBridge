package dev.kishilab.diagnostics;

/** Profile E full-range stereo renderer. */
public final class FirmwareNativePreview {
    private static final int RATE = 4000;

    private FirmwareNativePreview() { }

    /** Prepare the same Profile E waveform for the finite local USB session. */
    public static PcmClip prepare(LocalHapticSource source, int strength, CortexConfiguration configuration) {
        short[] pcm = render(source, strength);
        int peak = 0;
        for (short value : pcm) peak = Math.max(peak, Math.abs((int)value));
        return new PcmClip(pcm, source.peak(), peak, strength / 100.0, RATE, configuration, true);
    }
    static short[] render(LocalHapticSource source, int strength) {
        int inputRate = source.sampleRate();
        if (strength < 0 || strength > 100) throw new IllegalArgumentException("Strength must be 0–100%.");
        if (inputRate == RATE && strength == 100) return source.samples.clone();
        int frames = source.samples.length / 2;
        int factor = inputRate / RATE;
        int count = Math.max(1, (frames + factor / 2) / factor);
        short[] output = new short[count * 2];
        double[] coefficients = StereoDecimator.cortexPreviewCoefficients(inputRate);
        int alignment = coefficients.length / 2;
        for (int frame = 0; frame < count; frame++) {
            double left = 0, right = 0;
            for (int tap = 0; tap < coefficients.length; tap++) {
                int offset = frame * factor + tap - alignment;
                // E compensates the filter delay and extends the first and last pair.
                int at = Math.max(0, Math.min(frames - 1, offset)) * 2;
                left += source.samples[at] * coefficients[tap];
                right += source.samples[at + 1] * coefficients[tap];
            }
            output[frame * 2] = encodeSample(left, strength, 100);
            output[frame * 2 + 1] = encodeSample(right, strength, 100);
        }
        return output;
    }

    static short encodeSample(double sample, int strength, int trim) {
        double value = sample * strength / 100;
        if (trim != 100) value *= trim / 100.0;
        return (short)Math.max(Short.MIN_VALUE, Math.min(Short.MAX_VALUE, Math.round(value)));
    }

}
