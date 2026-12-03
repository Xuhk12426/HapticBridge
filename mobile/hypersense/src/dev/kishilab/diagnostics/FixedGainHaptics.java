package dev.kishilab.diagnostics;

/** Finite Profile D/E playback with one preset gain across all samples and both grips. */
public final class FixedGainHaptics {
    private static final int RATE = LivePcmBuffer.CORTEX_RATE;
    private static final int RMS_WINDOW = RATE / 10;
    private static final int BIAS_WINDOW = RATE;
    public static final CortexConfiguration INTENSITY =
            new CortexConfiguration(CortexConfiguration.Sensitivity.MEDIUM, 33);

    private FixedGainHaptics() { }

    public static PcmClip prepare(LocalHapticSource source, boolean transparent, int percent) {
        if (percent < 0 || percent > 100)
            throw new IllegalArgumentException("Fixed gain must be 0–100% of the clip limit.");
        short[] pcm = FirmwareNativePreview.render(source, 100, transparent);
        if (pcm.length == 0 || pcm.length > RATE * PcmClip.MAX_SECONDS * 2)
            throw new IllegalArgumentException("Experimental playback is limited to eight seconds.");

        // Match the legacy digital bounds, plus the same source's long-window
        // bias after B/C DC rejection. This leaves the experimental waveform intact.
        short[] baseline = source.prepare(false, null).samples;
        int sourcePeak = 0;
        double maximum = 1;
        for (int grip = 0; grip < 2; grip++) {
            int peak = 0;
            long power = 0, maximumPower = 0;
            int frames = pcm.length / 2;
            for (int frame = 0; frame < frames; frame++) {
                int sample = pcm[frame * 2 + grip];
                peak = Math.max(peak, Math.abs(sample));
                power += (long)sample * sample;
                if (frame >= RMS_WINDOW) {
                    int expired = pcm[(frame - RMS_WINDOW) * 2 + grip];
                    power -= (long)expired * expired;
                }
                maximumPower = Math.max(maximumPower, power);
            }
            sourcePeak = Math.max(sourcePeak, peak);
            if (peak > 0) maximum = Math.min(maximum, PcmClip.PEAK_LIMIT / (double)peak);
            if (maximumPower > 0) maximum = Math.min(maximum,
                    PcmClip.RMS_LIMIT * Math.sqrt(Math.min(frames, RMS_WINDOW) / (double)maximumPower));
            double bias = maximumMean(pcm, grip);
            // Reserve one PCM code for truncation of the output words. A silent
            // baseline supplies no evidence for sustained offset on that grip.
            if (bias > 0) maximum = Math.min(maximum, Math.max(0, maximumMean(baseline, grip) - 1) / bias);
        }

        double gain = maximum * (percent / 100.0);
        int outputPeak = 0;
        for (int word = 0; word < pcm.length; word++) {
            pcm[word] = (short)(pcm[word] * gain);
            outputPeak = Math.max(outputPeak, Math.abs((int)pcm[word]));
        }
        return new PcmClip(pcm, sourcePeak, outputPeak, gain, RATE, INTENSITY);
    }

    private static double maximumMean(short[] pcm, int grip) {
        int frames = pcm.length / 2;
        int sum = 0, maximum = 0;
        for (int frame = 0; frame < frames; frame++) {
            sum += pcm[frame * 2 + grip];
            if (frame >= BIAS_WINDOW) sum -= pcm[(frame - BIAS_WINDOW) * 2 + grip];
            maximum = Math.max(maximum, Math.abs(sum));
        }
        return maximum / (double)Math.min(frames, BIAS_WINDOW);
    }
}
