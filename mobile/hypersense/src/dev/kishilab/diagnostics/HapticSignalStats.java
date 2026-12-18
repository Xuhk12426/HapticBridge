package dev.kishilab.diagnostics;

import java.util.Locale;

/** Bounded summaries in PCM codes. Owned by one live buffer and accessed under its lock. */
public final class HapticSignalStats {
    private final Level received = new Level(), before = new Level(), prepared = new Level();

    void received(short[] samples) {
        for (int i = 0; i < samples.length; i += 2) received.add(samples[i], samples[i + 1]);
    }

    void processed(double left, double right, short outL, short outR) {
        before.add(left, right);
        prepared.add(outL, outR);
    }

    String take(int rate) {
        String suffix = (rate / 1000) + "k";
        return received.take("received48k") + before.take("afterGain" + suffix)
                + prepared.take("pcm16" + suffix);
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
