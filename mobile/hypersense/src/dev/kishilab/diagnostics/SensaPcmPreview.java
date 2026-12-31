package dev.kishilab.diagnostics;

import java.util.Arrays;

/**
 * Profile G's production analysis followed by a digital oscillator preview.
 * Real V2 reference output preserves analysis precision until its signed PCM16
 * packet. Alternate emulated targets retain their own wire quantization.
 */
final class SensaPcmPreview implements SensaSpectralRenderer.Analysis {
    private static final double TAU = 2 * Math.PI;
    private final SensaHdCapabilities caps;
    private final SensaUniversalProvider provider;
    private final SensaSpectralRenderer reference;
    private final double[][][] refAmplitude = new double[2][3][4], refHz = new double[2][3][4];
    private final int[] refBands = new int[2], refEvents = new int[2];
    private final double[][] refEventAmplitude = new double[2][2], refEventSeconds = new double[2][2];
    private final byte[] wire = new byte[SensaExtendedReport.USB_REPORT_BYTES];
    private final int[][] previousCode = new int[2][3];
    private final double[][] phase = new double[2][3], previousLevel = new double[2][3];
    private final double[][] eventTail = new double[2][7];
    private long clipped;
    private double outputGain = 1;

    SensaPcmPreview(SensaPreviewTarget target) {
        if (target == null) throw new IllegalArgumentException("A preview target is required.");
        caps = target.capabilities();
        provider = target == SensaPreviewTarget.V2 ? null : new SensaUniversalProvider(caps);
        reference = target == SensaPreviewTarget.V2 ? new SensaSpectralRenderer() : null;
        reset();
    }

    int pairs() { return caps.mode.pairs(); }
    long clippedSamples() { return clipped; }

    void reset() {
        if (provider != null) provider.reset();
        if (reference != null) reference.reset();
        for (int side = 0; side < 2; side++) {
            Arrays.fill(previousCode[side], -1);
            Arrays.fill(phase[side], 0);
            Arrays.fill(previousLevel[side], 0);
            Arrays.fill(eventTail[side], 0);
        }
    }

    void render(short[] input, short[] output, boolean continuous) {
        render(input, output, continuous, 1);
    }

    void render(short[] input, short[] output, boolean continuous, double gain) {
        outputGain = gain;
        if (input.length != 2 * pairs() || output.length != input.length)
            throw new IllegalArgumentException("Expected one complete stereo preview slot.");
        if (gain == 0) { reset(); Arrays.fill(output, (short)0); return; }
        if (!continuous) reset();
        if (reference != null) {
            Arrays.fill(refBands, 0);
            Arrays.fill(refEvents, 0);
            for (int side = 0; side < 2; side++) for (int b = 0; b < 3; b++) {
                Arrays.fill(refAmplitude[side][b], 0);
                Arrays.fill(refHz[side][b], 0);
            }
            reference.analyzeReference(input, this);
            Arrays.fill(output, (short)0);
            for (int side = 0; side < 2; side++) synthesize(null, side, output);
            if (!continuous) reset();
            return;
        }
        SensaExtendedReport.Frame logical = provider.render(input, continuous, gain);
        provider.encode(wire);
        // Ultra has its own compact report. Decode the same quantized fields
        // written by its production encoder without sending that report to V2.
        SensaExtendedReport.Frame decoded = caps.route == SensaHdProtocol.Route.ULTRA ?
                decodeUltra() : SensaExtendedReport.decode(wire);
        if (decoded.duration != logical.duration) throw new IllegalStateException("Invalid preview duration.");
        Arrays.fill(output, (short)0);
        for (int side = 0; side < 2; side++) synthesize(decoded.grips[side], side, output);
        if (!continuous) reset();
    }

    private static double unit(double value) {
        return Double.isFinite(value) ? Math.max(0, Math.min(1, value)) : 0;
    }

    @Override public void carrier(int side, int band, int point, double amplitude, double hz) {
        if (band >= 3) return;
        refAmplitude[side][band][point] = unit(amplitude * outputGain);
        refHz[side][band][point] = Math.max(30, Math.min(400, hz));
        refBands[side] = Math.max(refBands[side], band + 1);
    }

    @Override public void impulse(int side, double seconds, double amplitude) {
        int e = refEvents[side];
        if (e >= 2) return;
        refEventAmplitude[side][e] = unit(amplitude * outputGain);
        refEventSeconds[side][e] = seconds;
        refEvents[side]++;
    }

    private SensaExtendedReport.Frame decodeUltra() {
        SensaExtendedReport.Frame frame = new SensaExtendedReport.Frame(caps.mode.duration);
        // Header and duration occupy the first 47 bits. Each grip has a
        // presence bit, four amplitude/frequency points, and two terminators.
        int bit = 47;
        for (SensaExtendedReport.Grip grip : frame.grips) {
            if (get(bit++, 1) != 1) throw new IllegalStateException("Invalid Ultra band.");
            grip.bandCount = 1;
            for (int p = 0; p < 4; p++) {
                grip.bands[0].amplitudes[p] = get(bit, 6); bit += 6;
                grip.bands[0].frequencies[p] = get(bit, 7); bit += 7;
            }
            if (get(bit, 2) != 0) throw new IllegalStateException("Invalid Ultra terminator.");
            bit += 2;
        }
        return frame;
    }

