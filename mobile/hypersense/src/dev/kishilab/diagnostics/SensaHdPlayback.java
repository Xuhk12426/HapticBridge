package dev.kishilab.diagnostics;

import java.io.IOException;
import java.util.Arrays;

/** Finite and live playback share a synchronous frame clock and a bounded USB exchange. */
final class SensaHdPlayback {
    static final long PERIOD_NS = SensaHdRenderer.FRAME_MS * 1_000_000L;

    interface Source {
        void read(short[] stereo, int frame);
        default void recover() { }
        default boolean continuous() { return true; }
    }

    private SensaHdPlayback() { }

    static PcmPlayback.Result play(Source source, int frames, PcmPlayback.Clock clock,
            PcmPlayback.Writer writer, PcmPlayback.Stop stop, PcmPlayback.Progress progress) {
        return play(SensaHdProtocol.Mode.BASELINE, source, frames, clock, writer, stop, progress);
    }

    static PcmPlayback.Result play(SensaHdProtocol.Mode mode, Source source, int frames, PcmPlayback.Clock clock,
            PcmPlayback.Writer writer, PcmPlayback.Stop stop, PcmPlayback.Progress progress) {
        boolean ultra = mode == SensaHdProtocol.Mode.ULTRA;
        boolean design = mode == SensaHdProtocol.Mode.XL_DESIGN;
        boolean dual = mode == SensaHdProtocol.Mode.XL_DUAL;
        boolean spectralMode = dual || (mode.periodMs == 10 && !ultra);
        boolean streamOnlyXl = dual || mode == SensaHdProtocol.Mode.XL_STREAM;
        boolean padded = spectralMode || streamOnlyXl;
        long period = mode.periodMs * 1_000_000L;
        PcmPlayback.Result result = new PcmPlayback.Result();
        result.planned = Math.max(0, frames);
        byte[] report = new byte[padded ? SensaExtendedReport.USB_REPORT_BYTES : SensaHdProtocol.REPORT_BYTES];
        byte[] silence = new byte[report.length];
        int[] amplitudes = new int[2 * SensaHdProtocol.POINTS], frequencies = new int[2];
        SensaExtendedReport.Frame frameData = spectralMode ? new SensaExtendedReport.Frame(mode.duration) : null;
        if (design || dual) frameData.grips[0].bandCount = frameData.grips[1].bandCount = 1;
        if (spectralMode) SensaExtendedReport.encode(frameData, silence);
        else SensaHdProtocol.encode(silence, amplitudes, frequencies, mode.duration);
        if (stop.requestedAt() >= 0) return result;
        boolean effectOutstanding = false;
        try {
            result.startBytes = writer.write(silence);
            requireComplete(result.startBytes, silence.length);
            if (source == null) return result;

            boolean live = frames < 0;
            SensaHdRenderer renderer = spectralMode ? null : new SensaHdRenderer();
            SensaSpectralRenderer spectral = spectralMode ? new SensaSpectralRenderer() : null;
            short[] stereo = new short[2 * mode.pairs()];
            long deadline = clock.now() + ((live || mode != SensaHdProtocol.Mode.BASELINE) ? period : 0);
            for (int frame = 0; live || frame < frames; frame++) {
                clock.waitUntil(deadline, stop);
                if (stop.requestedAt() >= 0) break;
                long start = clock.now();
                if (start - deadline >= period) {
                    if (!live) throw new IOException("Profile F missed a playback deadline.");
                    source.recover();
                    if (spectralMode) spectral.reset();
                    if (ultra) renderer.resetUltra();
                    Arrays.fill(stereo, (short)0);
                } else {
                    source.read(stereo, frame);
                }
                if (stop.requestedAt() >= 0) break;
                boolean audible = false;
                if (spectralMode) {
                    if (!source.continuous()) spectral.reset();
                    if (dual) spectral.renderXlStream(stereo, frameData);
                    else spectral.render(stereo, frameData, !design);
                    if (!source.continuous()) spectral.reset();
                    for (SensaExtendedReport.Grip grip : frameData.grips) {
                        audible |= grip.bandCount != 0 || grip.transientCount != 0;
                        // Stream-only XL always carries at least one band per side.
                        if (dual && grip.bandCount == 0) {
                            grip.bandCount = 1;
                            Arrays.fill(grip.bands[0].amplitudes, 0);
                            Arrays.fill(grip.bands[0].frequencies, 0);
                        }
                    }
                } else {
                    if (ultra) renderer.renderUltra(stereo, amplitudes, frequencies, source.continuous());
                    else renderer.render(stereo, amplitudes, frequencies);
                    for (int amplitude : amplitudes) audible |= amplitude != 0;
                }
                if (stop.requestedAt() >= 0) break;
                // A blocked source or a scheduler pause can expire a slot after the wake-up check.
                long prepared = clock.now();
                if (prepared - start >= period) {
                    if (!live) throw new IOException("Profile F missed a render deadline.");
                    source.recover();
                    if (spectralMode) spectral.reset();
                    if (ultra) renderer.resetUltra();
                    if (effectOutstanding) {
                        requireComplete(writer.write(silence), silence.length);
                        effectOutstanding = false;
                    }
                    deadline = prepared + period;
                    continue;
                }
                // One silence frame ends a prior effect. No repeated idle traffic keeps the Kishi awake.
                if ((!live && !streamOnlyXl) || audible || effectOutstanding) {
                    if (!audible) System.arraycopy(silence, 0, report, 0, report.length);
                    else if (spectralMode) SensaExtendedReport.encode(frameData, report);
                    else SensaHdProtocol.encode(report, amplitudes, frequencies, mode.duration);
                    effectOutstanding = true;
                    requireComplete(writer.write(report), report.length);
                    effectOutstanding = audible;
                    long done = clock.now();
                    if (result.completed == 0) result.firstFrameNs = done;
                    result.lastFrameNs = done;
                    if (audible) result.lastNonzeroNs = done;
                    result.completed++;
                }
                // Use the actual slot start so an overrun never sends a catch-up burst.
                deadline = Math.max(deadline + period, start + (mode == SensaHdProtocol.Mode.BASELINE ? period / 2 : period));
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
                    requireComplete(writer.write(silence), silence.length);
                    result.stopWrites = 1;
                    result.firstSilenceNs = clock.now();
                } catch (IOException | SecurityException error) {
                    if (result.error == null) result.error = "Profile F stop was not acknowledged.";
                }
            }
        }
        return result;
    }

    private static void requireComplete(int count, int expected) throws IOException {
        if (count != expected) throw new IOException("Profile F USB frame was not acknowledged. Reconnect the Kishi.");
    }
}
