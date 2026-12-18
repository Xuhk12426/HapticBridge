package dev.kishilab.diagnostics;

import java.util.Arrays;

/** Codec for the Interhaptics StreamBodyType 1 candidate. No USB API is used. */
final class SensaExtendedReport {
    static final int GRIPS = 2, BANDS = 3, POINTS = 4, TRANSIENTS = 2;
    static final int USB_REPORT_BYTES = 64;
    static final int SDK_DURATION_10_MS = 10, OPENNOW_DURATION_10_MS = 40;
    private static final int HEADER_BYTES = 5;
    private static final int STREAM_COMMAND = 0x0e;

    static final class Frame {
        int duration;
        final Grip[] grips = {new Grip(), new Grip()};

        Frame(int duration) { this.duration = duration; }
    }

    static final class Grip {
        int bandCount, transientCount;
        final Band[] bands = {new Band(), new Band(), new Band()};
        final Transient[] transients = {new Transient(), new Transient()};
    }

    static final class Band {
        final int[] amplitudes = new int[POINTS];
        final int[] frequencies = new int[POINTS];
    }

    static final class Transient {
        int amplitude, frequency, offset;
    }

    private SensaExtendedReport() { }

    /** The length field measures logical bytes. A padded record keeps the same field. */
    static int encode(Frame frame, byte[] report) {
        if (report.length != USB_REPORT_BYTES) throw new IllegalArgumentException("Expected a 64-byte report buffer.");
        Arrays.fill(report, (byte)0);
        report[0] = 2;
        report[3] = 1;
        report[4] = STREAM_COMMAND;
        Bits bits = new Bits(report, report.length);
        if (frame.duration == 0) throw new IllegalArgumentException("A stream frame needs a duration.");
        bits.put(frame.duration, 7);
        for (Grip grip : frame.grips) {
            requireRange(grip.bandCount, BANDS);
            requireRange(grip.transientCount, TRANSIENTS);
            for (int i = 0; i < grip.bandCount; i++) {
                bits.put(1, 1);
                for (int p = 0; p < POINTS; p++) {
                    bits.put(grip.bands[i].amplitudes[p], 6);
                    bits.put(grip.bands[i].frequencies[p], 7);
                }
            }
            if (grip.bandCount < BANDS) bits.put(0, 1);
            int previous = -1;
            for (int i = 0; i < grip.transientCount; i++) {
                Transient event = grip.transients[i];
                requireOffset(event.offset, previous, frame.duration);
                bits.put(1, 1);
                bits.put(event.amplitude, 6);
                bits.put(event.frequency, 7);
                bits.put(event.offset, 7);
                previous = event.offset;
            }
            if (grip.transientCount < TRANSIENTS) bits.put(0, 1);
        }
        int bytes = (bits.position + 7) / 8;
        report[1] = (byte)(bytes - 1);
        return bytes;
    }

    static Frame decode(byte[] report) {
        if (report.length < 7 || report.length > USB_REPORT_BYTES || report[0] != 2 || report[2] != 0 ||
                report[3] != 1 || report[4] != STREAM_COMMAND)
            throw new IllegalArgumentException("Invalid stream header.");
        int end = (report[1] & 255) + 1;
        if (end < 7 || end > report.length) throw new IllegalArgumentException("Invalid stream length.");
        Bits bits = new Bits(report, end);
        Frame frame = new Frame(bits.get(7));
        if (frame.duration == 0) throw new IllegalArgumentException("A stream frame needs a duration.");
        for (Grip grip : frame.grips) {
            while (grip.bandCount < BANDS && bits.get(1) != 0) {
                Band band = grip.bands[grip.bandCount++];
                for (int p = 0; p < POINTS; p++) {
                    band.amplitudes[p] = bits.get(6);
                    band.frequencies[p] = bits.get(7);
                }
            }
            int previous = -1;
            while (grip.transientCount < TRANSIENTS && bits.get(1) != 0) {
                Transient event = grip.transients[grip.transientCount++];
                event.amplitude = bits.get(6);
                event.frequency = bits.get(7);
                event.offset = bits.get(7);
                requireOffset(event.offset, previous, frame.duration);
                previous = event.offset;
            }
        }
        int bitPadding = end * Byte.SIZE - bits.position;
        if (bitPadding >= Byte.SIZE || bits.get(bitPadding) != 0)
            throw new IllegalArgumentException("Invalid stream bit padding.");
        for (int i = end; i < report.length; i++) {
            if (report[i] != 0) throw new IllegalArgumentException("Invalid stream report padding.");
        }
        return frame;
    }

    static boolean acknowledges(byte[] report, byte[] reply) {
        return acknowledges(report, reply, reply.length);
    }

    static boolean acknowledges(byte[] report, byte[] reply, int length) {
        if (report.length < 7 || report.length > USB_REPORT_BYTES || report[0] != 2 ||
                length < 7 || length > USB_REPORT_BYTES || length > reply.length || reply[0] != 1) return false;
        int end = (report[1] & 255) + 1;
        if (end < 7 || end > report.length || end > length) return false;
        for (int i = 1; i < end; i++) if (report[i] != reply[i]) return false;
        return true;
    }

    private static void requireOffset(int offset, int previous, int duration) {
        if (offset <= previous || offset >= duration)
            throw new IllegalArgumentException("Transient offsets must be ordered and inside the frame.");
    }

    private static void requireRange(int value, int max) {
        if (value < 0 || value > max) throw new IllegalArgumentException("Stream value outside its field.");
    }

    private static final class Bits {
        final byte[] bytes;
        final int limit;
        int position = HEADER_BYTES * Byte.SIZE;

        Bits(byte[] bytes, int length) {
            this.bytes = bytes;
            limit = length * Byte.SIZE;
        }

        void put(int value, int width) {
            requireRange(value, (1 << width) - 1);
            check(width);
            for (int shift = width - 1; shift >= 0; shift--, position++)
                bytes[position / 8] |= ((value >>> shift) & 1) << (7 - position % 8);
        }

        int get(int width) {
            check(width);
            int value = 0;
            for (int i = 0; i < width; i++, position++)
                value = (value << 1) | ((bytes[position / 8] >>> (7 - position % 8)) & 1);
            return value;
        }

        private void check(int width) {
            if (position + width > limit) throw new IllegalArgumentException("Truncated stream field.");
        }
    }
}
