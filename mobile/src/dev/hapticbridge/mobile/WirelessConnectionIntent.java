package dev.hapticbridge.mobile;

/** Main-thread connection intent gate. Explicit stop cancels old scan and queued reconnect. */
final class WirelessConnectionIntent {
    private long generation;
    private boolean scanning, manual;
    private long scanGeneration;
    private Runnable queued;
    private long queuedAt;

    long generation() { return generation; }
    boolean current(long token) { return generation == token; }
    void invalidate() { generation++; queued = null; }
    boolean beginScan(boolean requestedManually) {
        if (scanning) {
            if (requestedManually) { manual = true; scanGeneration = generation; }
            return false;
        }
        scanning = true; manual = requestedManually; scanGeneration = generation;
        return true;
    }
    /** 0 stale; 1 automatic; 2 manual. Every completion settles the scan. */
    int finishScan() {
        if (!scanning) return 0;
        scanning = false;
        return !current(scanGeneration) ? 0 : manual ? 2 : 1;
    }
    void queue(Runnable reconnect, long now) { queued = reconnect; queuedAt = now; }
    boolean queued() { return queued != null; }
    boolean expire(long now) {
        if (queued == null || now - queuedAt < 15000) return false;
        queued = null;
        return true;
    }
    Runnable take(boolean ownerSettled, boolean foreground) {
        if (!ownerSettled || !foreground) return null;
        Runnable next = queued; queued = null; return next;
    }

    /** Manual, remote and lifecycle stops share one terminal event and one live-output cleanup. */
    static final class StopCleanup {
        private final java.util.concurrent.atomic.AtomicBoolean started = new java.util.concurrent.atomic.AtomicBoolean();
        void stop(boolean ownsTransport, Runnable terminal, Runnable localCleanup, dev.kishilab.diagnostics.LivePcmBuffer buffer,
                StreamingUsbState<?> usb, long now) {
            if (!started.compareAndSet(false, true)) return;
            try {
                try { if (ownsTransport) terminal.run(); }
                finally { localCleanup.run(); }
            } finally {
                if (buffer != null) buffer.close();
                usb.stop(now);
            }
        }
    }

    /** Android may destroy the Service before or after the worker ends. Neither alone releases ownership. */
    static final class Settlement {
        private boolean worker, destruction, released;
        boolean workerDone() { worker = true; return claim(); }
        boolean serviceDestroyed() { destruction = true; return claim(); }
        boolean workerSettled() { return worker; }
        private boolean claim() {
            if (!worker || !destruction || released) return false;
            released = true;
            return true;
        }
    }
}