package dev.kishilab.diagnostics;

import java.util.Arrays;

/** Feed decoded 48 kHz stereo records in order on a single caller-owned thread. */
final class GamePcm implements AutoCloseable {
    private final NativeStereoStream fir = new NativeStereoStream();
    private final UniversalEffects author;
    private final short[] window = new short[80];
    private int at;
    private long slot;
    private boolean closed;

    GamePcm(UniversalEffects.Sink engine) { author = new UniversalEffects(engine); }

    void submit(short[] words) {
        if (closed) throw new IllegalStateException("Closed");
        if (words == null || (words.length & 1) != 0) {
            cancel();
            throw new IllegalArgumentException("Incomplete stereo pair");
        }
        for (int i=0; i<words.length; i+=2)
            if (fir.push(words[i],words[i+1])) append();
    }

    private void append() {
        window[at++] = FirmwareNativePreview.encodeSample(fir.left,100,100);
        window[at++] = FirmwareNativePreview.encodeSample(fir.right,100,100);
        if (at == window.length) emit();
    }

    private void emit() {
        Arrays.fill(window,at,window.length,(short)0);
        at = 0;
        try { author.accept(window,slot++); }
        catch (RuntimeException e) { fir.reset(); throw e; }
    }

    // Normal end of finite input. On transport loss or cancellation discard the tail instead.
    void finish() {
        while (fir.finish()) append();
        if (at > 0) emit();
        fir.reset();
    }

    void cancel() {
        at = 0;
        fir.reset();
        author.interrupt();
    }

    public void close() {
        closed = true;
        at = 0;
        fir.reset();
        author.close();
    }
}
