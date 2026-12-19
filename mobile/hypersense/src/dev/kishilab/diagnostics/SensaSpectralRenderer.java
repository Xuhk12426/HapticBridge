package dev.kishilab.diagnostics;

import java.util.Arrays;

/** Two or three carriers fitted to game PCM without lookahead. */
final class SensaSpectralRenderer {
    static final int RATE = 4000, SLOT_MS = 10, SLOT_PAIRS = RATE * SLOT_MS / 1000;
    private static final int WINDOW = 4 * SLOT_PAIRS, START = WINDOW - SLOT_PAIRS;
    private static final int FREQUENCIES = 128;
    private static final int AMPLITUDE_MAX = 63;
    private static final double HALF_LEVEL = 0.5 / AMPLITUDE_MAX;
    private static final int IMPACT_FREQUENCY = 24; // The vendor frame writer uses a 100 Hz transient carrier.
    private static final double[][] EVEN = new double[FREQUENCIES][WINDOW], ODD = new double[FREQUENCIES][WINDOW];
    private static final double[] WEIGHT = new double[WINDOW];
    private static final double[] NORM_EVEN = new double[FREQUENCIES], NORM_ODD = new double[FREQUENCIES];
    private static final double[] CROSS = new double[FREQUENCIES], INVERSE_DET = new double[FREQUENCIES];
    private static final double SUM_WEIGHT;

    static {
        double weight = 0;
        // Weight current PCM more than history to reduce tracking lag on moving frequencies.
        for (int i = 0; i < WINDOW; i++) {
            WEIGHT[i] = 0.5 - 0.5 * Math.cos(Math.PI * i / (WINDOW - 1));
            weight += WEIGHT[i];
        }
        SUM_WEIGHT = weight;
        for (int code = 0; code < FREQUENCIES; code++) {
            double evenMean = 0, oddMean = 0;
            for (int i = 0; i < WINDOW; i++) {
                double radians = 2 * Math.PI * hertz(code) * (i - (WINDOW - 1) / 2.0) / RATE;
                EVEN[code][i] = Math.cos(radians);
                ODD[code][i] = Math.sin(radians);
                evenMean += EVEN[code][i] * WEIGHT[i];
                oddMean += ODD[code][i] * WEIGHT[i];
            }
            for (int i = 0; i < WINDOW; i++) {
                EVEN[code][i] -= evenMean / SUM_WEIGHT;
                ODD[code][i] -= oddMean / SUM_WEIGHT;
                CROSS[code] += WEIGHT[i] * EVEN[code][i] * ODD[code][i];
                NORM_EVEN[code] += WEIGHT[i] * EVEN[code][i] * EVEN[code][i];
                NORM_ODD[code] += WEIGHT[i] * ODD[code][i] * ODD[code][i];
            }
            INVERSE_DET[code] = 1 / (NORM_EVEN[code] * NORM_ODD[code] - CROSS[code] * CROSS[code]);
        }
    }

    private final double[][] histories = new double[SensaExtendedReport.GRIPS][WINDOW];
    private final double[] signal = new double[WINDOW], residual = new double[WINDOW], weighted = new double[WINDOW];
    private final int[] selected = new int[SensaExtendedReport.BANDS];
    private final int[] attacks = new int[SensaExtendedReport.TRANSIENTS];
    private final double[] attackPeaks = new double[SensaExtendedReport.TRANSIENTS];
    private final double[][] basis = new double[2 * SensaExtendedReport.BANDS][];
    private final double[][] normal = new double[basis.length][basis.length + 1];
    private final double[] coefficients = new double[basis.length];
    private final SlotModel model = new SlotModel();
    private int bands;
    private double mean;

    // An effect author can consume the fit before any Direct USB quantization.
    interface Analysis {
        void carrier(int side, int band, int point, double amplitude, double hz);
        void impulse(int side, double seconds, double amplitude);
    }

    private double threshold = HALF_LEVEL;

    void analyze(short[] stereo, Analysis sink) {
        if (stereo.length != 2 * SLOT_PAIRS || sink == null) throw new IllegalArgumentException();
        threshold = 0.5 / 32768;
        try { decompose(stereo, null, true, SLOT_PAIRS, 3, sink); }
        finally { threshold = HALF_LEVEL; }
    }

    void reset() {
        for (double[] history : histories) Arrays.fill(history, 0);
    }

    static double hertz(int code) {
        return 30 + 370.0 * code / (FREQUENCIES - 1);
    }

    void render(short[] stereo, SensaExtendedReport.Frame frame) {
        render(stereo, frame, true);
    }

    void render(short[] stereo, SensaExtendedReport.Frame frame, boolean allowEvents) {
        if (stereo.length != SLOT_PAIRS * 2 || frame.duration < SLOT_MS)
            throw new IllegalArgumentException("Expected a 10 ms slot of 4 kHz stereo.");
        decompose(stereo, frame, allowEvents, SLOT_PAIRS, 3, null);
    }

