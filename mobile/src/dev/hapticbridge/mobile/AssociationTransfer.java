package dev.hapticbridge.mobile;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.Arrays;
import java.util.Locale;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

/** Bounded request and chunk response state for the authenticated wireless controller stream. */
final class AssociationTransfer {
    static final int REQUEST_FLAG = 64;
    static final int REQUEST_BYTES = 122;
    static final int RESPONSE_CHUNK_BYTES = 960 - 25;
    private static final String UUID = "[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}";
    private static final String PIN = "[0-9a-f]{64}";
    private static final SecureRandom RANDOM = new SecureRandom();

    private AssociationTransfer() { }

    static String responseId(byte[] payload) {
        if (payload.length != 960 || payload[0] != 'H' || payload[1] != 'B' ||
                payload[2] != 'A' || payload[3] != 'R') return null;
        StringBuilder value = new StringBuilder(32);
        for (int i = 5; i < 21; i++) value.append(String.format(Locale.ROOT, "%02x", payload[i] & 255));
        return value.toString();
    }

    /** A canceled request's late frame can be discarded, but only with valid frame shape. */
    static void validateCanceledResponse(byte[] payload) throws IOException {
        if (responseId(payload) == null) throw new IOException("Invalid canceled association frame.");
        int status = payload[4] & 255;
        int total = (payload[21] & 255) << 8 | payload[22] & 255;
        int offset = (payload[23] & 255) << 8 | payload[24] & 255;
        if (status > 5 || (status != 0 && (total != 0 || offset != 0)) ||
                (status == 0 && (total < 1 || total > 4096 || offset >= total)))
            throw new IOException("Invalid canceled association response fields.");
        int length = status == 0 ? Math.min(RESPONSE_CHUNK_BYTES, total - offset) : 0;
        for (int i = 25; i < 25 + length; i++)
            if ((payload[i] & 0x80) != 0) throw new IOException("Canceled association response is not ASCII.");
        for (int i = 25 + length; i < payload.length; i++)
            if (payload[i] != 0) throw new IOException("Invalid canceled association response padding.");
    }

    static final class Result {
        final int status;
        final String proof;
        Result(int status, String proof) { this.status = status; this.proof = proof; }
    }

    static final class Transfer {
        final String uuid, apolloPin, hapticPin;
        final byte[] id = new byte[16];
        private final CountDownLatch completion = new CountDownLatch(1);
        private final byte[] request = new byte[REQUEST_BYTES];
        private final ByteArrayOutputStream proof = new ByteArrayOutputStream();
        private Result result;
        private IOException failure;
        private boolean sent;
        private int expectedTotal = -1;

        Transfer(String uuid, String apolloPin, String hapticPin) {
            this.uuid = uuid.toLowerCase(Locale.ROOT);
            this.apolloPin = apolloPin.toLowerCase(Locale.ROOT);
            this.hapticPin = hapticPin.toLowerCase(Locale.ROOT);
            if (!this.uuid.matches(UUID) || !this.apolloPin.matches(PIN) || !this.hapticPin.matches(PIN))
                throw new IllegalArgumentException("The selected Apollo identity is invalid.");
            do { RANDOM.nextBytes(id); } while (allZeroes(id));
            ByteBuffer.wrap(request).order(ByteOrder.BIG_ENDIAN).put(new byte[]{'H','B','A','R',1,1})
                    .put(id).put(this.uuid.getBytes(StandardCharsets.US_ASCII))
                    .put(this.apolloPin.getBytes(StandardCharsets.US_ASCII));
        }

        synchronized byte[] requestForReport() {
            if (sent || isDone()) return null;
            sent = true;
            return request;
        }

        synchronized boolean acceptResponse(byte[] payload) throws IOException {
            if (isDone()) throw new IOException("Unexpected repeated association response.");
            if (payload.length != 960 || payload[0] != 'H' || payload[1] != 'B' ||
                    payload[2] != 'A' || payload[3] != 'R')
                throw new IOException("Invalid Windows association response.");
            int status = payload[4] & 255;
            if (status > 5 || !MessageDigest.isEqual(id, Arrays.copyOfRange(payload, 5, 21)))
                throw new IOException("Association response did not match the pending request.");
            int total = (payload[21] & 255) << 8 | payload[22] & 255;
            int offset = (payload[23] & 255) << 8 | payload[24] & 255;
            if (status != 0) {
                if (proof.size() != 0 || total != 0 || offset != 0 || !zeroes(payload, 25))
                    throw new IOException("Invalid failed association response.");
                finish(new Result(status, null));
                return true;
            }
            if (total < 1 || total > 4096 || offset != proof.size() ||
                    (expectedTotal != -1 && total != expectedTotal))
                throw new IOException("Invalid association response length or offset.");
            expectedTotal = total;
            int length = Math.min(RESPONSE_CHUNK_BYTES, total - offset);
            if (length <= 0 || !zeroes(payload, 25 + length))
                throw new IOException("Invalid association response chunk.");
            proof.write(payload, 25, length);
            if (proof.size() == total) {
                byte[] document = proof.toByteArray();
                for (byte value : document) if ((value & 0x80) != 0)
                    throw new IOException("Association response is not ASCII.");
                finish(new Result(0, new String(document, StandardCharsets.US_ASCII)));
                return true;
            }
            return false;
        }

        boolean matchesResponseId(byte[] payload) {
            return payload.length == 960 && payload[0] == 'H' && payload[1] == 'B' &&
                    payload[2] == 'A' && payload[3] == 'R' &&
                    MessageDigest.isEqual(id, Arrays.copyOfRange(payload, 5, 21));
        }

        String idHex() {
            StringBuilder value = new StringBuilder(32);
            for (byte part : id) value.append(String.format(Locale.ROOT, "%02x", part & 255));
            return value.toString();
        }

        synchronized void fail(IOException error) {
            if (!isDone()) {
                failure = error;
                completion.countDown();
            }
        }

        Result await(long timeout, TimeUnit unit) throws Exception {
            if (!completion.await(timeout, unit)) throw new TimeoutException("Windows did not answer the association request in time.");
            if (failure != null) throw failure;
            return result;
        }

        boolean isDone() { return completion.getCount() == 0; }

        boolean sameTarget(Transfer other) {
            return other != null && uuid.equals(other.uuid) && apolloPin.equals(other.apolloPin) && hapticPin.equals(other.hapticPin);
        }

        private void finish(Result value) {
            result = value;
            completion.countDown();
        }

        private static boolean zeroes(byte[] bytes, int start) {
            for (int i = start; i < bytes.length; i++) if (bytes[i] != 0) return false;
            return true;
        }

        private static boolean allZeroes(byte[] bytes) { return zeroes(bytes, 0); }
    }
}
