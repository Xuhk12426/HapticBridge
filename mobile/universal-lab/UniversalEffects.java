package dev.kishilab.diagnostics;

import java.util.Arrays;

/**
 * Game-side effect authoring prototype. Serialized 10 ms calls, no lookahead or USB access.
 * The sink must consume arrays synchronously. The caller supplies a monotonic PCM slot index.
 */
final class UniversalEffects implements SensaSpectralRenderer.Analysis, AutoCloseable {
    static final int VOICES = 6;
    static final int VALUES = 10; // Five time/value pairs, including the end of the last segment.
    static final int STRIDE = 2 * VALUES + 6 + 1;
    interface Sink {
        void submit(double[] effects, long slot);
        void stop();
    }

    private final SensaSpectralRenderer spectrum = new SensaSpectralRenderer();
    private final double[] effects = new double[VOICES * STRIDE];
    private final Sink sink;
    private long last = -1;
    private boolean active, closed;

    UniversalEffects(Sink sink) { this.sink = java.util.Objects.requireNonNull(sink); }

    void accept(short[] stereo, long slot) {
        if (closed || slot < 0 || slot <= last || slot > Integer.MAX_VALUE) {
            interrupt();
            throw new IllegalStateException("Invalid effect timeline");
        }
        if (slot != last + 1) interrupt();
        last = slot;
        Arrays.fill(effects, 0);
        for (int base = 0; base < effects.length; base += STRIDE)
            for (int p = 0; p < VALUES; p += 2)
                effects[base+p] = effects[base+VALUES+p] = p * .00125;
        try {
            spectrum.analyze(stereo, this);
            for (int base = 0; base < effects.length; base += STRIDE) {
                boolean playing = effects[base+STRIDE-1] != 0;
                for (int p = 1; p < VALUES; p += 2) playing |= effects[base+p] > 0;
                if (playing) {
                    active = true;
                    sink.submit(effects, slot);
                    return;
                }
            }
        } catch (RuntimeException failure) {
            try { interrupt(); } catch (RuntimeException cleanup) { failure.addSuppressed(cleanup); }
            throw failure;
        }
        interrupt();
    }

    void interrupt() {
        spectrum.reset();
        if (active) {
            active = false;
            sink.stop();
        }
    }

    @Override public void close() { closed = true; interrupt(); }

    private static double unit(double value) { return Math.max(0, Math.min(1, value)); }

    @Override public void carrier(int side, int band, int point, double amplitude, double hz) {
        int i = (3 * side + band) * STRIDE + point * 2 + 1;
        effects[i] = unit(amplitude);
        effects[i+VALUES] = unit((hz - 30) / 370);
        if (point == 3) {
            effects[i+2] = effects[i];
            effects[i+VALUES+2] = effects[i+VALUES];
        }
    }

    @Override public void impulse(int side, double seconds, double amplitude) {
        int base = side * 3 * STRIDE;
        int index = base + 2 * VALUES + (int)effects[base+STRIDE-1];
        effects[index] = seconds;
        effects[index+1] = unit(amplitude);
        effects[index+2] = (100.0 - 30) / 370;
        effects[base+STRIDE-1] += 3;
    }
}
