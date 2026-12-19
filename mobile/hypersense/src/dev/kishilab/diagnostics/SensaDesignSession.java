package dev.kishilab.diagnostics;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;

/** Only for the 0727 XL. Stream-only firmware must never receive these commands. */
final class SensaDesignSession implements AutoCloseable {
    interface Exchange {
        int transfer(byte[] out, byte[] in) throws IOException;
    }

    private final Exchange usb;
    private final PcmPlayback.Stop stop;
    private final byte[] command = new byte[64], answer = new byte[64];
    private boolean restore;

    SensaDesignSession(Exchange usb, PcmPlayback.Stop stop) {
        this.usb = usb;
        this.stop = stop;
    }

    private void request(int id, int expected, int... payload) throws IOException {
        if (stop.requestedAt() >= 0 && !(id == 7 && payload[0] == 2))
            throw new IOException("XL setup cancelled.");
        java.util.Arrays.fill(command, (byte)0);
        command[0] = 2;
        command[1] = (byte)(payload.length + 4);
        command[3] = 1;
        command[4] = (byte)id;
        for (int i = 0; i < payload.length; i++) command[5+i] = (byte)payload[i];
        int bytes = usb.transfer(command, answer);
        if (bytes < expected + 5 || bytes > 64 || answer[0] != 1 || answer[1] != expected + 4 ||
                answer[2] != 0 || answer[3] != 1 || answer[4] != (byte)id)
            throw new IOException("Invalid XL reply for command " + Integer.toHexString(id));
    }

    void open() throws IOException {
        request(0x90, 2, 0, 0);
        int size = (answer[5] & 255) * 256 + (answer[6] & 255);
        if (size < 1 || size > 4096) throw new IOException("Unsupported XL metadata length.");
        byte[] bytes = new byte[size];
        for (int offset = 0; offset < size;) {
            int count = Math.min(50, size - offset);
            request(0x91, count + 3, offset >> 8, offset, count, 0, 0);
            if (answer[5] != command[5] || answer[6] != command[6] || answer[7] != count)
                throw new IOException("Out-of-order XL capability data.");
            System.arraycopy(answer, 8, bytes, offset, count);
            offset += count;
        }
        while (size > 0 && bytes[size-1] == 0) size--;
        String json = StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(bytes, 0, size)).toString();
        validate(json);
        request(0x87, 1, 0);
        if (answer[5] == 0) return;
        if (answer[5] != 2) throw new IOException("Unknown XL firmware mode. No changes made.");
        restore = true; // A lost ACK does not prove the controller missed the change.
        setMode(0);
    }

    private void setMode(int value) throws IOException {
        request(7, 1, value);
        if (answer[5] != value) throw new IOException("XL mode acknowledgement mismatch.");
    }

    @Override public void close() throws IOException {
        if (restore) {
            restore = false;
            try { setMode(2); }
            catch (IOException failure) { throw new IOException("XL mode restore failed. Reconnect the controller.", failure); }
        }
    }

    private static void expect(Map<?, ?> object, String key, long value) throws IOException {
        if (!Long.valueOf(value).equals(object.get(key))) throw new IOException("Unsupported XL capability " + key);
    }

    static void validate(String text) throws IOException {
        try {
            Map<?, ?> root = (Map<?, ?>)BoundedJson.parse(text);
            expect(root, "StreamBodyType", 1);
            if (root.containsKey("NumberBodyPart")) expect(root, "NumberBodyPart", 2);
            List<?> grips = (List<?>)root.get("Bodypart");
            if (grips.size() != 2) throw new IOException("XL requires two grips.");
            for (int side = 0; side < 2; side++) {
                Map<?, ?> grip = (Map<?, ?>)grips.get(side);
                expect(grip, "BodypartID", side == 0 ? 216 : 116);
                Map<?, ?> layout = (Map<?, ?>)grip.get("StreamCharacteristics");
                expect(layout, "Bands", 3);
                expect(layout, "Points", 4);
                expect(layout, "Transients", 2);
                List<?> ranges = (List<?>)((Map<?, ?>)grip.get("Characteristics")).get("ValueReport");
                if (ranges.size() != 1) throw new IOException("Ambiguous XL frequency range.");
                Map<?, ?> range = (Map<?, ?>)ranges.get(0);
                expect(range, "FrequencyMin", 30);
                expect(range, "FrequencyMax", 400);
            }
        } catch (RuntimeException malformed) {
            throw new IOException("Invalid XL capability data.", malformed);
        }
    }
}
