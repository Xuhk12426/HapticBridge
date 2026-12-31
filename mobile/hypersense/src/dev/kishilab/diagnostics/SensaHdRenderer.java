package dev.kishilab.diagnostics;

/** Independent single-tone estimates and four short amplitude measurements per grip. */
final class SensaHdRenderer {
    static final int RATE = 4000;
    // Use the report field and host cadence together as observed by rumblebridge.
    static final int FRAME_MS = 30;
    static final int PAIRS = RATE * FRAME_MS / 1000;
    static final int SEGMENT = PAIRS / SensaHdProtocol.POINTS;
    private static final int BINS = SensaHdProtocol.MAX_FREQUENCY + 1;
    private static final double[][] EVEN = new double[BINS][PAIRS], ODD = new double[BINS][PAIRS];
    private static final double[] WINDOW = new double[PAIRS];
    private static final int IMPACT_FREQUENCY = 10; // Strongest measured V3 Pro response near 59 Hz.

    static {
        double weight = 0;
        for (int i = 0; i < PAIRS; i++) {
            WINDOW[i] = 0.5 - 0.5 * Math.cos(2 * Math.PI * i / (PAIRS - 1));
            weight += WINDOW[i];
        }
        for (int bin = 0; bin < BINS; bin++) {
            double sum = 0;
            for (int i = 0; i < PAIRS; i++) {
                double phase = 2 * Math.PI * hertz(bin) * (i - (PAIRS - 1) / 2.0) / RATE;
                EVEN[bin][i] = Math.cos(phase);
                ODD[bin][i] = Math.sin(phase);
                sum += WINDOW[i] * EVEN[bin][i];
            }
            normalize(EVEN[bin], sum / weight);
            normalize(ODD[bin], 0);
        }
    }

    static double hertz(int bin) {
        return 30 + 370.0 * bin / SensaHdProtocol.MAX_FREQUENCY;
    }

    private static void normalize(double[] basis, double mean) {
        double energy = 0;
        for (int i = 0; i < PAIRS; i++) {
            basis[i] -= mean;
            energy += WINDOW[i] * basis[i] * basis[i];
        }
        double norm = Math.sqrt(energy);
        for (int i = 0; i < PAIRS; i++) basis[i] *= WINDOW[i] / norm;
    }

    private short[] history;
    private double outputGain = 1;
    void setOutputGain(double gain) { outputGain = gain; }

    void resetUltra() {
        if (history != null) java.util.Arrays.fill(history, (short)0);
    }

    // Track pitch across 30 ms, but use only the current 10 ms for the four envelope points.
    void renderUltra(short[] slot, int[] amplitudes, int[] frequencies, boolean continuous) {
        if (history == null) history = new short[PAIRS * 2];
        if (!continuous) resetUltra();
        int start = history.length - slot.length;
        System.arraycopy(history, slot.length, history, 0, start);
        System.arraycopy(slot, 0, history, start, slot.length);
        renderWindow(history, start, amplitudes, frequencies);
        if (!continuous) resetUltra();
    }

    void render(short[] stereo, int[] amplitudes, int[] frequencies) {
        renderWindow(stereo, 0, amplitudes, frequencies);
    }

    private void renderWindow(short[] stereo, int first, int[] amplitudes, int[] frequencies) {
        int segment = (stereo.length - first) / (2 * SensaHdProtocol.POINTS);
        for (int channel = 0; channel < 2; channel++) {
            int peak = 0;
            int mean = 0;
            for (int i = first + channel; i < stereo.length; i += 2) mean += stereo[i];
            double offset = (double)mean / (segment * 4);
            int base = channel * SensaHdProtocol.POINTS;
            for (int point = 0; point < SensaHdProtocol.POINTS; point++) {
                double power = 0;
                int start = first + point * segment * 2 + channel;
                for (int i = start; i < start + segment * 2; i += 2) {
                    double centered = stereo[i] - offset;
                    power += centered * centered;
                }
                // A sine with peak A has RMS A/sqrt(2). Quantize only at the protocol boundary.
                int amplitude = PcmStrength.codeForPeak(Math.sqrt(2 * power / segment) * outputGain, SensaHdProtocol.MAX_AMPLITUDE);
                amplitudes[base + point] = Math.min(SensaHdProtocol.MAX_AMPLITUDE, amplitude);
                peak = Math.max(peak, amplitude);
            }
            frequencies[channel] = peak == 0 ? 0 : estimate(stereo, channel, offset);
        }
    }

    private static int estimate(short[] stereo, int channel, double offset) {
        double energy = 0;
        for (int i = 0; i < PAIRS; i++) {
            double value = stereo[i * 2 + channel] - offset;
            energy += WINDOW[i] * value * value;
        }
        double best = 0;
        int frequency = 0;
        for (int bin = 0; bin < BINS; bin++) {
            double real = 0, imaginary = 0;
            double[] even = EVEN[bin], odd = ODD[bin];
            for (int i = 0; i < PAIRS; i++) {
                int value = stereo[i * 2 + channel];
                real += value * even[i];
                imaginary += value * odd[i];
            }
            double explained = real * real + imaginary * imaginary;
            if (explained > best) {
                frequency = bin;
                best = explained;
            }
        }
        // A non-tonal impulse has no stable carrier. Use the measured resonance if no band
        // explains even one quarter of the weighted energy. Leave its envelope intact.
        return best < energy / 4 ? IMPACT_FREQUENCY : frequency;
    }
}