    private int get(int bit, int count) {
        int value = 0;
        for (int i = 0; i < count; i++, bit++)
            value = (value << 1) | ((wire[bit / 8] >>> (7 - bit % 8)) & 1);
        return value;
    }

    private double amplitude(boolean precise, int side, int bandIndex, SensaExtendedReport.Band band, int point) {
        return precise ? refAmplitude[side][bandIndex][point] : band.amplitudes[point] / 63.0;
    }

    private void synthesize(SensaExtendedReport.Grip grip, int side, short[] output) {
        int n = pairs();
        boolean precise = grip == null;
        int bandCount = precise ? refBands[side] : grip.bandCount;
        int eventCount = precise ? refEvents[side] : grip.transientCount;
        double[] mix = new double[n];
        System.arraycopy(eventTail[side], 0, mix, 0, eventTail[side].length);
        Arrays.fill(eventTail[side], 0);
        boolean[] used = new boolean[3];
        int[] match = {-1, -1, -1};
        // Match nearby carriers across slots before assigning new oscillators.
        for (int b = 0; b < bandCount; b++) {
            int code = precise ? (int)Math.round((refHz[side][b][0] - 30) * 127 / 370) : grip.bands[b].frequencies[0], best = 9;
            for (int old = 0; old < 3; old++) {
                int distance = previousCode[side][old] < 0 ? 128 : Math.abs(code - previousCode[side][old]);
                if (!used[old] && distance < best) { best = distance; match[b] = old; }
            }
            if (match[b] >= 0) used[match[b]] = true;
        }
        double[] nextPhase = new double[3], nextLevel = new double[3];
        int[] nextCode = {-1, -1, -1};
        for (int b = 0; b < bandCount; b++) {
            SensaExtendedReport.Band band = precise ? null : grip.bands[b];
            int old = match[b];
            double angle = old < 0 ? 0 : phase[side][old];
            double start = old < 0 ? 0 : previousLevel[side][old];
            for (int i = 0; i < n; i++) {
                double key = (i + 0.5) * 4 / n - 0.5;
                double amplitude;
                if (key < 0) amplitude = start + (amplitude(precise, side, b, band, 0) - start) * (key + 0.5) * 2;
                else if (key >= 3) amplitude = amplitude(precise, side, b, band, 3);
                else {
                    int k = (int)key;
                    double a = amplitude(precise, side, b, band, k), next = amplitude(precise, side, b, band, k + 1);
                    amplitude = precise ? a + (key - k) * (next - a) :
                            (band.amplitudes[k] + (key - k) * (band.amplitudes[k + 1] - band.amplitudes[k])) / 63.0;
                }
                int k = Math.min(3, Math.max(0, (int)Math.floor(key)));
                double fraction = Math.max(0, Math.min(1, key - k));
                double hz0 = precise ? refHz[side][b][k] : SensaSpectralRenderer.hertz(band.frequencies[k]);
                double hz1 = k == 3 ? hz0 : precise ? refHz[side][b][k + 1] : SensaSpectralRenderer.hertz(band.frequencies[k + 1]);
                mix[i] += amplitude * Math.sin(angle);
                // Preserve previous arithmetic/PCM for all non-reference emulated targets.
                double code = precise ? 0 : band.frequencies[k] + (k == 3 ? 0 : fraction * (band.frequencies[k + 1] - band.frequencies[k]));
                angle += TAU * (precise ? hz0 + fraction * (hz1 - hz0) : 30 + 370 * code / 127) / SensaSpectralRenderer.RATE;
                if (angle >= TAU) angle -= TAU;
            }
            nextPhase[b] = angle;
            nextLevel[b] = amplitude(precise, side, b, band, 3);
            nextCode[b] = precise ? (int)Math.round((refHz[side][b][3] - 30) * 127 / 370) : band.frequencies[3];
        }
        for (int e = 0; e < eventCount; e++) {
            SensaExtendedReport.Transient hit = precise ? null : grip.transients[e];
            int at = precise ? Math.max(0, Math.min(n - 1, (int)Math.round(refEventSeconds[side][e] * SensaSpectralRenderer.RATE))) : Math.min(n - 1, hit.offset * n / caps.mode.duration);
            double hz = precise ? SensaSpectralRenderer.hertz(24) : SensaSpectralRenderer.hertz(hit.frequency);
            double strength = precise ? refEventAmplitude[side][e] : hit.amplitude / 63.0;
            // A short causal, decaying pulse preserves the encoded onset.
            for (int j = 0; j < 8; j++) {
                double value = strength * Math.cos(TAU * hz * j / SensaSpectralRenderer.RATE) * (1 - j / 8.0);
                if (at + j < n) mix[at + j] += value;
                else eventTail[side][at + j - n] += value;
            }
        }
        for (int i = 0; i < n; i++) {
            long sample = Math.round(mix[i] * 32768);
            if (sample > Short.MAX_VALUE || sample < Short.MIN_VALUE) clipped++;
            output[2 * i + side] = (short)Math.max(Short.MIN_VALUE, Math.min(Short.MAX_VALUE, sample));
        }
        System.arraycopy(nextPhase, 0, phase[side], 0, 3);
        System.arraycopy(nextLevel, 0, previousLevel[side], 0, 3);
        System.arraycopy(nextCode, 0, previousCode[side], 0, 3);
    }
}
