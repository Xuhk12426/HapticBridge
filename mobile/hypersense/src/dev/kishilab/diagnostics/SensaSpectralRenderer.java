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
    private static final double[][] GRAM = new double[2 * FREQUENCIES][2 * FREQUENCIES];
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
        for (int a = 0; a < 2 * FREQUENCIES; a++) for (int b = 0; b <= a; b++) {
            double[] x = (a & 1) == 0 ? EVEN[a / 2] : ODD[a / 2];
            double[] y = (b & 1) == 0 ? EVEN[b / 2] : ODD[b / 2];
            double dot = 0;
            for (int i = 0; i < WINDOW; i++) dot += WEIGHT[i] * x[i] * y[i];
            GRAM[a][b] = GRAM[b][a] = dot;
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
    private final double[] projections = new double[2 * FREQUENCIES];
    private final double[][] pairWork = new double[4][5];
    private final double[] coefficientsScratch = new double[4];
    private final int[] pairTerms = new int[4];
    private final SlotModel model = new SlotModel();
    private final double[] lastSinglePitch = new double[SensaExtendedReport.GRIPS];
    private int bands;
    private double mean;
    private boolean refinePairs;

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
        Arrays.fill(lastSinglePitch, 0);
        model.reset();
    }

    static double hertz(int code) {
        return 30 + 370.0 * code / (FREQUENCIES - 1);
    }

    void render(short[] stereo, SensaExtendedReport.Frame frame) {
        render(stereo, frame, true);
    }

    void render(short[] stereo, SensaExtendedReport.Frame frame, boolean allowEvents) {
        renderLimited(stereo, frame, allowEvents, 3);
    }

    /** Fit the available carriers directly for routes with fewer bands. */
    void renderLimited(short[] stereo, SensaExtendedReport.Frame frame, boolean allowEvents, int limit) {
        if (stereo.length != SLOT_PAIRS * 2 || frame.duration < SLOT_MS)
            throw new IllegalArgumentException("Expected a 10 ms slot of 4 kHz stereo.");
        if (limit < 1 || limit > SensaExtendedReport.BANDS) throw new IllegalArgumentException("Invalid band limit.");
        decompose(stereo, frame, allowEvents, SLOT_PAIRS, limit, null);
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
        refinePairs = analysis == null;
        int start = WINDOW - pairs;
        for (int side = 0; side < histories.length; side++) {
            double[] history = histories[side];
            System.arraycopy(history, pairs, history, 0, start);
            for (int i = 0; i < pairs; i++) history[start + i] = stereo[2 * i + side] / 32768.0;
            SensaExtendedReport.Grip grip = frame == null ? null : frame.grips[side];
            if (isSilent(history, start)) {
                lastSinglePitch[side] = 0;
                if (grip != null) grip.bandCount = grip.transientCount = 0;
                else Arrays.fill(history, 0);
                continue;
            }
            System.arraycopy(history, 0, signal, 0, WINDOW);
            if (grip != null && model.apply(stereo, side, grip)) {
                double pitch = model.middlePitch(pairs);
                double change = Math.abs(pitch - lastSinglePitch[side]);
                // A moving single carrier can resemble a close pair over the long
                // window. Keep the current-slot estimate while its pitch moves.
                boolean moving = lastSinglePitch[side] != 0 && change > 2 && change < 15;
                lastSinglePitch[side] = pitch;
                if (moving) continue;
                if (!hasResolvedClosePair(grip, limit)) {
                    if (pairs != 3 * SLOT_PAIRS || change >= .1 || !stationary(pitch)) continue;
                    refinePairs = false;
                    fit(limit);
                    refinePairs = true;
                }
                grip.bandCount = grip.transientCount = 0;
                writeAmplitudes(grip, pairs, null, side);
                continue;
            }
            lastSinglePitch[side] = 0;
            fit(limit);
            boolean broadband = grip != null && isBroadband(stereo, side, pairs, limit);
            int count = allowEvents ? findAttacks(history, analysis != null) : 0;
            if (count > 0) fit(limit);
            writeTransients(grip, count, analysis, side);
            writeAmplitudes(grip, pairs, analysis, side);
            if (broadband && count == 0) {
                // Recover a bounded portion of the residual energy on noise.
                for (int b=0; b<grip.bandCount; b++) for (int p=0; p<4; p++)
                    grip.bands[b].amplitudes[p] = Math.min(63, (int)Math.round(grip.bands[b].amplitudes[p]*1.12));
            }
            if (!allowEvents) model.sparse(stereo, side, grip);
        }
    }

    // Noise does not have stable sinusoidal phase. Use the measured power in
    // frequency ranges when no small set of carriers explains the waveform.
    private boolean isBroadband(short[] stereo, int side, int pairs, int limit) {
        double total = 0, error = 0, peak = 0;
        int start = WINDOW - pairs;
        for (int i = 0; i < WINDOW; i++) {
            double v = signal[i] - mean;
            total += WEIGHT[i] * v * v;
            error += WEIGHT[i] * residual[i] * residual[i];
            if (i >= start) peak = Math.max(peak, Math.abs(signal[i]));
        }
        if (total < .01 || error < .70 * total || peak * peak > .06 * total
                || model.hasTonalSegment(stereo, side)) return false;
        double sum = 0, largest = 0;
        double[] powers = new double[3];
        for (int code = 0; code < FREQUENCIES; code++) {
            double x = 0, y = 0;
            for (int i = 0; i < WINDOW; i++) {
                double value = WEIGHT[i] * (signal[i] - mean);
                x += value * EVEN[code][i];
                y += value * ODD[code][i];
            }
            double power = Math.max(0, (x*x*NORM_ODD[code] + y*y*NORM_EVEN[code]
                - 2*x*y*CROSS[code]) * INVERSE_DET[code]);
            powers[Math.min(limit - 1, code * limit / FREQUENCIES)] += power;
            sum += power; largest = Math.max(largest, power);
        }
        if (sum <= 0 || largest > .09 * sum) return false;
        for (int band = 0; band < limit; band++) if (powers[band] < .15 * sum) return false;
        return true;
    }

    // Verify the slot frequency against the entire history before fitting
    // grid leakage. A real second voice violates the sinusoidal recurrence.
    private boolean stationary(double hz) {
        double k = 2 * Math.cos(2 * Math.PI * hz * 4 / 4000);
        double sum = 0, square = 0;
        for (int i = 4; i < WINDOW - 4; i++) {
            double r = signal[i-4] + signal[i+4] - k * signal[i];
            sum += r;
            square += r*r;
        }
        int n = WINDOW - 8;
        return square - sum*sum/n <= n * 4.0 / (32768.0 * 32768.0);
    }

    private boolean hasResolvedClosePair(SensaExtendedReport.Grip grip, int limit) {
        if (grip.bandCount == 0 || limit < 2) return false;
        int code = grip.bands[0].frequencies[0];
        double center = 0, total = 0, x = 0, y = 0;
        for (int i = 0; i < WINDOW; i++) center += WEIGHT[i] * signal[i];
        center /= SUM_WEIGHT;
        for (int i = 0; i < WINDOW; i++) {
            double v = signal[i] - center;
            total += WEIGHT[i] * v * v;
            x += WEIGHT[i] * v * EVEN[code][i];
            y += WEIGHT[i] * v * ODD[code][i];
        }
        double explained = (x * x * NORM_ODD[code] + y * y * NORM_EVEN[code]
            - 2 * x * y * CROSS[code]) * INVERSE_DET[code];
        if (total <= 0 || total - explained < .003 * total) return false;
        fit(limit);
        if (bands < 2 || Math.abs(selected[0] - selected[1]) > 20) return false;
        double error = 0;
        for (int i = 0; i < WINDOW; i++) error += WEIGHT[i] * residual[i] * residual[i];
        return error < .01 * total && Math.hypot(coefficients[2], coefficients[3]) >= .02;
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
            if (refinePairs && bands == 2 && Math.abs(selected[0] - selected[1]) <= 20) refineClosePair();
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
        if (refinePairs && bands == 2 && Math.abs(selected[0] - selected[1]) <= 20) refineClosePair();
    }

    // Compare nearby pairs jointly. Sequential subtraction can put both voices on
    // the shoulders of a close pair. Keep the pair only when the weighted fit improves.
    private void refineClosePair() {
        double total = 0, error = 0;
        for (int i = 0; i < WINDOW; i++) {
            double v = signal[i] - mean;
            total += WEIGHT[i] * v * v;
            error += WEIGHT[i] * residual[i] * residual[i];
        }
        if (total <= 0 || error > .08 * total) return;
        int center = (selected[0] + selected[1]) / 2;
        int first = Math.max(0, center - 12), last = Math.min(FREQUENCIES - 1, center + 12);
        for (int code = first; code <= last; code++) for (int part = 0; part < 2; part++) {
            double[] wave = part == 0 ? EVEN[code] : ODD[code];
            double value = 0;
            for (int i = 0; i < WINDOW; i++) value += WEIGHT[i] * (signal[i] - mean) * wave[i];
            projections[2 * code + part] = value;
        }
        double best = pairPower(selected[0], selected[1]);
        int aBest = selected[0], bBest = selected[1];
        for (int a = first; a < last; a++) for (int b = a + 1; b <= last; b++) {
            double power = pairPower(a, b);
            if (power > best + 1e-9) { best = power; aBest = a; bBest = b; }
        }
        if (aBest == selected[0] && bBest == selected[1]) return;
        int oldA = selected[0], oldB = selected[1];
        selected[0] = aBest; selected[1] = bBest;
        if (!solve()) { selected[0] = oldA; selected[1] = oldB; solve(); }
    }

    private double pairPower(int a, int b) {
        int[] terms = pairTerms;
        terms[0] = 2 * a; terms[1] = 2 * a + 1; terms[2] = 2 * b; terms[3] = 2 * b + 1;
        // The original pair can extend beyond the search interval.
        for (int i = 0; i < 4; i++) {
            int term = terms[i];
            if (term / 2 < (selected[0] + selected[1]) / 2 - 12 ||
                    term / 2 > (selected[0] + selected[1]) / 2 + 12) {
                double dot = 0;
                double[] wave = (term & 1) == 0 ? EVEN[term / 2] : ODD[term / 2];
                for (int n = 0; n < WINDOW; n++) dot += WEIGHT[n] * (signal[n] - mean) * wave[n];
                projections[term] = dot;
            }
            for (int j = 0; j < 4; j++) pairWork[i][j] = GRAM[term][terms[j]];
            pairWork[i][4] = projections[term];
        }
        for (int i = 0; i < 4; i++) {
            double pivot = pairWork[i][i];
            if (pivot < 1e-8) return -1;
            for (int row = i + 1; row < 4; row++) {
                double ratio = pairWork[row][i] / pivot;
                for (int col = i + 1; col <= 4; col++) pairWork[row][col] -= ratio * pairWork[i][col];
            }
        }
        double[] solution = coefficientsScratch;
        for (int i = 3; i >= 0; i--) {
            double value = pairWork[i][4];
            for (int j = i + 1; j < 4; j++) value -= pairWork[i][j] * solution[j];
            solution[i] = value / pairWork[i][i];
        }
        if (Math.hypot(solution[0], solution[1]) > 1.25 || Math.hypot(solution[2], solution[3]) > 1.25) return -1;
        double power = 0;
        for (int i = 0; i < 4; i++) power += projections[terms[i]] * solution[i];
        return power;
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
