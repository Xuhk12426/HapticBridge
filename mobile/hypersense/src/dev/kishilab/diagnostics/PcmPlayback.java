package dev.kishilab.diagnostics;

import java.io.IOException;
import java.util.concurrent.atomic.AtomicLong;

/** Synchronous finite playback. The caller owns USB initialization and cleanup. */
public final class PcmPlayback {
    public static final int PAIRS_PER_PACKET = HyperSenseProtocol.PAIRS_PER_FRAME;
    public static final int PACKETS_PER_SECOND = PcmClip.RATE / PAIRS_PER_PACKET;
    private static final int SILENCE_ATTEMPTS = 3;
    private static final long MAX_LATE_NS = 30_000_000L;

    // One USB writer, one visible meter. Keep short transients between UI samples.
    private static final AtomicLong peaks = new AtomicLong();
    private static volatile long lastSignal;

    public static void recordSignal(short[] samples, int offset, int count) {
        int left = 0, right = 0;
        int end = Math.min(samples.length, offset + count);
        for (int i = offset; i + 1 < end; i += 2) {
            left = Math.max(left, Math.abs((int)samples[i]));
            right = Math.max(right, Math.abs((int)samples[i + 1]));
        }
        long now = System.nanoTime();
        long old = peaks.get();
        boolean expired = now - lastSignal > 120_000_000L;
        long current = ((long)left << 32) | right;
        long combined = expired ? current :
                ((long)Math.max(left, (int)(old >>> 32)) << 32) | Math.max(right, (int)old);
        lastSignal = now;
        // A concurrent UI drain consumed the previous peak. Never replay it.
        if (!peaks.compareAndSet(old, combined)) peaks.set(current);
    }

    public static long takePeaks() {
        long sample = peaks.getAndSet(0);
        return System.nanoTime() - lastSignal <= 120_000_000L ? sample : 0;
    }

    public interface Clock {
        long now();
        void waitUntil(long deadline, Stop stop);
    }

    public interface Writer {
        int write(byte[] packet) throws IOException;
    }

    public interface Progress {
        void update(int completed, long firstNs, long lastNs);
        default void intervals(int subHalf, int halfToOne, int oneToTwo, int twoPlus, long maxNs) { }
    }

    public static final class Stop {
        private final AtomicLong at = new AtomicLong(-1);

        public void request(long elapsedNanos) { at.compareAndSet(-1, elapsedNanos); }
        public long requestedAt() { return at.get(); }
    }

    public static final class Result {
        public int planned;
        public int completed;
        public int encodedPeakLeft;
        public int encodedPeakRight;
        public long previewClippedSamples;
        public int startBytes = -1;
        public int stopWrites;
        public long firstFrameNs = -1;
        public long lastFrameNs = -1;
        public long lastNonzeroNs = -1;
        public long firstSilenceNs = -1;
        public long stopRequestNs = -1;
        public String error;
    }

    private PcmPlayback() { }

    /** The caller owns the source lifetime and must request stop when it becomes invalid. */
    public static Result playLive(LivePcmBuffer source, Clock clock, Writer writer, Stop stop,
            Progress progress) {
        return playLive(source, clock, writer, stop, progress, true);
    }

    static Result playLive(LivePcmBuffer source, Clock clock, Writer writer, Stop stop,
            Progress progress, boolean closeSource) {
        Result result = new Result();
        byte[] silence = HyperSenseProtocol.silentFrame();
        byte[] packet = new byte[HyperSenseProtocol.FRAME_BYTES];
        short[] samples = new short[PAIRS_PER_PACKET * 2];
        int subHalf = 0, halfToOne = 0, oneToTwo = 0, twoPlus = 0;
        long maxGap = 0;
        boolean started = false;
        try {
            if (stop.requestedAt() >= 0) return result;
            result.startBytes = writer.write(silence);
            if (result.startBytes != silence.length) throw new IOException("The initial silent packet was incomplete.");
            long period = source.packetPeriodNs();
            long due = clock.now();
            while (stop.requestedAt() < 0) {
                clock.waitUntil(due, stop);
                if (stop.requestedAt() >= 0) break;
                long start = clock.now();
                LiveLatency timing = source.activeLatency();
                long dequeued = timing == null ? 0 : System.nanoTime();
                long schedulingLate = Math.max(0, start - due);
                if (start - due > MAX_LATE_NS) {
                    // The Android worker can resume after a scheduling pause. Drop the old
                    // queue, send silence and resume at the normal cadence.
                    source.recoverTiming(samples);
                    due = start;
                } else {
                    // Once a full slot has elapsed, re-anchor instead of immediately
                    // consuming a second packet to catch up to an obsolete deadline.
                    if (start - due >= period) due = start;
                    source.readForPlayback(samples);
                }
                if (stop.requestedAt() >= 0) break;
                boolean measured = timing != null && source.hasTimedPacket();
                long processed = measured ? System.nanoTime() : 0;
                HyperSenseProtocol.encodeFirmwareNative(packet, samples, 0);
                started = true;
                long submitted = measured ? System.nanoTime() : 0;
                if (writer.write(packet) != packet.length) throw new IOException("USB returned an incomplete waveform packet.");
                recordSignal(samples, 0, samples.length);
                if (measured) {
                    long completed = System.nanoTime();
                    timing.buffered = source.bufferedPairs();
                    timing.discarded = source.droppedPairs();
                    timing.underruns = source.underrunPairs();
                    timing.completed(source.receipt(dequeued, processed, submitted, completed, schedulingLate));
                }
                long done = clock.now();
                if (result.completed == 0) {
                    result.firstFrameNs = done;
                } else {
                    long gap = done - result.lastFrameNs;
                    maxGap = Math.max(maxGap, gap);
                    if (gap < period / 2) subHalf++;
                    else if (gap < period) halfToOne++;
                    else if (gap < period * 2) oneToTwo++;
                    else twoPlus++;
                }
                result.lastFrameNs = done;
                result.completed++;
                if (result.completed % 960 == 0) {
                    progress.intervals(subHalf, halfToOne, oneToTwo, twoPlus, maxGap);
                    subHalf = halfToOne = oneToTwo = twoPlus = 0;
                    maxGap = 0;
                }
                if (result.completed % 48 == 0) progress.update(result.completed, result.firstFrameNs, done);
                due = Math.max(due + period, start);
            }
        } catch (IOException | SecurityException exception) {
            result.error = exception.getMessage();
        } finally {
            if (closeSource) source.close();
            result.stopRequestNs = stop.requestedAt();
            if (started) {
                for (int attempt = 0; attempt < SILENCE_ATTEMPTS; attempt++) {
                    try {
                        if (writer.write(silence) == silence.length) {
                            if (result.stopWrites == 0) result.firstSilenceNs = clock.now();
                            result.stopWrites++;
                        }
                    } catch (IOException | SecurityException ignored) { }
                }
                if (result.stopWrites == 0 && result.error == null) result.error = "Stop silence could not be delivered.";
            }
            progress.update(result.completed, result.firstFrameNs, result.lastFrameNs);
        }
        return result;
    }

