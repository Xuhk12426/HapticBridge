package dev.kishilab.diagnostics;

import java.util.Arrays;

/** Host-only cost of a 10 ms 48 kHz input and one 12-pair read. No I/O or wall-clock pacing. */
public final class PcmFrontendProbe {
    public static void main(String[] args) {
        LivePcmBuffer buffer = new LivePcmBuffer();
        short[] in = new short[960], out = new short[24];
        for (int i = 0; i < in.length; i++) in[i] = (short)(18000 * Math.sin(i * .06));
        long[] ns = new long[20000];
        long sum = 0;
        for (int i = -5000; i < ns.length; ++i) {
            long start = System.nanoTime();
            buffer.submit(in);
            buffer.read(out);
            long elapsed = System.nanoTime() - start;
            if (i >= 0) ns[i] = elapsed;
            sum += out[0];
            while (buffer.bufferedPairs() > 0) buffer.read(out);
        }
        Arrays.sort(ns);
        System.out.printf("p50 %d ns, p95 %d ns, sum %d%n", ns[10000], ns[19000], sum);
    }
}
