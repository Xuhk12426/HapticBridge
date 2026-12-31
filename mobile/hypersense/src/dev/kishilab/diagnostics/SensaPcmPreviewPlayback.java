package dev.kishilab.diagnostics;

import java.io.IOException;
import java.util.Arrays;

/** Feeds reconstructed PCM through the existing V2 Pro packet format and cadence. */
final class SensaPcmPreviewPlayback {
    private SensaPcmPreviewPlayback() { }

    static PcmPlayback.Result play(SensaPreviewTarget target, PcmClip clip, LivePcmBuffer live,
            PcmPlayback.Clock clock, PcmPlayback.Writer writer, PcmPlayback.Stop stop,
            PcmPlayback.Progress progress) {
        if ((clip == null) == (live == null)) throw new IllegalArgumentException("Choose one PCM source.");
        SensaPcmPreview preview = new SensaPcmPreview(target);
        HapticResponseCurve.GainState curve = new HapticResponseCurve.GainState(
                HapticResponseCurve.current(true), preview.pairs());
        short[] input = new short[2 * preview.pairs()], output = new short[input.length];
        short[] packetPcm = new short[2 * PcmPlayback.PAIRS_PER_PACKET];
        short[] recovery = new short[packetPcm.length];
        byte[] packet = new byte[HyperSenseProtocol.FRAME_BYTES], silence = HyperSenseProtocol.silentFrame();
        PcmPlayback.Result result = new PcmPlayback.Result();
        result.planned = clip == null ? 0 : (clip.pairCount() + PcmPlayback.PAIRS_PER_PACKET - 1) / PcmPlayback.PAIRS_PER_PACKET;
        int at = preview.pairs(), sourceOffset = 0;
        boolean started = false;
        long period = 1_000_000_000L * PcmPlayback.PAIRS_PER_PACKET / SensaSpectralRenderer.RATE;
        long due = clock.now();
        try {
            if (stop.requestedAt() >= 0) return result;
            result.startBytes = writer.write(silence);
            if (result.startBytes != silence.length) throw new IOException("The initial silent packet was incomplete.");
            for (int frame = 0; live != null || frame < result.planned; frame++) {
                clock.waitUntil(due, stop);
                if (stop.requestedAt() >= 0) break;
                long start = clock.now();
                if (start - due > 30_000_000L) {
                    if (live == null) throw new IOException("Preview playback missed its timing deadline.");
                    live.recoverSensa(recovery);
                    preview.reset(); curve.reset();
                    at = preview.pairs();
                    Arrays.fill(packetPcm, (short)0);
                    started = true;
                    if (writer.write(silence) != silence.length) throw new IOException("Preview silence was incomplete.");
                    due = start + period;
                    continue;
                }
                for (int word = 0; word < packetPcm.length; word += 2) {
                    if (at == preview.pairs()) {
                        boolean continuous = true;
                        if (live != null) {
                            continuous = input.length == 2 * SensaHdRenderer.PAIRS ?
                                    live.readForSensa(input, recovery) : live.readExtendedSensa(input);
                        } else {
                            Arrays.fill(input, (short)0);
                            int count = Math.min(input.length, clip.samples.length - sourceOffset);
                            if (count > 0) System.arraycopy(clip.samples, sourceOffset, input, 0, count);
                            sourceOffset += count;
                        }
                        preview.render(input, output, continuous, curve.gain(input, continuous));
                        at = 0;
                    }
                    packetPcm[word] = output[2 * at];
                    packetPcm[word + 1] = output[2 * at + 1];
                    at++;
                }
                if (stop.requestedAt() >= 0) break;
                HyperSenseProtocol.encodeFirmwareNative(packet, packetPcm, 0);
                started = true; // A short write may still have delivered output.
                if (writer.write(packet) != packet.length) throw new IOException("USB returned an incomplete preview packet.");
                // Meter exactly the successfully delivered reconstructed PCM16, not raw game samples.
                PcmPlayback.recordSignal(packetPcm, 0, packetPcm.length);
                long done = clock.now();
                if (result.completed == 0) result.firstFrameNs = done;
                result.lastFrameNs = done;
                for (int i = 0; i < packetPcm.length; i += 2) {
                    result.encodedPeakLeft = Math.max(result.encodedPeakLeft, Math.abs((int)packetPcm[i]));
                    result.encodedPeakRight = Math.max(result.encodedPeakRight, Math.abs((int)packetPcm[i + 1]));
                }
                result.completed++;
                due = Math.max(due + period, start);
                if (result.completed % 48 == 0) progress.update(result.completed, result.firstFrameNs, done);
            }
        } catch (IOException | SecurityException error) {
            result.error = error.getMessage();
        } finally {
            result.previewClippedSamples = preview.clippedSamples();
            result.stopRequestNs = stop.requestedAt();
            if (started) {
                for (int attempt = 0; attempt < 3; attempt++) {
                    try {
                        if (writer.write(silence) == silence.length) {
                            if (result.stopWrites == 0) result.firstSilenceNs = clock.now();
                            result.stopWrites++;
                        }
                    } catch (IOException | SecurityException ignored) { }
                }
                if (result.stopWrites == 0 && result.error == null) result.error = "Preview stop silence could not be delivered.";
            }
            progress.update(result.completed, result.firstFrameNs, result.lastFrameNs);
        }
        return result;
    }
}
