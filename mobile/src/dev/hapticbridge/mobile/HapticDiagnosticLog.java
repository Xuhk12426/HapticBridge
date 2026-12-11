package dev.hapticbridge.mobile;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;

final class HapticDiagnosticLog {
    static final int LIMIT = 128 * 1024;
    private static final String NAME = "haptic-fidelity-2.3";

    static synchronized void append(File directory, long timestamp, String event) throws IOException {
        byte[] line = (timestamp + " " + event + "\n").getBytes(StandardCharsets.UTF_8);
        if (line.length > 4096) throw new IOException("Diagnostic line too large");
        File current = new File(directory, NAME + ".txt");
        File previous = new File(directory, NAME + ".previous.txt");
        if (current.length() + line.length > LIMIT) {
            if (previous.exists() && !previous.delete()) throw new IOException("Could not rotate diagnostic log");
            if (!current.renameTo(previous)) throw new IOException("Could not rotate diagnostic log");
        }
        try (FileOutputStream output = new FileOutputStream(current, true)) { output.write(line); }
    }

    static synchronized byte[] snapshot(File directory) throws IOException {
        ByteArrayOutputStream output = new ByteArrayOutputStream();
        copy(new File(directory, NAME + ".previous.txt"), output);
        copy(new File(directory, NAME + ".txt"), output);
        return output.toByteArray();
    }

    private static void copy(File file, ByteArrayOutputStream output) throws IOException {
        if (!file.isFile()) return;
        try (FileInputStream source = new FileInputStream(file)) {
            byte[] buffer = new byte[4096];
            int read, remaining = LIMIT;
            while (remaining > 0 && (read = source.read(buffer, 0, Math.min(buffer.length, remaining))) > 0) {
                output.write(buffer, 0, read);
                remaining -= read;
            }
        }
    }
}
