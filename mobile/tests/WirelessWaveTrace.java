package dev.kishilab.diagnostics;

import dev.hapticbridge.mobile.WirelessReceiver;
import java.io.IOException;
import java.io.OutputStream;
import java.io.PrintWriter;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.Locale;

/** Runs production playback against a virtual USB clock and records the actual packet encoder output. */
public final class WirelessWaveTrace {
    private static final long NETWORK_NS = 5_000_000;
    private static final long SCHEDULER_STALL_NS = 3_000_000;
    private static final int FLOAT_PACKET_BYTES = 1920;
    private static final int WIRE_PACKET_BYTES = 960;

    public static void main(String[] args) throws Exception {
        ByteBuffer input = ByteBuffer.wrap(Files.readAllBytes(Paths.get(args[0]))).order(ByteOrder.LITTLE_ENDIAN);
        byte[] wire = Files.readAllBytes(Paths.get(args[1]));
        if (input.getInt(0) != 0x46464952 || input.getInt(8) != 0x45564157)
            throw new IOException("Expected a RIFF/WAVE capture.");
        input.position(12);
        boolean format = false;
        while (input.remaining() >= 8) {
            int id = input.getInt();
            int size = input.getInt();
            int start = input.position();
            if (size < 0 || size > input.remaining()) throw new IOException("Invalid WAV chunk.");
            if (id == 0x20746d66 && size >= 16) {
                format = input.getShort(start) == 3 && input.getShort(start + 2) == 2 &&
                        input.getInt(start + 4) == 48000 && input.getShort(start + 14) == 32;
            }
            if (id == 0x61746164 && format) {
                input.limit(start + size);
                if (size / 2 != wire.length) throw new IOException("The wire payload does not match the source length.");
                trace(input, wire, args[2], Integer.parseInt(args[3]), Integer.parseInt(args[4]), Boolean.parseBoolean(args[5]));
                return;
            }
            input.position(start + size + (size & 1));
        }
        throw new IOException("Expected a 48 kHz float32 stereo capture.");
    }

    private static void trace(ByteBuffer input, byte[] wire, String path, int peak, int strength, boolean jitter)
            throws IOException {
        Metric original = new Metric("wasapi"), sent = new Metric("wire_sent"), received = new Metric("wire_received");
        Metric resampled = new Metric("resampled"), dc = new Metric("dc_filtered");
        Metric scaled = new Metric("strength"), peakLimited = new Metric("peak_limited"), limited = new Metric("limited");
        Metric usb = new Metric("usb_pcm");
        int frameCount = wire.length / WIRE_PACKET_BYTES;
        int trailingPairs = input.remaining() % FLOAT_PACKET_BYTES / 8;
        if (frameCount < 3) throw new IOException("Use at least 15 ms of capture.");
        PcmPlayback.Stop stop = new PcmPlayback.Stop();

        try (PrintWriter csv = new PrintWriter(Files.newBufferedWriter(Paths.get(path)));
             OutputStream packets = Files.newOutputStream(Paths.get(path + ".usb.bin"))) {
            csv.println("stage,pair,time_ns,left,right");
            ReplayClock clock = new ReplayClock(input, wire, frameCount, jitter, csv, original, sent, received);
            LivePcmBuffer buffer = new LivePcmBuffer(new LivePcmBuffer.Observer() {
                public void resampled(double l, double r) { resampled.addCodes(csv, clock.now(), l, r); }
                public void dcFiltered(int l, int r) { dc.addCodes(csv, clock.now(), l, r); }
                public void limited(double sl, double sr, double pl, double pr, short l, short r) {
                    scaled.addCodes(csv, clock.now(), sl, sr);
                    peakLimited.addCodes(csv, clock.now(), pl, pr);
                    limited.addCodes(csv, clock.now(), l, r);
                }
            }, clock::now, peak);
            clock.buffer = buffer;
            buffer.setStrength(strength);
            clock.advance(2 * NETWORK_NS);
            final int[] writes = {0};
            final long[] schedule = {-1, Long.MAX_VALUE, 0}; // previous packet, shortest gap, longest gap
            PcmPlayback.Result result = PcmPlayback.playLive(buffer, clock, frame -> {
                packets.write(frame);
                csv.println("usb_packet," + writes[0] + "," + clock.now() + ",,");
                if (writes[0]++ > 0 && stop.requestedAt() < 0) {
                    if (schedule[0] >= 0) {
                        long gap = clock.now() - schedule[0];
                        schedule[1] = Math.min(schedule[1], gap);
                        schedule[2] = Math.max(schedule[2], gap);
                    }
                    schedule[0] = clock.now();
                    ByteBuffer words = ByteBuffer.wrap(frame).order(ByteOrder.LITTLE_ENDIAN);
                    for (int j = 0; j < PcmPlayback.PAIRS_PER_PACKET; j++)
                        usb.addCodes(csv, clock.now(), words.getShort(10 + 4 * j), words.getShort(12 + 4 * j));
                }
                return frame.length;
            }, stop, (completed, first, last) -> { });
            if (result.error != null || result.stopWrites != 3) throw new IOException("USB replay failed: " + result.error);
            for (Metric metric : new Metric[]{original, sent, received, resampled, dc, scaled, peakLimited, limited, usb})
                metric.report();
            if (sent.hash != received.hash || sent.pairs != received.pairs)
                throw new IOException("PCM received by Mobile differed from the Windows payload.");
            if (limited.pairs != 0 && (limited.hash != usb.hash || limited.pairs != usb.pairs))
                throw new IOException("USB packet words differed from the limiter output.");
            System.out.printf("Live-loop simulation: %d USB waveform packets, %.1f ms scheduled span, %d underrun pairs, %d discarded pairs, %d late wakes, %d trailing source pairs%n",
                    result.completed, (result.lastFrameNs - result.firstFrameNs) / 1e6,
                    buffer.underrunPairs(), buffer.droppedPairs(), buffer.timingRecoveries(), trailingPairs);
            System.out.printf(Locale.ROOT, "Waveform packet intervals: %.3f to %.3f ms%n", schedule[1] / 1e6, schedule[2] / 1e6);
            if (!jitter && (buffer.underrunPairs() != 0 || buffer.droppedPairs() != 0 || result.completed != frameCount * 5))
                throw new IOException("The ideal network replay lost PCM or changed duration.");
            if (csv.checkError()) throw new IOException("Could not write the stage trace.");
        }
    }

