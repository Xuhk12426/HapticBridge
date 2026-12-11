package dev.kishilab.diagnostics;

import java.util.Locale;

/** Profile E renderer and offline Profile D/E comparisons. */
public final class FirmwareNativePreview {
    private static final int RATE = 4000;
    private static final int[] WINDOWS = {40, 400, 4000};
    private static final String[] LABELS = {"peak", "10 ms RMS", "100 ms RMS", "1 s RMS"};

    private FirmwareNativePreview() { }

    /** Prepare the same Profile E waveform for the finite local USB session. */
    public static PcmClip prepare(LocalHapticSource source, int strength, CortexConfiguration configuration) {
        short[] pcm = render(source, strength);
        int peak = 0;
        for (short value : pcm) peak = Math.max(peak, Math.abs((int)value));
        return new PcmClip(pcm, source.peak(), peak, strength / 100.0, RATE, configuration, true);
    }

    public static String compare(LocalHapticSource source, int strength, LocalHapticSource reference) {
        return compare(source, strength, reference, false);
    }

    public static String compare(LocalHapticSource source, int strength, LocalHapticSource reference, boolean transparent) {
        short[] candidate = render(source, strength, transparent);
        String profile = transparent ? "D" : "E";
        double[][] nativeMetrics = measure(candidate);
        // B and C use identical PCM. Their configuration takes effect on the controller.
        double[][] baseline = measure(source.prepare(false, null).atStrength(strength).samples);
        StringBuilder report = new StringBuilder(String.format(Locale.ROOT,
                "Offline PCM comparison · 4 kHz stereo · %.3f s · %d%% app strength%n",
                candidate.length / (2.0 * RATE), strength));
        append(report, "B/C", baseline);
        append(report, profile, nativeMetrics);
        if (!transparent) report.append("E digital ").append(LocalHapticSource.statistics(candidate)).append('\n');
        if (reference == null)
            return report.append("Import an aligned 4 kHz stock Cortex WAV to compare exposure.").toString();
        if (reference.sampleRate() != RATE || reference.samples.length != candidate.length)
            return report.append("Stock reference requires 4 kHz stereo PCM16 and the same duration.").toString();

        double[][] stock = measure(reference.samples);
        append(report, "Stock reference", stock);
        if (stock[0][0] == 0 && stock[0][1] == 0)
            return report.append("Stock reference is silent.").toString();

        double gain = 1;
        for (int metric = 0; metric < stock.length; metric++) {
            for (int grip = 0; grip < 2; grip++) {
                if (nativeMetrics[metric][grip] > 0)
                    gain = Math.min(gain, stock[metric][grip] / nativeMetrics[metric][grip]);
            }
        }
        if (transparent) return report.append(String.format(Locale.ROOT,
                "Shared gain ceiling for these digital peaks and windows: %.1f%% of D. Computational estimate only.",
                Math.floor(gain * 1000) / 10)).toString();
        return report.append(String.format(Locale.ROOT,
                "Stock-to-E minimum peak/RMS ratio (capped at 100%%): %.1f%%. Diagnostic only.",
                Math.floor(gain * 1000) / 10)).toString();
    }

    static short[] render(LocalHapticSource source, int strength) { return render(source, strength, false); }

    static short[] render(LocalHapticSource source, int strength, boolean transparent) {
        int inputRate = source.sampleRate();
        if (strength < 0 || strength > 100) throw new IllegalArgumentException("Strength must be 0–100%.");
        if (inputRate == RATE && strength == 100) return source.samples.clone();
        int frames = source.samples.length / 2;
        int factor = inputRate / RATE;
        int count = Math.max(1, (frames + factor / 2) / factor);
        short[] output = new short[count * 2];
        double[] coefficients = StereoDecimator.cortexPreviewCoefficients(inputRate);
        int alignment = transparent ? coefficients.length - factor : coefficients.length / 2;
        for (int frame = 0; frame < count; frame++) {
            double left = 0, right = 0;
            for (int tap = 0; tap < coefficients.length; tap++) {
                int offset = frame * factor + tap - alignment;
                // D uses the original streaming FIR's zero history and decimation phase.
                // E compensates the filter delay and extends the first and last pair.
                if (transparent && (offset < 0 || offset >= frames)) continue;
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

    private static double[][] measure(short[] stereo) {
        double[][] metrics = new double[LABELS.length][2];
        int frames = stereo.length / 2;
        for (int grip = 0; grip < 2; grip++) {
            long[] windowPower = new long[WINDOWS.length];
            for (int frame = 0; frame < frames; frame++) {
                int value = stereo[frame * 2 + grip];
                metrics[0][grip] = Math.max(metrics[0][grip], Math.abs(value));
                for (int i = 0; i < WINDOWS.length; i++) {
                    windowPower[i] += value * value;
                    if (frame >= WINDOWS[i]) {
                        int expired = stereo[(frame - WINDOWS[i]) * 2 + grip];
                        windowPower[i] -= expired * expired;
                    }
                    metrics[i + 1][grip] = Math.max(metrics[i + 1][grip], windowPower[i]);
                }
            }
            for (int i = 0; i < WINDOWS.length; i++)
                metrics[i + 1][grip] = Math.sqrt(metrics[i + 1][grip] / Math.min(frames, WINDOWS[i]));
        }
        return metrics;
    }

    private static void append(StringBuilder report, String label, double[][] values) {
        report.append(label).append(" L/R:");
        for (int i = 0; i < LABELS.length; i++)
            report.append(String.format(Locale.ROOT, " %s %.0f/%.0f%s",
                    LABELS[i], values[i][0], values[i][1], i == LABELS.length - 1 ? "\n" : " ·"));
    }
}
