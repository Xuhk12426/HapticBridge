package dev.hapticbridge.mobile;

import java.io.*;
import java.nio.file.*;
import java.util.ArrayDeque;

/** Private, bounded crash recovery for structured session events. Contains no credentials. */
final class SessionJournal {
    private static final int MAGIC = 0x48424a31, LIMIT = 128;
    private final File directory;
    SessionJournal(File directory) { this.directory = directory; }

    static final class Session {
        String peer;
        long id;
        final ArrayDeque<byte[]> events = new ArrayDeque<>();
        Session(String peer, long id) { this.peer = peer; this.id = id; }
    }

    Session read(String name) throws IOException {
        File file = new File(directory, name);
        if (!file.isFile()) return null;
        try (DataInputStream in = new DataInputStream(new FileInputStream(file))) {
            if (in.readInt() != MAGIC) throw new IOException("Invalid journal");
            String peer = in.readUTF();
            if (!peer.matches("[0-9a-fA-F]{64}")) throw new IOException("Invalid peer");
            Session session = new Session(peer, in.readLong());
            int count = in.readInt();
            if (count < 0 || count > LIMIT) throw new IOException("Invalid event count");
            for (int i = 0; i < count; i++) {
                byte[] event = new byte[25];
                in.readFully(event);
                java.nio.ByteBuffer fields = java.nio.ByteBuffer.wrap(event);
                if (fields.getLong() != session.id || fields.getLong() <= 0 ||
                        (event[24] & 255) >= SessionEvents.Event.values().length)
                    throw new IOException("Invalid journal event");
                session.events.add(event);
            }
            if (in.read() != -1) throw new IOException("Trailing journal data");
            return session;
        }
    }

    void write(String name, Session session) throws IOException {
        File file = new File(directory, name);
        if (session == null) {
            Files.deleteIfExists(file.toPath());
            return;
        }
        if (!directory.isDirectory() && !directory.mkdirs()) throw new IOException("Journal directory unavailable");
        File temporary = new File(directory, name + ".tmp");
        try {
            try (FileOutputStream fileOut = new FileOutputStream(temporary);
                 DataOutputStream out = new DataOutputStream(fileOut)) {
                out.writeInt(MAGIC);
                out.writeUTF(session.peer);
                out.writeLong(session.id);
                out.writeInt(Math.min(LIMIT, session.events.size()));
                int count = 0;
                for (byte[] event : session.events) {
                    if (count++ == LIMIT) break;
                    out.write(event);
                }
                out.flush();
                fileOut.getFD().sync();
            }
            Files.move(temporary.toPath(), file.toPath(), StandardCopyOption.REPLACE_EXISTING,
                    StandardCopyOption.ATOMIC_MOVE);
        } finally { Files.deleteIfExists(temporary.toPath()); }
    }
}
