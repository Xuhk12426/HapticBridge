package dev.hapticbridge.mobile;

import java.nio.ByteBuffer;

public final class HidProbeTranscriptTests {
    public static void main(String[] args) {
        ByteBuffer descriptors = ByteBuffer.allocate(54);
        addInterface(descriptors, 0, 0, 146);
        addInterface(descriptors, 1, 1, 20);
        addInterface(descriptors, 1, 0, 462);
        byte[] raw = descriptors.array();
        if (HidProbeTranscript.descriptorLength(raw, 0) != 146 ||
                HidProbeTranscript.descriptorLength(raw, 1) != 462 ||
                HidProbeTranscript.descriptorLength(raw, 2) != 0 ||
                HidProbeTranscript.descriptorLength(java.util.Arrays.copyOf(raw, 53), 1) != 0)
            throw new AssertionError("Unexpected descriptor lookup.");
        if (!"0080ff".equals(HidProbeTranscript.hex(new byte[]{0, (byte)128, (byte)255, 0}, 3)))
            throw new AssertionError("Capture must retain every received byte, including leading zeroes.");
        System.out.println("USB input probe transcript tests passed.");
    }

    private static void addInterface(ByteBuffer raw, int number, int alternate, int length) {
        raw.put(new byte[]{9, 4, (byte)number, (byte)alternate, 1, 3, 0, 0, 0});
        raw.put(new byte[]{9, 0x21, 0x11, 1, 0, 1, 0x22, (byte)length, (byte)(length >> 8)});
    }
}
