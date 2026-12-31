package dev.hapticbridge.mobile;

import java.io.File;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.util.ArrayDeque;
import java.util.UUID;
import java.util.concurrent.Executors;

/** Structured events only. Disk writes are serialized away from controller and audio paths. */
final class SessionEvents {
    enum Event {
        CONNECT, AUTHENTICATED, LOST, REJECTED, USB_ATTACHED, USB_DETACHED, PERMISSION_GRANTED,
        PERMISSION_DENIED, LIVE_READY, USB_FAILED, LOCAL_STARTED, LOCAL_FINISHED, MODE_E, MODE_F,
        MODE_G, ARTEMIS_STARTED, ARTEMIS_ENDED, USB_REQUIRED, INITIALIZING, LOCAL_FAILED,
        HOTSPOT_REQUEST, HOTSPOT_FALLBACK, DIRECT_VERIFIED,
        STREAM_PACKETS, STREAM_GAPS, STREAM_LATE, USB_UNDERRUN, AUTH_TIMEOUT, NETWORK_DENIED,
        ARTEMIS_FAILURE, INTENTIONAL_STOP, SESSION_STARTED,
        USB_VENDOR, USB_PRODUCT, USB_REVISION, RENDERER_ACTIVE, USB_FAILURE_STAGE,
        NETWORK_STAGE, NETWORK_JITTER_MS, AUDIO_DISCARDED_PAIRS, AUDIO_UNDERRUN_PAIRS,
        AUDIO_RECOVERIES, ARTEMIS_STAGE, LOCAL_FAILURE_STAGE, FIRMWARE_REPORTED, RECOVERY_ID_HIGH, RECOVERY_ID_LOW
    }
    private static final ArrayDeque<byte[]> history = new ArrayDeque<>(), pending = new ArrayDeque<>();
    private static final java.util.concurrent.ScheduledExecutorService disk =
            Executors.newSingleThreadScheduledExecutor(task -> {
                Thread thread = new Thread(task, "haptic-session-journal");
                thread.setDaemon(true);
                return thread;
            });
    private static final long STOP_RETENTION_MS = 15 * 60 * 1000L;
    private static SessionJournal journal;
    private static SessionJournal.Session failed;
    private static SessionJournal.Session stoppedSession;
    private static long id = UUID.randomUUID().getLeastSignificantBits(), sequence;
    private static String peer;
    static volatile boolean structured;
    // In-memory aggregate observations, never key values or USB/peer identifiers.
    static volatile String inputDiagnostics = "";
    private static boolean dirty, writing;

    static synchronized void initialize(File filesDirectory) {
        if (journal != null) return;
        journal = new SessionJournal(new File(filesDirectory, "session-diagnostics"));
        failed = readJournal("failed");
        stoppedSession = readJournal("stopped");
        SessionJournal.Session interrupted = readJournal("active");
        if (interrupted != null && (stoppedSession == null || stoppedSession.id != interrupted.id))
            failed = interrupted;
        if (stoppedSession != null) {
            byte[] last = stoppedSession.events.peekLast();
            long age = last == null ? STOP_RETENTION_MS :
                    System.currentTimeMillis() - ByteBuffer.wrap(last).getLong(16);
            if (age < 0 || age >= STOP_RETENTION_MS) stoppedSession = null;
            else expireStopped(stoppedSession, STOP_RETENTION_MS - age);
        }
        persist();
    }

    private static SessionJournal.Session readJournal(String name) {
        try { return journal.read(name); }
        catch (IOException error) {
            java.util.logging.Logger.getLogger("HapticBridge").warning("Diagnostic journal recovery failed: " + name);
            return null;
        }
    }

    private static void expireStopped(SessionJournal.Session session, long delay) {
        disk.schedule(() -> {
            synchronized (SessionEvents.class) {
                if (stoppedSession == session) { stoppedSession = null; persist(); }
            }
        }, delay, java.util.concurrent.TimeUnit.MILLISECONDS);
    }

    static synchronized void begin(String fingerprint) {
        if (peer != null) clear();
        if (fingerprint == null || !fingerprint.matches("[0-9a-fA-F]{64}")) return;
        peer = fingerprint.toLowerCase(java.util.Locale.ROOT);
        if (stoppedSession != null && !stoppedSession.peer.equals(peer)) stoppedSession = null;
        add(Event.CONNECT);
        if (failed != null && failed.peer.equals(peer)) {
            metric(Event.RECOVERY_ID_HIGH, failed.id >>> 32);
            metric(Event.RECOVERY_ID_LOW, failed.id & 0xffffffffL);
        }
    }

    static synchronized void add(Event event) {
        append(event, System.currentTimeMillis());
    }

    // Metric events pack Unix seconds and an unsigned 32-bit count into the time field.
    static synchronized void metric(Event event, long count) {
        if (event.ordinal() < Event.STREAM_PACKETS.ordinal()) return;
        long packed = ((System.currentTimeMillis() / 1000) << 32) | Math.min(0xffffffffL, Math.max(0, count));
        append(event, packed);
    }

