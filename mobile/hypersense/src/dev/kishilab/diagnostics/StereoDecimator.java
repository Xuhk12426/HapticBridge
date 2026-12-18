package dev.kishilab.diagnostics;

/** Unity-gain low-pass kernels for 4 kHz stereo output. */
final class StereoDecimator {
    private static final double[] CORTEX_RATE = lowPass(181, 1500);
    private static final double[] CORTEX_PREVIEW_12K = lowPass(45, 1500, 12000);
    private static final double[] UNITY = {1};
    private StereoDecimator() { }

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
