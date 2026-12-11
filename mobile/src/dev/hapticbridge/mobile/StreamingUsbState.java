package dev.hapticbridge.mobile;

import dev.kishilab.diagnostics.PcmPlayback;

/** Tracks the USB attachment verified by the live playback worker. */
final class StreamingUsbState<D> {
    private D device;
    private PcmPlayback.Stop attempt;
    private boolean initialized;

    synchronized void begin(D attached, PcmPlayback.Stop next) {
        device = attached;
        attempt = next;
        initialized = false;
    }

    synchronized boolean initialized(PcmPlayback.Stop source) {
        if (attempt != source || source.requestedAt() >= 0) return false;
        initialized = true;
        return true;
    }

    synchronized boolean ready(D attached) {
        return attached != null && attached.equals(device) && initialized;
    }

    synchronized void detach(D removed, long now) {
        if (removed != null && removed.equals(device)) stop(now);
    }

    synchronized void stop(long now) {
        if (attempt != null) attempt.request(now);
        initialized = false;
    }

    synchronized void finish(PcmPlayback.Stop source) {
        if (attempt != source) return;
        device = null;
        attempt = null;
        initialized = false;
    }
}