    // 0729 uses four 7.5 ms keyframes. Fit at most two actual carriers, without
    // fabricating a bass band or applying another device's response correction.
    void renderXlStream(short[] stereo, SensaExtendedReport.Frame frame) {
        if (stereo.length != 2 * SensaHdRenderer.PAIRS || frame.duration != 30)
            throw new IllegalArgumentException("Expected a 30 ms XL stream frame.");
        decompose(stereo, frame, false, SensaHdRenderer.PAIRS, 2, null);
    }

    private void decompose(short[] stereo, SensaExtendedReport.Frame frame, boolean allowEvents,
                           int pairs, int limit, Analysis analysis) {
        int start = WINDOW - pairs;
        for (int side = 0; side < histories.length; side++) {
            double[] history = histories[side];
            System.arraycopy(history, pairs, history, 0, start);
            for (int i = 0; i < pairs; i++) history[start + i] = stereo[2 * i + side] / 32768.0;
            SensaExtendedReport.Grip grip = frame == null ? null : frame.grips[side];
            if (isSilent(history, start)) {
                if (grip != null) grip.bandCount = grip.transientCount = 0;
                else Arrays.fill(history, 0);
                continue;
            }
            System.arraycopy(history, 0, signal, 0, WINDOW);
            if (grip != null && model.apply(stereo, side, grip)) continue;
            fit(limit);
            int count = allowEvents ? findAttacks(history, analysis != null) : 0;
            if (count > 0) fit(limit);
            writeTransients(grip, count, analysis, side);
            writeAmplitudes(grip, pairs, analysis, side);
            if (!allowEvents) SlotModel.sparse(stereo, side, grip);
        }
    }

    private static boolean isSilent(double[] history, int start) {
        for (int i = start; i < WINDOW; i++) if (history[i] != 0) return false;
        return true;
    }

    private void fit(int limit) {
        mean = 0;
        for (int i = 0; i < WINDOW; i++) mean += WEIGHT[i] * signal[i];
        mean /= SUM_WEIGHT;
        bands = 0;
        updateResidual();
        while (bands < limit) {
            int next = strongest(-1);
            if (next < 0) break;
            selected[bands++] = next;
            if (!solve()) {
                bands--;
                solve();
                break;
            }
        }
        // A joint refit after each local move reduces leakage from off-bin components.
        for (int band = 0; band < bands; band++) {
            int previous = selected[band], improved = strongest(band);
            if (improved < 0 || previous == improved) continue;
            selected[band] = improved;
            if (!solve()) {
                selected[band] = previous;
                solve();
            }
        }
    }

    private int strongest(int replace) {
        int first = 0, last = FREQUENCIES - 1;
        if (replace >= 0) {
            first = Math.max(0, selected[replace] - 3);
            last = Math.min(FREQUENCIES - 1, selected[replace] + 3);
        }
        for (int i = 0; i < WINDOW; i++) {
            double value = residual[i];
            if (replace >= 0) {
                int term = replace * 2;
                value += coefficients[term] * basis[term][i] + coefficients[term + 1] * basis[term + 1][i];
            }
            weighted[i] = WEIGHT[i] * value;
        }
        int best = -1;
        double bestPower = 0;
        for (int code = first; code <= last; code++) {
            if (contains(code, replace)) continue;
            // Share each residual load across quadratures, preserving accumulation order.
            double[] cosine = EVEN[code], sine = ODD[code];
            double even = 0, odd = 0;
            for (int i = 0; i < WINDOW; i++) {
                double sample = weighted[i];
                even += sample * cosine[i];
                odd += sample * sine[i];
            }
            double x = (even * NORM_ODD[code] - odd * CROSS[code]) * INVERSE_DET[code];
            double y = (odd * NORM_EVEN[code] - even * CROSS[code]) * INVERSE_DET[code];
            double power = even * x + odd * y;
            if (power > bestPower && x * x + y * y >= threshold * threshold) {
                best = code;
                bestPower = power;
            }
        }
        return best;
    }

    private boolean contains(int code, int except) {
        for (int b = 0; b < bands; b++) if (b != except && selected[b] == code) return true;
        return false;
    }

    private boolean solve() {
        int terms = 2 * bands;
        for (int b = 0; b < bands; b++) {
            basis[2 * b] = EVEN[selected[b]];
            basis[2 * b + 1] = ODD[selected[b]];
        }
        for (int i = 0; i < terms; i++) {
            for (int j = 0; j <= i; j++) {
                double value = 0;
                for (int n = 0; n < WINDOW; n++) value += basis[i][n] * basis[j][n] * WEIGHT[n];
                normal[i][j] = normal[j][i] = value;
            }
            double target = 0;
            for (int n = 0; n < WINDOW; n++) target += basis[i][n] * (signal[n] - mean) * WEIGHT[n];
            normal[i][terms] = target;
        }
        // A small Gaussian solve with partial pivoting. The tolerance rejects singular fits.
        for (int i = 0; i < terms; i++) {
            int pivot = i;
            for (int row = i + 1; row < terms; row++)
                if (Math.abs(normal[row][i]) > Math.abs(normal[pivot][i])) pivot = row;
            if (Math.abs(normal[pivot][i]) < 1e-8) return false;
            double[] swap = normal[i];
            normal[i] = normal[pivot];
            normal[pivot] = swap;
            for (int row = i + 1; row < terms; row++) {
                double ratio = normal[row][i] / normal[i][i];
                for (int j = i + 1; j <= terms; j++) normal[row][j] -= ratio * normal[i][j];
            }
        }
        for (int i = terms - 1; i >= 0; i--) {
            double value = normal[i][terms];
            for (int j = i + 1; j < terms; j++) value -= normal[i][j] * coefficients[j];
            coefficients[i] = value / normal[i][i];
        }
        updateResidual();
        return true;
    }

