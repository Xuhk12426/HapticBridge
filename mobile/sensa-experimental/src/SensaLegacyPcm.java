package dev.kishilab.diagnostics;

import java.util.Arrays;

/** Offline encoder and capture validator for PeaSyo's historical FE 79 packet. */
final class SensaLegacyPcm {
    static final int PAIRS = 12, REPORT_BYTES = 64, RATE = 4000;
    private static final int HEADER_BYTES = 10, CHECKSUM = HEADER_BYTES + PAIRS * 4;
    private static final byte[] HEADER = {0x55, (byte)0xaa, 0, 0, 0, 0, 0, 0x30, (byte)0xfe, 0x79};

    interface PairSink {
        void put(short left, short right);
    }

    interface PacketSink {
        /** Consumers needing to retain the report must copy it. */
        void put(byte[] report);
    }

    private SensaLegacyPcm() { }

    static void encode(short[] stereo, byte[] packet) {
        if (stereo.length != PAIRS * 2 || packet.length != REPORT_BYTES)
            throw new IllegalArgumentException("Expected 12 PCM pairs and one 64-byte report.");
        Arrays.fill(packet, (byte)0);
        System.arraycopy(HEADER, 0, packet, 0, HEADER_BYTES);
        for (int i = 0; i < stereo.length; i++) {
            packet[HEADER_BYTES + 2 * i] = (byte)stereo[i];
            packet[HEADER_BYTES + 2 * i + 1] = (byte)(stereo[i] >>> 8);
        }
        packet[CHECKSUM] = checksum(packet);
    }

    static short[] decode(byte[] packet) {
        if (packet.length != REPORT_BYTES) throw new IllegalArgumentException("Invalid PCM report length.");
        for (int i = 0; i < HEADER_BYTES; i++) {
            if (packet[i] != HEADER[i]) throw new IllegalArgumentException("Invalid PCM report header.");
        }
        if (packet[CHECKSUM] != checksum(packet)) throw new IllegalArgumentException("Invalid PCM XOR at byte 58.");
        for (int i = CHECKSUM + 1; i < packet.length; i++) {
            if (packet[i] != 0) throw new IllegalArgumentException("Invalid PCM report padding.");
        }
        short[] result = new short[PAIRS * 2];
        for (int i = 0; i < result.length; i++) {
            int at = HEADER_BYTES + 2 * i;
            result[i] = (short)((packet[at] & 255) | (packet[at + 1] << 8));
        }
        return result;
    }

    private static byte checksum(byte[] packet) {
        int value = 0;
        for (int i = 2; i < CHECKSUM; i++) value ^= packet[i] & 255;
        return (byte)value;
    }

    static final class Packetizer implements PairSink {
        private final PacketSink sink;
        private final short[] samples = new short[PAIRS * 2];
        private final byte[] packet = new byte[REPORT_BYTES];
        private int at;

        Packetizer(PacketSink sink) { this.sink = sink; }

        @Override public void put(short left, short right) {
            samples[at++] = left;
            samples[at++] = right;
            if (at == samples.length) flush();
        }

        void finish() {
            if (at == 0) return;
            Arrays.fill(samples, at, samples.length, (short)0);
            flush();
        }

        private void flush() {
            encode(samples, packet);
            at = 0;
            sink.put(packet);
        }
    }
}
