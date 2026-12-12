package dev.kishilab.diagnostics;

/** Streaming 3:4 polyphase interpolation of stereo PCM pairs, with a 4 kHz identity route. */
final class SensaPcmResampler {
    private static final int RADIUS = 16, HISTORY = 2 * RADIUS + 1;
    private static final double[][] PHASES = createPhases();

    private final int rate;
    private final SensaLegacyPcm.PairSink output;
    private final short[] history = new short[HISTORY * 2];
    private long inputPairs, outputPairs;
    private boolean finished;
    private short firstLeft, firstRight, lastLeft, lastRight;

    SensaPcmResampler(int rate, SensaLegacyPcm.PairSink output) {
        if (rate != 3000 && rate != SensaLegacyPcm.RATE)
            throw new IllegalArgumentException("Expected 3 kHz or 4 kHz stereo PCM.");
        this.rate = rate;
        this.output = output;
    }

    void push(short left, short right) {
        if (finished) throw new IllegalStateException("PCM stream has ended.");
        if (rate == SensaLegacyPcm.RATE) {
            output.put(left, right);
            return;
        }
        if (inputPairs == 0) {
            firstLeft = left;
            firstRight = right;
        }
        lastLeft = left;
        lastRight = right;
        int at = 2 * (int)(inputPairs % HISTORY);
        history[at] = left;
        history[at + 1] = right;
        inputPairs++;
        while (outputPairs * 3 / 4 + RADIUS < inputPairs) emit();
    }

    void finish() {
        if (finished) return;
        finished = true;
        while (outputPairs * 3 < inputPairs * 4) emit();
    }

    private void emit() {
        long position = outputPairs * 3;
        long center = position / 4;
        int phase = (int)(position % 4);
        if (phase == 0) {
            output.put(sample(center, 0), sample(center, 1));
        } else {
            double left = 0, right = 0;
            double[] weights = PHASES[phase];
            for (int i = 0; i < weights.length; i++) {
                long pair = center + i - RADIUS;
                left += weights[i] * sample(pair, 0);
                right += weights[i] * sample(pair, 1);
            }
            output.put(pcm16(left), pcm16(right));
        }
        outputPairs++;
    }

    private short sample(long pair, int grip) {
        if (pair < 0) return grip == 0 ? firstLeft : firstRight;
        if (pair >= inputPairs) return grip == 0 ? lastLeft : lastRight;
        return history[2 * (int)(pair % HISTORY) + grip];
    }

    private static short pcm16(double value) {
        return (short)Math.max(Short.MIN_VALUE, Math.min(Short.MAX_VALUE, Math.round(value)));
    }

    private static double[][] createPhases() {
        double[][] phases = new double[4][HISTORY];
        for (int phase = 1; phase < phases.length; phase++) {
            double sum = 0;
            for (int i = 0; i < HISTORY; i++) {
                double distance = i - RADIUS - phase / 4.0;
                if (Math.abs(distance) >= RADIUS) continue;
                double angle = Math.PI * distance;
                double taper = 0.42 + 0.5 * Math.cos(angle / RADIUS) + 0.08 * Math.cos(2 * angle / RADIUS);
                phases[phase][i] = Math.sin(angle) / angle * taper;
                sum += phases[phase][i];
            }
            // Each interpolation kernel preserves a constant input exactly.
            for (int i = 0; i < HISTORY; i++) phases[phase][i] /= sum;
        }
        return phases;
    }
}
