package dev.kishilab.diagnostics;

import java.io.IOException;
import java.util.Arrays;

/** Finite and live playback share a synchronous frame clock and a bounded USB exchange. */
final class SensaHdPlayback {
    static final long PERIOD_NS = SensaHdRenderer.FRAME_MS * 1_000_000L;

    interface Source {
        void read(short[] stereo, int frame);
        default void recover() { }
    }

    private SensaHdPlayback() { }

    static PcmPlayback.Result play(Source source, int frames, PcmPlayback.Clock clock,
            PcmPlayback.Writer writer, PcmPlayback.Stop stop, PcmPlayback.Progress progress) {
        PcmPlayback.Result result = new PcmPlayback.Result();
        result.planned = Math.max(0, frames);
        byte[] report = new byte[SensaHdProtocol.REPORT_BYTES];
        byte[] silence = new byte[report.length];
        int[] amplitudes = new int[2 * SensaHdProtocol.POINTS], frequencies = new int[2];
        SensaHdProtocol.encode(silence, amplitudes, frequencies);
        if (stop.requestedAt() >= 0) return result;
        boolean effectOutstanding = false;
        try {
            result.startBytes = writer.write(silence);
            requireComplete(result.startBytes);
            if (source == null) return result;

            boolean live = frames < 0;
            SensaHdRenderer renderer = new SensaHdRenderer();
            short[] stereo = new short[2 * SensaHdRenderer.PAIRS];
            long deadline = clock.now() + (live ? PERIOD_NS : 0);
            for (int frame = 0; live || frame < frames; frame++) {
                clock.waitUntil(deadline, stop);
                if (stop.requestedAt() >= 0) break;
                long start = clock.now();
                if (start - deadline >= PERIOD_NS) {
                    if (!live) throw new IOException("Profile F missed a playback deadline.");
                    source.recover();
                    Arrays.fill(stereo, (short)0);
                } else {
                    source.read(stereo, frame);
                }
                if (stop.requestedAt() >= 0) break;
                renderer.render(stereo, amplitudes, frequencies);
                if (stop.requestedAt() >= 0) break;
                boolean audible = false;
                for (int amplitude : amplitudes) audible |= amplitude != 0;
                // One silence frame ends a prior effect. No repeated idle traffic keeps the Kishi awake.
                if (!live || audible || effectOutstanding) {
                    SensaHdProtocol.encode(report, amplitudes, frequencies);
                    effectOutstanding = true;
                    requireComplete(writer.write(report));
                    effectOutstanding = audible;
                    long done = clock.now();
                    if (result.completed == 0) result.firstFrameNs = done;
                    result.lastFrameNs = done;
                    if (audible) result.lastNonzeroNs = done;
                    result.completed++;
                }
                // Use the actual slot start so an overrun never sends a catch-up burst.
                deadline = Math.max(deadline + PERIOD_NS, start + PERIOD_NS / 2);
                if (!live) progress.update(frame + 1, result.firstFrameNs, result.lastFrameNs);
                else if (frame % 32 == 31) progress.update(result.completed, result.firstFrameNs, result.lastFrameNs);
            }
            if (!live && effectOutstanding && stop.requestedAt() < 0) clock.waitUntil(deadline, stop);
        } catch (IOException | SecurityException error) {
            result.error = error.getMessage();
        } finally {
            result.stopRequestNs = stop.requestedAt();
            if (effectOutstanding) {
                try {
                    requireComplete(writer.write(silence));
                    result.stopWrites = 1;
                    result.firstSilenceNs = clock.now();
                } catch (IOException | SecurityException error) {
                    if (result.error == null) result.error = "Profile F stop was not acknowledged.";
                }
            }
        }
        return result;
    }

    private static void requireComplete(int count) throws IOException {
        if (count != SensaHdProtocol.REPORT_BYTES) throw new IOException("Profile F USB frame was not acknowledged. Reconnect the Kishi.");
    }
}
