package dev.kishilab.diagnostics;

import java.util.Arrays;
import java.util.zip.CRC32;

/** Deterministic independent grip mix with sparse transients. Host timing only. */
public final class RenderBench {
    public static void main(String[] args) {
        SensaSpectralRenderer renderer = new SensaSpectralRenderer();
        SensaExtendedReport.Frame frame = new SensaExtendedReport.Frame(10);
        short[] pcm = new short[80];
        byte[] report = new byte[64];
        CRC32 digest = new CRC32();
        long[] times = new long[8000];
        for (int slot = -2000; slot < times.length; slot++) {
            for (int i = 0; i < 40; i++) {
                double t = (slot * 40 + i) * Math.PI / 2000;
                pcm[2*i] = (short)(14000*Math.sin(73*t) + 7500*Math.cos(217*t));
                pcm[2*i+1] = (short)(slot % 13 == 0 && i == 20 ? -32768 :
                        12000*Math.cos(131*t) + 8600*Math.sin(346*t));
            }
            long start = System.nanoTime();
            renderer.render(pcm, frame);
            int size = SensaExtendedReport.encode(frame, report);
            long elapsed = System.nanoTime() - start;
            if (slot >= 0) times[slot] = elapsed;
            digest.update(report, 0, size);
        }
        Arrays.sort(times);
        System.out.printf("median %.1f us, P95 %.1f us, CRC32 %08x%n",
                times[3999]/1000., times[7599]/1000., digest.getValue());
    }
}
