package dev.hapticbridge.mobile;

import java.io.File;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.util.ArrayDeque;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Structured events only. Disk writes are serialized away from controller and audio paths. */
final class SessionEvents {
    enum Event {
        CONNECT, AUTHENTICATED, LOST, REJECTED, USB_ATTACHED, USB_DETACHED, PERMISSION_GRANTED,
        PERMISSION_DENIED, LIVE_READY, USB_FAILED, LOCAL_STARTED, LOCAL_FINISHED, MODE_E, MODE_F,
        MODE_G, ARTEMIS_STARTED, ARTEMIS_ENDED, USB_REQUIRED, INITIALIZING, LOCAL_FAILED,
        HOTSPOT_REQUEST, HOTSPOT_FALLBACK, DIRECT_VERIFIED,
        STREAM_PACKETS, STREAM_GAPS, STREAM_LATE, USB_UNDERRUN, AUTH_TIMEOUT, NETWORK_DENIED,
        ARTEMIS_FAILURE, INTENTIONAL_STOP, SESSION_STARTED
    }
    private static final ArrayDeque<byte[]> history = new ArrayDeque<>(), pending = new ArrayDeque<>();
    private static final ExecutorService disk = Executors.newSingleThreadExecutor();
    private static SessionJournal journal;
    private static SessionJournal.Session failed;
    private static SessionJournal.Session stoppedSession;
    private static long id = UUID.randomUUID().getLeastSignificantBits(), sequence;
    private static String peer;
    private static boolean dirty, writing;

    static synchronized void initialize(File filesDirectory) {
        if (journal != null) return;
        journal = new SessionJournal(new File(filesDirectory, "session-diagnostics"));
        try {
            failed = journal.read("failed");
            stoppedSession = journal.read("stopped");
            SessionJournal.Session interrupted = journal.read("active");
            if (interrupted != null && (stoppedSession == null || stoppedSession.id != interrupted.id))
                failed = interrupted;
        } catch (IOException error) {
            java.util.logging.Logger.getLogger("HapticBridge").warning("Diagnostic journal recovery failed");
        }
        persist();
    }

    static synchronized void begin(String fingerprint) {
        if (peer != null) clear();
        if (fingerprint == null || !fingerprint.matches("[0-9a-fA-F]{64}")) return;
        peer = fingerprint.toLowerCase(java.util.Locale.ROOT);
        add(Event.CONNECT);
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
            stoppedSession.events.add(marker);
        }
        reset();
        persist();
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
    static synchronized byte[] next() { return pending.pollFirst(); }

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
