package dev.hapticbridge.mobile;

final class HidProbeTranscript {
    private static final char[] HEX = "0123456789abcdef".toCharArray();

    static int descriptorLength(byte[] raw, int number) {
        if (raw == null) return 0;
        boolean selected = false;
        for (int offset = 0; offset + 2 <= raw.length;) {
            int size = raw[offset] & 255;
            if (size < 2 || size > raw.length - offset) return 0;
            int type = raw[offset + 1] & 255;
            if (type == 4)
                selected = size >= 9 && (raw[offset + 2] & 255) == number && raw[offset + 3] == 0;
            if (selected && type == 0x21 && size >= 6) {
                int count = Math.min(raw[offset + 5] & 255, (size - 6) / 3);
                for (int item = offset + 6; item < offset + 6 + count * 3; item += 3) {
                    if ((raw[item] & 255) != 0x22) continue;
                    int length = (raw[item + 1] & 255) | (raw[item + 2] & 255) << 8;
                    return length <= 4096 ? length : 0;
                }
            }
            offset += size;
        }
        return 0;
    }

    static String hex(byte[] bytes, int length) {
        char[] text = new char[length * 2];
        for (int i = 0; i < length; i++) {
            text[2 * i] = HEX[(bytes[i] & 255) >> 4];
            text[2 * i + 1] = HEX[bytes[i] & 15];
        }
        return new String(text);
    }
}