    private static final class ReplayClock implements PcmPlayback.Clock {
        final ByteBuffer source;
        final byte[] wire, payload = new byte[WIRE_PACKET_BYTES];
        final short[] decoded = new short[480];
        final int frames;
        final boolean jitter;
        final PrintWriter csv;
        final Metric original, sent, received;
        long now;
        final long finish;
        boolean delayedWake;
        int nextFrame;
        LivePcmBuffer buffer;

        ReplayClock(ByteBuffer source, byte[] wire, int frames, boolean jitter, PrintWriter csv,
                Metric original, Metric sent, Metric received) {
            this.source = source;
            this.wire = wire;
            this.frames = frames;
            this.jitter = jitter;
            this.csv = csv;
            this.original = original;
            this.sent = sent;
            this.received = received;
            finish = (frames + 2L) * NETWORK_NS + (jitter ? SCHEDULER_STALL_NS : 0);
        }

        @Override public long now() { return now; }

        @Override public void waitUntil(long deadline, PcmPlayback.Stop stop) {
            if (jitter && !delayedWake && deadline >= 100_000_000) {
                deadline += SCHEDULER_STALL_NS;
                delayedWake = true;
            }
            advance(Math.max(deadline, now));
            if (now >= finish) stop.request(now);
        }

        private long arrival() {
            long nominal = nextFrame * NETWORK_NS;
            // Coalesce three records periodically as happens with paced TCP bursts.
            return jitter && nextFrame > 2 && nextFrame % 20 >= 10 && nextFrame % 20 <= 12
                    ? nominal + (12 - nextFrame % 20) * NETWORK_NS : nominal;
        }

        void advance(long deadline) {
            while (nextFrame < frames && arrival() <= deadline) {
                now = arrival();
                System.arraycopy(wire, nextFrame * WIRE_PACKET_BYTES, payload, 0, WIRE_PACKET_BYTES);
                ByteBuffer bytes = ByteBuffer.wrap(payload).order(ByteOrder.LITTLE_ENDIAN);
                while (bytes.hasRemaining()) {
                    original.add(csv, now, source.getFloat(), source.getFloat());
                    sent.addCodes(csv, now, bytes.getShort(), bytes.getShort());
                }
                WirelessReceiver.decodePayload(payload, decoded);
                for (int i = 0; i < decoded.length; i += 2)
                    received.addCodes(csv, now, decoded[i], decoded[i + 1]);
                buffer.submit(decoded);
                nextFrame++;
            }
            now = deadline;
        }
    }

    private static final class Metric {
        final String name;
        long pairs;
        long hash = 1;
        double peak, power;
        Metric(String name) { this.name = name; }
        void addCodes(PrintWriter csv, long now, double left, double right) { add(csv, now, left / 32768, right / 32768); }
        void add(PrintWriter csv, long now, double left, double right) {
            csv.println(name + "," + pairs++ + "," + now + "," + left + "," + right);
            hash = 31 * (31 * hash + Double.doubleToLongBits(left)) + Double.doubleToLongBits(right);
            peak = Math.max(peak, Math.max(Math.abs(left), Math.abs(right)));
            power += left * left + right * right;
        }
        void report() {
            System.out.printf(Locale.ROOT, "%-14s pairs=%d peak=%.6f rms=%.6f%n",
                    name, pairs, peak, pairs == 0 ? 0 : Math.sqrt(power / (2 * pairs)));
        }
    }
}
