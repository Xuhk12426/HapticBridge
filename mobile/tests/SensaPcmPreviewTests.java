package dev.kishilab.diagnostics;

import java.io.IOException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** Exercises production Profile G analysis, quantization and the V2 PCM adapter. */
public final class SensaPcmPreviewTests {
    private static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }

    public static void main(String[] args) {
        for (SensaPreviewTarget target : SensaPreviewTarget.values()) {
            SensaPcmPreview preview = new SensaPcmPreview(target);
            int pairs = preview.pairs();
            short[] input = new short[2 * pairs], output = new short[input.length];
            double left = 0, right = 0, cross = 0;
            for (int slot = 0; slot < 20; slot++) {
                for (int i = 0; i < pairs; i++) {
                    int t = slot * pairs + i;
                    input[2 * i] = (short)Math.round(16000 * Math.sin(2 * Math.PI * 110 * t / 4000));
                    input[2 * i + 1] = (short)Math.round(9000 * Math.sin(2 * Math.PI * 295 * t / 4000));
                }
                preview.render(input, output, true);
                if (slot >= 5) for (int i = 0; i < pairs; i++) {
                    left += output[2 * i] * (double)output[2 * i];
                    right += output[2 * i + 1] * (double)output[2 * i + 1];
                    cross += output[2 * i] * (double)output[2 * i + 1];
                }
            }
            check(left > right && right > 0, target + " lost independent grip levels: " + left + ", " + right);
            check(Math.abs(cross) < .15 * Math.sqrt(left * right), target + " mixed the grips");
            Arrays.fill(input, (short)0);
            preview.render(input, output, false);
            for (short sample : output) check(sample == 0, target + " emitted stale PCM");
            for (int i = 0; i < pairs; i++) input[2 * i] = (short)(20000 * Math.sin(2 * Math.PI * 170 * i / 4000));
            preview.render(input, output, false);
            for (int i = 0; i < pairs; i++) check(output[2 * i + 1] == 0, target + " leaked into right grip");
        }
        playback(false);
        playback(true);
        System.out.println("Profile G V2 PCM preview tests passed.");
    }

    private static void playback(boolean fail) {
        short[] samples = new short[400];
        for (int i = 0; i < samples.length / 2; i++)
            samples[2 * i] = (short)(15000 * Math.sin(2 * Math.PI * 120 * i / 4000));
        PcmClip clip = new PcmClip(samples, 15000, 15000, 1, 4000, null);
        final long[] now = {0};
        PcmPlayback.Clock clock = new PcmPlayback.Clock() {
            public long now() { return now[0]; }
            public void waitUntil(long deadline, PcmPlayback.Stop stop) { now[0] = Math.max(now[0], deadline); }
        };
        List<byte[]> writes = new ArrayList<byte[]>();
        PcmPlayback.Result result = SensaPcmPreviewPlayback.play(SensaPreviewTarget.PRO, clip, null, clock, bytes -> {
            writes.add(bytes.clone());
            if (fail && writes.size() == 3) throw new IOException("short transfer");
            return bytes.length;
        }, new PcmPlayback.Stop(), (count, first, last) -> { });
        check(result.planned == 17, "Native packet count changed.");
        check(fail ? result.error != null : result.error == null, "Unexpected playback outcome.");
        check(result.stopWrites == 3, "Stop silence was not attempted.");
        byte[] silence = HyperSenseProtocol.silentFrame();
        check(Arrays.equals(writes.get(0), silence), "Missing startup silence.");
        check(Arrays.equals(writes.get(writes.size() - 1), silence), "Missing stop silence.");
        for (byte[] packet : writes) check(packet.length == 64 && packet[0] == 0x55 && packet[9] == 0x79,
                "Preview sent a non-V2 report.");
    }
}