    private static void append(Event event, long value) {
        byte[] entry = ByteBuffer.allocate(25).putLong(id).putLong(++sequence)
                .putLong(value).put((byte)event.ordinal()).array();
        if (history.size() == 128) history.removeFirst();
        history.addLast(entry);
        int limit = failed != null && failed.peer.equals(peer) ? 256 : 128;
        if (pending.size() >= limit) pending.removeFirst();
        pending.addLast(entry);
        if (peer != null) persist();
    }

    static synchronized void failure() {
        if (peer != null && !history.isEmpty()) {
            failed = new SessionJournal.Session(peer, id);
            failed.events.addAll(history);
        }
        reset();
        persist();
    }

    // An intentional stop leaves a previous failure intact.
    static synchronized void clear() { reset(); persist(); }
    static synchronized void intentional() {
        if (peer != null) {
            stoppedSession = new SessionJournal.Session(peer, id);
            byte[] marker = ByteBuffer.allocate(25).putLong(id).putLong(++sequence)
                    .putLong(System.currentTimeMillis()).put((byte)Event.INTENTIONAL_STOP.ordinal()).array();
            stoppedSession.events.addAll(history);
            if (stoppedSession.events.size() >= 128) stoppedSession.events.removeFirst();
            stoppedSession.events.add(marker);
            expireStopped(stoppedSession, STOP_RETENTION_MS);
        }
        reset();
        if (stoppedSession != null) pending.addAll(stoppedSession.events);
        persist();
    }

    static void awaitStopDelivery() {
        long deadline = System.nanoTime() + 250_000_000L;
        while (System.nanoTime() < deadline) {
            synchronized (SessionEvents.class) { if (stoppedSession == null) return; }
            try { Thread.sleep(10); }
            catch (InterruptedException interrupted) { Thread.currentThread().interrupt(); return; }
        }
    }
    private static void reset() {
        history.clear(); pending.clear();
        id = UUID.randomUUID().getLeastSignificantBits();
        sequence = 0; peer = null;
    }

    static synchronized void replay() { replay(false); }
    static synchronized void replay(boolean durable) {
        pending.clear();
        if (durable && stoppedSession != null && stoppedSession.peer.equals(peer))
            pending.addAll(stoppedSession.events);
        if (failed != null && failed.peer.equals(peer)) pending.addAll(failed.events);
        if (durable && peer != null) pending.add(ByteBuffer.allocate(25).putLong(id).putLong(1)
                .putLong(System.currentTimeMillis()).put((byte)Event.SESSION_STARTED.ordinal()).array());
        pending.addAll(history);
    }
    static synchronized boolean finishing() { return stoppedSession != null && peer == null; }

    static synchronized byte[] next(boolean structured) {
        byte[] entry;
        while ((entry = pending.pollFirst()) != null) {
            if (structured || (entry[24] & 255) < 32) return entry;
        }
        return null;
    }
    static synchronized byte[] next() { return next(true); }

    static synchronized void acknowledge(long session, long lastSequence) {
        if (stoppedSession != null && stoppedSession.id == session &&
                lastSequence >= ByteBuffer.wrap(stoppedSession.events.peekLast()).getLong(8)) {
            stoppedSession = null;
            persist();
        }
        if (failed == null || failed.id != session || failed.events.isEmpty()) return;
        long end = ByteBuffer.wrap(failed.events.peekLast()).getLong(8);
        if (lastSequence >= end) { failed = null; persist(); }
    }

    private static void persist() {
        if (journal == null) return;
        dirty = true;
        if (writing) return;
        writing = true;
        disk.execute(() -> {
            for (;;) {
                SessionJournal.Session active, previous, stopped;
                synchronized (SessionEvents.class) {
                    if (!dirty) { writing = false; return; }
                    dirty = false;
                    active = peer == null ? null : new SessionJournal.Session(peer, id);
                    if (active != null) active.events.addAll(history);
                    previous = failed; // immutable after publication
                    stopped = stoppedSession;
                }
                try {
                    journal.write("stopped", stopped);
                    journal.write("failed", previous);
                    journal.write("active", active);
                } catch (IOException error) {
                    java.util.logging.Logger.getLogger("HapticBridge").warning("Diagnostic journal write failed");
                }
            }
        });
    }

    static synchronized String report() {
        StringBuilder text = new StringBuilder("HapticBridge Android\n");
        if (!inputDiagnostics.isEmpty()) text.append(inputDiagnostics).append('\n');
        if (failed != null && (peer == null || failed.peer.equals(peer))) append(text, failed.events);
        append(text, history);
        return text.toString();
    }
    private static void append(StringBuilder text, Iterable<byte[]> entries) {
        for (byte[] entry : entries) {
            ByteBuffer event = ByteBuffer.wrap(entry);
            long id = event.getLong(), sequence = event.getLong(), value = event.getLong();
            Event kind = Event.values()[event.get() & 255];
            text.append(Long.toHexString(id)).append(" #").append(sequence).append(" ")
                    .append(new java.util.Date(kind.ordinal() >= Event.STREAM_PACKETS.ordinal() ?
                            (value >>> 32) * 1000 : value)).append(" ").append(kind);
            if (kind.ordinal() >= Event.STREAM_PACKETS.ordinal()) text.append(" = ").append(value & 0xffffffffL);
            text.append('\n');
        }
    }
}
