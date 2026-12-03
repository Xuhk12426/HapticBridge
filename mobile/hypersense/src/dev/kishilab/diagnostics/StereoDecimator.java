package dev.kishilab.diagnostics;

/** Stateful, unity-DC-gain anti-alias filter for the two supported haptic rates. */
final class StereoDecimator {
    private static final double[] STANDARD = lowPass(63, 5000);
    private static final double[] CORTEX_RATE = lowPass(181, 1500);
    private static final double[] CORTEX_PREVIEW_12K = lowPass(45, 1500, 12000);
    private static final double[] UNITY = {1};
    private final double[] coefficients;
    private final double[][] history;
    private final int factor;
    private int position, phase;
    double left, right;

    StereoDecimator() { this(PcmClip.RATE); }

    StereoDecimator(int rate) {
        if (rate != PcmClip.RATE && rate != LivePcmBuffer.CORTEX_RATE)
            throw new IllegalArgumentException("Unsupported haptic PCM rate");
        coefficients = rate == PcmClip.RATE ? STANDARD : CORTEX_RATE;
        factor = 48000 / rate;
        history = new double[2][coefficients.length];
    }

    boolean push(double l, double r) {
        int taps = coefficients.length;
        history[0][position] = l;
        history[1][position] = r;
        position = (position + 1) % taps;
        if (++phase != factor) return false;
        phase = 0;
        left = right = 0;
        double[] leftHistory = history[0], rightHistory = history[1];
        int tap = 0;
        // Consume both contiguous spans in the original coefficient order.
        for (int index = position; index < taps; index++, tap++) {
            left += leftHistory[index] * coefficients[tap];
            right += rightHistory[index] * coefficients[tap];
        }
        for (int index = 0; index < position; index++, tap++) {
            left += leftHistory[index] * coefficients[tap];
            right += rightHistory[index] * coefficients[tap];
        }
        return true;
    }

    void reset() {
        position = phase = 0;
        left = right = 0;
        for (double[] channel : history) java.util.Arrays.fill(channel, 0);
    }

    static double[] cortexPreviewCoefficients(int sourceRate) {
        switch (sourceRate) {
            case 4000: return UNITY;
            case 12000: return CORTEX_PREVIEW_12K;
            case 48000: return CORTEX_RATE;
            default: throw new IllegalArgumentException("Unsupported source rate");
        }
    }

    private static double[] lowPass(int taps, double cutoffHz) {
        return lowPass(taps, cutoffHz, 48000);
    }

    private static double[] lowPass(int taps, double cutoffHz, int inputRate) {
        double[] coefficients = new double[taps];
        double sum = 0;
        double cutoff = cutoffHz / inputRate;
        for (int i = 0; i < taps; i++) {
            int distance = i - (taps - 1) / 2;
            double sinc = distance == 0 ? 2 * cutoff :
                    Math.sin(2 * Math.PI * cutoff * distance) / (Math.PI * distance);
            coefficients[i] = sinc * (0.54 - 0.46 * Math.cos(2 * Math.PI * i / (taps - 1)));
            sum += coefficients[i];
        }
        for (int i = 0; i < taps; i++) coefficients[i] /= sum;
        return coefficients;
    }
}
