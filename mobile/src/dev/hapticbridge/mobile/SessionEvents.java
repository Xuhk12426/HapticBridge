package dev.hapticbridge.mobile;

import java.nio.ByteBuffer;
import java.util.ArrayDeque;
import java.util.UUID;

/** Fixed wire IDs, no user text. Replay only this host's bounded window on reconnect. */
final class SessionEvents {
    enum Event {
        CONNECT, AUTHENTICATED, LOST, REJECTED, USB_ATTACHED, USB_DETACHED, PERMISSION_GRANTED,
        PERMISSION_DENIED, LIVE_READY, USB_FAILED, LOCAL_STARTED, LOCAL_FINISHED, MODE_E, MODE_F,
        MODE_G, ARTEMIS_STARTED, ARTEMIS_ENDED, USB_REQUIRED, INITIALIZING, LOCAL_FAILED,
        HOTSPOT_REQUEST, HOTSPOT_FALLBACK, DIRECT_VERIFIED
    }
    private static final ArrayDeque<byte[]> history = new ArrayDeque<>(), pending = new ArrayDeque<>();
    private static long id = UUID.randomUUID().getLeastSignificantBits(), sequence;
    private static String peer;

    static synchronized void begin(String fingerprint) {
        if (peer != null && !peer.equals(fingerprint)) clear();
        peer = fingerprint;
        add(Event.CONNECT);
    }

    static synchronized void add(Event event) {
        byte[] entry = ByteBuffer.allocate(25).putLong(id).putLong(++sequence)
                .putLong(System.currentTimeMillis()).put((byte)event.ordinal()).array();
        if (history.size() == 128) history.removeFirst();
        history.addLast(entry);
        if (pending.size() == 128) pending.removeFirst();
        pending.addLast(entry);
    }

    static synchronized void replay() { pending.clear(); pending.addAll(history); }
    static synchronized byte[] next() { return pending.pollFirst(); }
    static synchronized void clear() {
        history.clear();
        pending.clear();
        id = UUID.randomUUID().getLeastSignificantBits();
        sequence = 0;
        peer = null;
    }

    static synchronized String report() {
        StringBuilder text = new StringBuilder("HapticBridge Android\n");
        for (byte[] entry : history) {
            ByteBuffer event = ByteBuffer.wrap(entry);
            text.append(Long.toHexString(event.getLong())).append(" #").append(event.getLong())
                .append(" ").append(new java.util.Date(event.getLong())).append(" ")
                .append(Event.values()[event.get()]).append('\n');
        }
        return text.toString();
    }
}
