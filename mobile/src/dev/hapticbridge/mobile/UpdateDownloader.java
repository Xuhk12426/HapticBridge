package dev.hapticbridge.mobile;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Locale;

/** Downloads one release package with progress, cancellation, retry and checksum verification. */
final class UpdateDownloader {
    interface Progress {
        void update(long completedBytes, long totalBytes);
        default void verifying() { }
    }

    interface Cancellation {
        boolean cancelled();
    }

    static final int ATTEMPTS = 3;

    /** Downloads and verifies {@code asset} into {@code target}. The partial file is discarded on failure. */
    static File download(UpdateRelease.Asset asset, File target, Progress progress, Cancellation cancellation) throws Failure {
        if (asset == null || !asset.sha256().matches("[0-9a-f]{64}"))
            throw new Failure("The release does not publish a valid SHA-256 checksum.");
        File partial = new File(target.getParentFile(), target.getName() + ".part");
        Failure last = null;
        for (int attempt = 1; attempt <= ATTEMPTS; attempt++) {
            if (cancellation.cancelled()) throw new Cancelled();
            try {
                transfer(asset, partial, progress, cancellation);
                progress.verifying();
                verify(partial, asset);
                if (!partial.renameTo(target)) throw new Failure("The downloaded package could not be finalized.");
                return target;
            } catch (Failure failure) {
                last = failure;
                if (failure instanceof IntegrityFailure) partial.delete();
                if (cancellation.cancelled()) throw failure instanceof Cancelled ? failure : new Cancelled();
                if (attempt < ATTEMPTS) pause(attempt);
            }
        }
        throw last;
    }

    private static void transfer(UpdateRelease.Asset asset, File partial, Progress progress, Cancellation cancellation) throws Failure {
        HttpURLConnection connection = null;
        try {
            long existing = partial.length();
            if (asset.size > 0 && existing > asset.size) { partial.delete(); existing = 0; }
            if (asset.size > 0 && existing == asset.size) return;
            connection = open(asset, existing);
            int status = connection.getResponseCode();
            boolean append = existing > 0 && status == 206;
            if (append && !validRange(connection.getHeaderField("Content-Range"), existing)) {
                connection.disconnect();
                partial.delete();
                existing = 0;
                connection = open(asset, 0);
                status = connection.getResponseCode();
                append = false;
            }
            if (status == 416 && existing > 0) {
                connection.disconnect();
                partial.delete();
                connection = open(asset, 0);
                status = connection.getResponseCode();
                append = false;
            }
            if (!append && (status < 200 || status >= 300)) {
                throw new Failure("The download server returned HTTP " + status + ".");
            }
            long total = asset.size > 0 ? asset.size : -1;
            long completed = append ? existing : 0;
            progress.update(completed, total);
            try (InputStream stream = connection.getInputStream();
                 FileOutputStream output = new FileOutputStream(partial, append)) {
                byte[] buffer = new byte[16384];
                int count;
                while ((count = stream.read(buffer)) >= 0) {
                    if (cancellation.cancelled()) throw new Cancelled();
                    output.write(buffer, 0, count);
                    completed += count;
                    progress.update(completed, total);
                }
            }
            if (asset.size > 0 && completed != asset.size)
                throw new Failure("The downloaded package was incomplete.");
        } catch (Failure failure) {
            throw failure;
        } catch (IOException failure) {
            throw new Failure("The download connection failed. Check the network and retry.");
        } finally {
            if (connection != null) connection.disconnect();
        }
    }

    private static HttpURLConnection open(UpdateRelease.Asset asset, long resumeFrom) throws IOException {
        URL url = new URL(asset.url);
        if (!"https".equalsIgnoreCase(url.getProtocol())) throw new IOException("HTTPS is required.");
        HttpURLConnection connection = (HttpURLConnection) url.openConnection();
        connection.setConnectTimeout(15000);
        connection.setReadTimeout(30000);
        connection.setRequestProperty("User-Agent", "HapticBridge-Mobile updater");
        if (resumeFrom > 0) connection.setRequestProperty("Range", "bytes=" + resumeFrom + "-");
        return connection;
    }

    static boolean validRange(String header, long offset) {
        if (header == null || offset <= 0) return false;
        return header.matches("bytes " + offset + "-[0-9]+/(?:[0-9]+|\\*)");
    }

    private static void verify(File file, UpdateRelease.Asset asset) throws Failure {
        String expected = asset.sha256();
        if (expected.isEmpty()) throw new Failure("The release does not publish a package checksum.");
        MessageDigest digest;
        try {
            digest = MessageDigest.getInstance("SHA-256");
        } catch (NoSuchAlgorithmException impossible) {
            throw new Failure("Checksum verification is unavailable on this device.");
        }
        InputStream stream = null;
        try {
            stream = new FileInputStream(file);
            byte[] buffer = new byte[65536];
            int count;
            while ((count = stream.read(buffer)) >= 0) digest.update(buffer, 0, count);
        } catch (IOException failure) {
            throw new Failure("The downloaded package could not be read.");
        } finally {
            if (stream != null) try { stream.close(); } catch (IOException ignored) { }
        }
        StringBuilder hex = new StringBuilder();
        for (byte value : digest.digest()) hex.append(String.format(Locale.ROOT, "%02x", value));
        if (!hex.toString().equals(expected))
            throw new IntegrityFailure();
    }

    private static void pause(int attempt) throws Failure {
        try {
            Thread.sleep(1000L * attempt);
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            throw new Cancelled();
        }
    }

    /** Progress percentage, or 0 while the total size is unknown. */
    static int percent(long completed, long total) {
        if (total <= 0 || completed <= 0) return 0;
        long value = completed * 100 / total;
        return (int) Math.min(100L, value);
    }

    static String formatBytes(long bytes) {
        if (bytes < 0) return "unknown";
        if (bytes < 1024) return bytes + " B";
        double kilobytes = bytes / 1024.0;
        if (kilobytes < 1024) return String.format(Locale.ROOT, "%.1f KB", kilobytes);
        return String.format(Locale.ROOT, "%.1f MB", kilobytes / 1024.0);
    }

    static class Failure extends Exception {
        final String userMessage;

        Failure(String userMessage) {
            super(userMessage);
            this.userMessage = userMessage;
        }
    }

    static final class Cancelled extends Failure {
        Cancelled() {
            super("Download cancelled.");
        }
    }

    static final class IntegrityFailure extends Failure {
        IntegrityFailure() { super("The downloaded package did not match its published checksum."); }
    }
}