    public static Result play(PcmClip clip, int packetRate, Clock clock, Writer writer, Stop stop) {
        return play(clip, packetRate, clock, writer, stop, (completed, first, last) -> { });
    }

    public static Result play(PcmClip clip, int packetRate, Clock clock, Writer writer, Stop stop,
            Progress progress) {
        if (packetRate != PACKETS_PER_SECOND) throw new IllegalArgumentException("Unsupported packet cadence.");
        Result result = new Result();
        int words = HyperSenseProtocol.PAIRS_PER_FRAME * 2;
        result.planned = (clip.samples.length + words - 1) / words;
        byte[] silence = HyperSenseProtocol.silentFrame();
        byte[] packet = new byte[HyperSenseProtocol.FRAME_BYTES];
        boolean started = false;
        try {
            if (stop.requestedAt() >= 0) return result;
            result.startBytes = writer.write(silence);
            if (result.startBytes != silence.length) throw new IOException("The initial silent packet was incomplete.");
            long period = 1_000_000_000L * PAIRS_PER_PACKET / clip.sampleRate();
            long due = clock.now();
            long limit = due + result.planned * period + 1_000_000_000L;
            for (int frame = 0; frame < result.planned; frame++) {
                if (stop.requestedAt() >= 0) break;
                clock.waitUntil(due, stop);
                if (stop.requestedAt() >= 0) break;
                long start = clock.now();
                if (start > limit || start - due > MAX_LATE_NS) throw new IOException("Playback missed its timing deadline.");
                HyperSenseProtocol.encodeFirmwareNative(packet, clip.samples, frame * words);
                boolean nonzero = false;
                for (int i = 10; i < 58; i++) nonzero |= packet[i] != 0;
                started = true;
                if (writer.write(packet) != packet.length) throw new IOException("USB returned an incomplete waveform packet.");
                recordSignal(clip.samples, frame * words, words);
                long done = clock.now();
                for (int offset = 10; offset < 58; offset += 4) {
                    result.encodedPeakLeft = Math.max(result.encodedPeakLeft, magnitude(packet, offset));
                    result.encodedPeakRight = Math.max(result.encodedPeakRight, magnitude(packet, offset + 2));
                }
                if (result.completed == 0) result.firstFrameNs = done;
                result.lastFrameNs = done;
                if (nonzero) result.lastNonzeroNs = done;
                result.completed++;
                if (result.completed % 48 == 0) {
                    progress.update(result.completed, result.firstFrameNs, result.lastFrameNs);
                }
                // Skip missed pacing slots rather than send a burst of old samples.
                due = Math.max(due + period, start);
            }
        } catch (IOException | SecurityException exception) {
            result.error = exception.getMessage();
        } finally {
            result.stopRequestNs = stop.requestedAt();
            if (started) {
                for (int attempt = 0; attempt < SILENCE_ATTEMPTS; attempt++) {
                    try {
                        if (writer.write(silence) == silence.length) {
                            if (result.stopWrites == 0) result.firstSilenceNs = clock.now();
                            result.stopWrites++;
                        }
                    } catch (IOException | SecurityException ignored) { }
                }
                if (result.stopWrites == 0 && result.error == null) result.error = "Stop silence could not be delivered.";
            }
            progress.update(result.completed, result.firstFrameNs, result.lastFrameNs);
        }
        return result;
    }

    private static int magnitude(byte[] packet, int offset) {
        return Math.abs((short)((packet[offset] & 255) | packet[offset + 1] << 8));
    }
}
