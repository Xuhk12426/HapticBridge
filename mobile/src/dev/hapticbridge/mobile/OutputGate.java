package dev.hapticbridge.mobile;

import dev.kishilab.diagnostics.PcmPlayback;
import java.io.IOException;

/** One process-wide writer. Grant a takeover only after live cleanup has returned. */
final class OutputGate {
    static final OutputGate INSTANCE = new OutputGate();
    private PcmPlayback.Stop live;
    private int waiting;
    private boolean exclusive;

    synchronized boolean beginLive(PcmPlayback.Stop stop) {
        if (live != null || exclusive || waiting != 0) return false;
        live = stop;
        return true;
    }

    synchronized void endLive(PcmPlayback.Stop stop) {
        if (live == stop) {
            live = null;
            notifyAll();
        }
    }

    synchronized void acquire(long now) throws IOException {
        waiting++;
        try {
            if (live != null) live.request(now);
            long end = System.nanoTime() + 3000000000L;
            while (live != null || exclusive) {
                if (System.nanoTime() >= end) throw new IOException("USB is still stopping. Retry playback.");
                wait(50);
            }
            exclusive = true;
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IOException("USB handoff interrupted", e);
        } finally { waiting--; }
    }

    synchronized void release() {
        exclusive = false;
        notifyAll();
    }
}
