package dev.kishilab.diagnostics;

import java.util.Arrays;

/**
 * Profile G's production analysis and wire quantization followed by a digital
 * oscillator preview. Phase and transient envelopes are preview synthesis choices.
 */
final class SensaPcmPreview {
    private static final double TAU = 2 * Math.PI;
    private final SensaHdCapabilities caps;
    private final SensaUniversalProvider provider;
    private final byte[] wire = new byte[SensaExtendedReport.USB_REPORT_BYTES];
    private final int[][] previousCode = new int[2][3];
    private final double[][] phase = new double[2][3], previousLevel = new double[2][3];
    private final double[][] eventTail = new double[2][7];
    private long clipped;

    SensaPcmPreview(SensaPreviewTarget target) {
        if (target == null) throw new IllegalArgumentException("A preview target is required.");
        caps = target.capabilities();
        provider = new SensaUniversalProvider(caps);
        reset();
    }

    int pairs() { return caps.mode.pairs(); }
    long clippedSamples() { return clipped; }

    void reset() {
        provider.reset();
        for (int side = 0; side < 2; side++) {
            Arrays.fill(previousCode[side], -1);
            Arrays.fill(phase[side], 0);
            Arrays.fill(previousLevel[side], 0);
            Arrays.fill(eventTail[side], 0);
        }
    }

    void render(short[] input, short[] output, boolean continuous) {
        if (input.length != 2 * pairs() || output.length != input.length)
            throw new IllegalArgumentException("Expected one complete stereo preview slot.");
        if (!continuous) reset();
        SensaExtendedReport.Frame logical = provider.render(input, continuous);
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

    private void synthesize(SensaExtendedReport.Grip grip, int side, short[] output) {
        int n = pairs();
        double[] mix = new double[n];
        System.arraycopy(eventTail[side], 0, mix, 0, eventTail[side].length);
        Arrays.fill(eventTail[side], 0);
        boolean[] used = new boolean[3];
        int[] match = {-1, -1, -1};
        // Match nearby carriers across slots before assigning new oscillators.
        for (int b = 0; b < grip.bandCount; b++) {
            int code = grip.bands[b].frequencies[0], best = 9;
            for (int old = 0; old < 3; old++) {
                int distance = previousCode[side][old] < 0 ? 128 : Math.abs(code - previousCode[side][old]);
                if (!used[old] && distance < best) { best = distance; match[b] = old; }
            }
            if (match[b] >= 0) used[match[b]] = true;
        }
        double[] nextPhase = new double[3], nextLevel = new double[3];
        int[] nextCode = {-1, -1, -1};
        for (int b = 0; b < grip.bandCount; b++) {
            SensaExtendedReport.Band band = grip.bands[b];
            int old = match[b];
            double angle = old < 0 ? 0 : phase[side][old];
            double start = old < 0 ? 0 : previousLevel[side][old];
            for (int i = 0; i < n; i++) {
                double key = (i + 0.5) * 4 / n - 0.5;
                double amplitude;
                if (key < 0) amplitude = start + (band.amplitudes[0] / 63.0 - start) * (key + 0.5) * 2;
                else if (key >= 3) amplitude = band.amplitudes[3] / 63.0;
                else {
                    int k = (int)key;
                    amplitude = (band.amplitudes[k] + (key - k) * (band.amplitudes[k + 1] - band.amplitudes[k])) / 63.0;
                }
                int k = Math.min(3, Math.max(0, (int)Math.floor(key)));
                double fraction = Math.max(0, Math.min(1, key - k));
                double code = band.frequencies[k] + (k == 3 ? 0 : fraction * (band.frequencies[k + 1] - band.frequencies[k]));
                mix[i] += amplitude * Math.sin(angle);
                angle += TAU * (30 + 370 * code / 127) / SensaSpectralRenderer.RATE;
                if (angle >= TAU) angle -= TAU;
            }
            nextPhase[b] = angle;
            nextLevel[b] = band.amplitudes[3] / 63.0;
            nextCode[b] = band.frequencies[3];
        }
        for (int e = 0; e < grip.transientCount; e++) {
            SensaExtendedReport.Transient hit = grip.transients[e];
            int at = Math.min(n - 1, hit.offset * n / caps.mode.duration);
            double hz = SensaSpectralRenderer.hertz(hit.frequency);
            // A short causal, decaying pulse preserves the encoded onset.
            for (int j = 0; j < 8; j++) {
                double value = hit.amplitude / 63.0 * Math.cos(TAU * hz * j / SensaSpectralRenderer.RATE) * (1 - j / 8.0);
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
