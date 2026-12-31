package dev.kishilab.diagnostics;

/** Explicit per-profile digital amplitude mapping, never a frequency correction or actuator calibration. */
public final class HapticResponseCurve {
    private static final int[] INPUT = {0, 5, 15, 30, 60, 100};
    public static final HapticResponseCurve IDENTITY = new HapticResponseCurve(INPUT);
    private static volatile HapticResponseCurve profileF = IDENTITY, profileG = IDENTITY;
    private final int[] output;
    private final boolean identity;

    private HapticResponseCurve(int[] values) {
        output = values.clone();
        identity = java.util.Arrays.equals(INPUT, output);
    }

    public static int size() { return INPUT.length; }
    public static int inputAt(int index) { return INPUT[index]; }
    public int outputAt(int index) { return output[index]; }
    public boolean isIdentity() { return identity; }
    public static HapticResponseCurve current(boolean universal) { return universal ? profileG : profileF; }
    public static void configure(boolean universal, HapticResponseCurve curve) {
        if (curve == null) curve = IDENTITY;
        if (universal) profileG = curve; else profileF = curve;
    }

    public HapticResponseCurve withPoint(int index, int value) {
        if (index <= 0 || index >= size() - 1) return this; // silence and full-scale anchors
        int[] next = output.clone();
        next[index] = Math.max(next[index - 1], Math.min(Math.min(next[index + 1], 2 * INPUT[index]), value));
        return new HapticResponseCurve(next);
    }

    public String encode() {
        StringBuilder result = new StringBuilder();
        for (int i = 0; i < output.length; i++) {
            if (i != 0) result.append(',');
            result.append(output[i]);
        }
        return result.toString();
    }

    public static HapticResponseCurve decode(String encoded) {
        if (encoded == null || encoded.length() > 32) return IDENTITY;
        String[] fields = encoded.split(",", -1);
        if (fields.length != size()) return IDENTITY;
        int[] values = new int[size()];
        try {
            for (int i = 0; i < size(); i++) {
                if (!fields[i].matches("[0-9]{1,3}")) return IDENTITY;
                values[i] = Integer.parseInt(fields[i]);
                if (values[i] < 0 || values[i] > Math.min(100, 2 * INPUT[i]) ||
                        i > 0 && values[i] < values[i - 1]) return IDENTITY;
            }
        } catch (NumberFormatException invalid) { return IDENTITY; }
        if (values[0] != 0 || values[size()-1] != 100) return IDENTITY;
        return new HapticResponseCurve(values);
    }

    public double gainForPeak(int peak) {
        if (identity || peak <= 0) return 1;
        double x = 100.0 * Math.min(PcmStrength.FULL_SCALE, peak) / PcmStrength.FULL_SCALE;
        int i = 1;
        while (i < size()-1 && x > INPUT[i]) i++;
        double y = output[i-1] + (output[i] - output[i-1]) *
                (x - INPUT[i-1]) / (INPUT[i] - INPUT[i-1]);
        return Math.max(0, Math.min(2, y / x));
    }

    /** Playback-local causal peak context; no buffering or lookahead. Same gain on both grips. */
    static final class GainState {
        private final HapticResponseCurve curve;
        private final int[] peaks;
        private int next;
        GainState(HapticResponseCurve curve, int pairs) {
            this.curve = curve;
            peaks = new int[Math.max(1, 120 / pairs)];
        }
        void reset() { java.util.Arrays.fill(peaks, 0); next = 0; }
        double gain(short[] stereo, boolean continuous) {
            if (curve.identity) return 1; // leave the original processing bit-for-bit untouched
            if (!continuous) reset();
            int peak = 0;
            for (short sample : stereo) peak = Math.max(peak, Math.abs((int) sample));
            if (peak == 0) { reset(); return 1; }
            peaks[next] = peak; next = (next + 1) % peaks.length;
            for (int previous : peaks) peak = Math.max(peak, previous);
            double gain = curve.gainForPeak(peak);
            if (!continuous) reset();
            return gain;
        }
    }
}