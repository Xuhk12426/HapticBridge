package dev.kishilab.diagnostics;

/** Kishi V2 Pro framing and unchanged 0.1.5 diagnostic fixtures. */
final class HyperSenseProtocol {
    static final int FRAME_BYTES = 64;
    static final int PAIRS_PER_FRAME = 12;
    static final int NOMINAL_RATE = 18_000;
    static final int TARGET_PACKET_RATE = NOMINAL_RATE / PAIRS_PER_FRAME;
    static final int MAX_FRAMES = TARGET_PACKET_RATE / 2;
    static final int PEAK_LIMIT = 12_000;

    enum ReferenceTrial {
        BASELINE(NOMINAL_RATE, 8500, 0, 0),
        RATE_MATCHED(12_000, 8500, 0, 0),
        SETTLING(NOMINAL_RATE, 8500, 245, 0),
        KEEPALIVE(NOMINAL_RATE, 8500, 245, 6),
        AMPLITUDE(NOMINAL_RATE, 12_000, 0, 0),
        CHANNEL_A(12_000, 8500, 0, 0),
        CHANNEL_B(12_000, 8500, 0, 0);

        final int synthesisRate;
        final int peak;
        final int warmupMs;
        final int keepalives;

        ReferenceTrial(int synthesisRate, int peak, int warmupMs, int keepalives) {
            this.synthesisRate = synthesisRate;
            this.peak = peak;
            this.warmupMs = warmupMs;
            this.keepalives = keepalives;
        }
    }

    private static final byte[] HEADER = {0x55, (byte) 0xaa, 0, 0, 0, 0, 0, 0x30, (byte) 0xfe, 0x79};
    private static final int[][] ENABLE = {
        {0x08, 0x06, 0x00, 0x21}, {0x05, 0x84, 0x00}, {0x00, 0x8a, 0x00, 0x00},
        {0x0c, 0x8a, 0x00}, {0x0c, 0x8b, 0x00}, {0x0c, 0x8a, 0x00}
    };

    private HyperSenseProtocol() { }

    static byte[][] startupReports() {
        byte[][] reports = new byte[ENABLE.length][];
        for (int report = 0; report < ENABLE.length; report++) {
            int[] command = ENABLE[report];
            byte[] bytes = new byte[90];
            bytes[5] = (byte) (command.length - 2);
            for (int field = 0; field < command.length; field++) bytes[6 + field] = (byte) command[field];
            bytes[88] = xor(bytes, 2, 88);
            reports[report] = bytes;
        }
        return reports;
    }

    static byte[] featureReport(int commandClass, int commandId, int... arguments) {
        byte[] bytes = new byte[90];
        bytes[5] = (byte) arguments.length;
        bytes[6] = (byte) commandClass;
        bytes[7] = (byte) commandId;
        for (int i = 0; i < arguments.length; i++) bytes[8 + i] = (byte) arguments[i];
        bytes[88] = xor(bytes, 2, 88);
        return bytes;
    }

    static byte[] silentFrame() {
        byte[] frame = new byte[FRAME_BYTES];
        encode(frame, new short[0], 0);
        return frame;
    }

    static void encode(byte[] frame, short[] stereo, int offset) {
        framePcm(frame, stereo, offset, -PEAK_LIMIT, PEAK_LIMIT);
    }

    // The firmware reads signed PCM16 words. Keep the legacy guard on existing profiles.
    static void encodeFirmwareNative(byte[] frame, short[] stereo, int offset) {
        framePcm(frame, stereo, offset, Short.MIN_VALUE, Short.MAX_VALUE);
    }

    static void framePcm(byte[] frame, short[] stereo, int offset, int minimum, int maximum) {
        System.arraycopy(HEADER, 0, frame, 0, HEADER.length);
        for (int i = 0; i < PAIRS_PER_FRAME * 2; i++) {
            int value = offset + i < stereo.length ? stereo[offset + i] : 0;
            value = Math.max(minimum, Math.min(maximum, value));
            frame[10 + i * 2] = (byte) value;
            frame[11 + i * 2] = (byte) (value >> 8);
        }
        for (int i = 58; i < FRAME_BYTES; i++) frame[i] = 0;
        frame[62] = xor(frame, 2, 62);
    }

    static int frameCount(short[] stereo) {
        if (stereo.length % 2 != 0 || stereo.length > MAX_FRAMES * PAIRS_PER_FRAME * 2) {
            throw new IllegalArgumentException("PCM must contain complete stereo pairs and fit the test duration.");
        }
        return (stereo.length / 2 + PAIRS_PER_FRAME - 1) / PAIRS_PER_FRAME;
    }

    static short[] cue(boolean a, boolean b) {
        int samples = NOMINAL_RATE / 5;
        short[] stereo = new short[samples * 2];
        for (int i = 0; i < samples; i++) {
            double fade = Math.min(1.0, Math.min(i, samples - 1 - i) / 270.0);
            double phase = 2.0 * Math.PI * i / NOMINAL_RATE;
            if (a) stereo[i * 2] = (short) Math.round(5000 * fade * Math.sin(240 * phase));
            if (b) stereo[i * 2 + 1] = (short) Math.round(5000 * fade * Math.sin((a ? 200 : 240) * phase));
        }
        return stereo;
    }

    static short[] referenceCue(ReferenceTrial trial) {
        int samples = NOMINAL_RATE * 2 / 5;
        short[] stereo = new short[samples * 2];
        for (int i = 0; i < samples; i++) {
            double fade = Math.min(1.0, Math.min(i, samples - 1 - i) / 360.0);
            short value = (short) Math.round(trial.peak * fade * Math.sin(2 * Math.PI * 240 * i / trial.synthesisRate));
            stereo[i * 2] = trial == ReferenceTrial.CHANNEL_B ? 0 : value;
            stereo[i * 2 + 1] = trial == ReferenceTrial.CHANNEL_A ? 0 : value;
        }
        return stereo;
    }

    // CRC-8 with polynomial 1 and initial value 0 reduces to byte XOR.
    private static byte xor(byte[] data, int from, int until) {
        byte value = 0;
        for (int i = from; i < until; i++) value ^= data[i];
        return value;
    }
}
