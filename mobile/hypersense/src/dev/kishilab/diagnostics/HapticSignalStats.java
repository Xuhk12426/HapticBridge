package dev.kishilab.diagnostics;

import java.util.Locale;

/** Bounded summaries in PCM codes. Owned by one live buffer and accessed under its lock. */
public final class HapticSignalStats {
    private final Level received = new Level(), before = new Level(), peak = new Level(), prepared = new Level();
    private final long[] peakLimited = new long[2], sustainedLimited = new long[2];
    private final double[] removed = new double[2];

    void received(short[] samples) {
        for (int i = 0; i < samples.length; i += 2) received.add(samples[i], samples[i + 1]);
    }

    void processed(double beforeL, double beforeR, double peakL, double peakR, short outL, short outR) {
        before.add(beforeL, beforeR);
        peak.add(peakL, peakR);
        prepared.add(outL, outR);
        gain(0, beforeL, peakL, outL);
        gain(1, beforeR, peakR, outR);
    }

    private void gain(int grip, double input, double peak, short output) {
        double inMagnitude = Math.abs(input), peakMagnitude = Math.abs(peak), outMagnitude = Math.abs(output);
        if (inMagnitude - peakMagnitude > 1) peakLimited[grip]++;
        if (peakMagnitude - outMagnitude > 1) sustainedLimited[grip]++;
        if (inMagnitude > 1) removed[grip] = Math.max(removed[grip], 1 - outMagnitude / inMagnitude);
    }

    String take(int rate) {
        double samplesPerMillisecond = rate / 1000d;
        String suffix = (rate / 1000) + "k";
        String line = received.take("received48k") + before.take("preLimit" + suffix) +
                peak.take("postPeak" + suffix) + prepared.take("usbPrepared" + suffix) +
                String.format(Locale.ROOT, " peakReducedMs=%.1f/%.1f sustainedReducedMs=%.1f/%.1f maxReductionPct=%.1f/%.1f",
                        peakLimited[0] / samplesPerMillisecond, peakLimited[1] / samplesPerMillisecond, sustainedLimited[0] / samplesPerMillisecond, sustainedLimited[1] / samplesPerMillisecond,
                        removed[0] * 100, removed[1] * 100);
        java.util.Arrays.fill(peakLimited, 0);
        java.util.Arrays.fill(sustainedLimited, 0);
        java.util.Arrays.fill(removed, 0);
        return line;
    }

    private static final class Level {
        private long pairs;
        private double peakL, peakR, powerL, powerR;

        void add(double left, double right) {
            pairs++;
            peakL = Math.max(peakL, Math.abs(left));
            peakR = Math.max(peakR, Math.abs(right));
            powerL += left * left;
            powerR += right * right;
        }

        String take(String label) {
            String value = pairs == 0 ? " " + label + "=none" :
                    String.format(Locale.ROOT, " %s[n/peakL/peakR/rmsL/rmsR]=%d/%.0f/%.0f/%.1f/%.1f",
                            label, pairs, peakL, peakR, Math.sqrt(powerL / pairs), Math.sqrt(powerR / pairs));
            pairs = 0;
            peakL = peakR = powerL = powerR = 0;
            return value;
        }
    }
}