    private void updateResidual() {
        for (int i = 0; i < WINDOW; i++) {
            double model = mean;
            for (int term = 0; term < 2 * bands; term++) model += coefficients[term] * basis[term][i];
            residual[i] = signal[i] - model;
        }
    }

    private int findAttacks(double[] history, boolean parametric) {
        int found = 0;
        Arrays.fill(attacks, -1);
        while (found < attacks.length) {
            double power = 0, peak = 0;
            int index = -1;
            for (int i = START; i < WINDOW; i++) {
                if (found > 0 && attackTick(i) == attackTick(attacks[0])) continue;
                double value = Math.abs(residual[i]);
                power += value * value;
                if (value > peak) {
                    peak = value;
                    index = i;
                }
            }
            // A crest test classifies sparse attacks. Their encoded strength uses the peak.
            if (peak < threshold || peak * peak * SLOT_PAIRS <= 16 * power) break;
            attackPeaks[found] = history[index];
            attacks[found++] = index;
            int tick = attackTick(index);
            int first = index, end = index + 1;
            while (first > START && attackTick(first - 1) == tick) first--;
            while (end < WINDOW && attackTick(end) == tick) end++;
            double before = history[first - 1], after = end < WINDOW ? history[end] : before;
            for (int i = first; i < end; i++) {
                // At the right edge, a held sample can create a spurious low-frequency
                // voice on a clean FIR tail. Preserve the fitted carrier under the hit.
                double repaired = before + (after - before) * (i - first + 1) / (end - first + 1);
                if (parametric && end == WINDOW) repaired = signal[i] - residual[i];
                // Interpolate the narrow hole for later fits without replaying the same attack.
                signal[i] = history[i] = repaired;
                residual[i] = 0;
            }
        }
        return found;
    }

    private void writeTransients(SensaExtendedReport.Grip grip, int count, Analysis analysis, int side) {
        if (grip != null) grip.transientCount = 0;
        int first = count == 2 && attacks[0] > attacks[1] ? 1 : 0;
        for (int t = 0; t < count; t++) {
            int at = (first + t) % count;
            int sample = attacks[at];
            // Measure the original peak against the refitted tonal background, without averaging.
            double peak = Math.abs(attackPeaks[at] - signal[sample] + residual[sample]);
            if (analysis != null) {
                analysis.impulse(side, (sample - START) / (double)RATE, peak);
                continue;
            }
            int amplitude = level(peak);
            if (amplitude == 0) continue;
            SensaExtendedReport.Transient out = grip.transients[grip.transientCount++];
            out.frequency = IMPACT_FREQUENCY;
            out.offset = attackTick(sample);
            out.amplitude = amplitude;
        }
    }

    private static int attackTick(int index) {
        return Math.min(SLOT_MS - 1, (index - START + 2) / 4);
    }

    private void writeAmplitudes(SensaExtendedReport.Grip grip, int pairs, Analysis analysis, int side) {
        if (grip != null) grip.bandCount = 0;
        for (int band = 0; band < bands; band++) {
            SensaExtendedReport.Band out = grip == null ? null : grip.bands[grip.bandCount];
            double x = coefficients[2 * band], y = coefficients[2 * band + 1];
            double magnitude = Math.hypot(x, y);
            if (magnitude < threshold) continue;
            boolean audible = false;
            for (int p = 0; p < SensaExtendedReport.POINTS; p++) {
                int segment = pairs / SensaExtendedReport.POINTS;
                int start = WINDOW - pairs + p * segment;
                double projection = 0, norm = 0;
                for (int i = start; i < start + segment; i++) {
                    double carrier = (basis[2 * band][i] * x + basis[2 * band + 1][i] * y) / magnitude;
                    projection += carrier * residual[i];
                    norm += carrier * carrier;
                }
                // Require one equivalent sample of carrier energy before resolving a local amplitude.
                double value = magnitude + (norm >= 1 ? projection / norm : 0);
                if (analysis != null) {
                    analysis.carrier(side, band, p, value, hertz(selected[band]));
                    continue;
                }
                out.amplitudes[p] = level(value);
                out.frequencies[p] = selected[band];
                audible |= out.amplitudes[p] != 0;
            }
            if (audible) grip.bandCount++;
        }
    }

    private static int level(double value) {
        return (int)Math.max(0, Math.min(AMPLITUDE_MAX, Math.round(AMPLITUDE_MAX * value)));
    }
}
