package dev.kishilab.diagnostics;

/** Centered Profile E FIR for continuous 48 kHz input. */
final class NativeStereoStream {
    private static final int FACTOR = 12;
    private final double[] taps = StereoDecimator.cortexPreviewCoefficients(48000);
    private final int half = taps.length / 2;
    private final short[] history = new short[taps.length * 2];
    private int write;
    private long frames, appended, emitted;
    private short lastLeft, lastRight;
    double left, right;

    boolean push(short inputLeft, short inputRight) {
        if (frames == 0) {
            for (int word = 0; word < history.length; word += 2) {
                history[word] = inputLeft;
                history[word + 1] = inputRight;
            }
        }
        lastLeft = inputLeft;
        lastRight = inputRight;
        append(inputLeft, inputRight);
        frames++;
        if (appended <= emitted * FACTOR + half) return false;
        render();
        return true;
    }

    private void append(short inputLeft, short inputRight) {
        history[write] = inputLeft;
        history[write + 1] = inputRight;
        write += 2;
        if (write == history.length) write = 0;
        appended++;
    }

    private void render() {
        left = right = 0;
        int at = write;
        for (double tap : taps) {
            left += history[at] * tap;
            right += history[at + 1] * tap;
            at += 2;
            if (at == history.length) at = 0;
        }
        emitted++;
    }

    /** Explicit end of an active segment uses the same endpoint extension as a finite clip. */
    boolean finish() {
        if (frames == 0 || emitted >= Math.max(1, (frames + FACTOR / 2) / FACTOR)) return false;
        long center = emitted * FACTOR + half;
        while (appended <= center) append(lastLeft, lastRight);
        render();
        return true;
    }

    void reset() {
        frames = appended = emitted = 0;
        write = 0;
    }
}
