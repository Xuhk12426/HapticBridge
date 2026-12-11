package dev.kishilab.diagnostics;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;

final class LabPcmFixtures {
    private LabPcmFixtures() { }

    static String hex(byte[] bytes, int count) {
        StringBuilder result = new StringBuilder(count * 2);
        for (int i = 0; i < count; i++) {
            result.append(Character.forDigit((bytes[i] & 255) >>> 4, 16));
            result.append(Character.forDigit(bytes[i] & 15, 16));
        }
        return result.toString();
    }

    private static double sine(int sample, int hz) {
        return Math.sin(2 * Math.PI * hz * sample / PcmClip.RATE);
    }

    static short[] timing() {
        short[] samples = new short[9600 * 2];
        for (int i = 1200; i < 6000; i++) {
            double edge = Math.min(1, Math.min(i - 1200, 5999 - i) / 180.0);
            samples[2 * i] = (short) (8400 * edge * sine(i, 240));
        }
        return samples;
    }

    static short[] sustained() { return TestSignals.sustained(true, true); }

    // Write the same independently shaped stereo input exercised through the app's WAV parser.
    public static void main(String[] args) throws Exception {
        short[] samples = new short[PcmClip.RATE * 3 * 2];
        for (int i = 0; i < samples.length / 2; i++) {
            int section = i / PcmClip.RATE;
            int position = i % PcmClip.RATE;
            int width = section == 0 ? 2700 : section == 1 ? 1600 : 6300;
            int cell = section == 0 ? 3900 : section == 1 ? 2600 : 8000;
            int elapsed = position % cell;
            if (elapsed >= width) continue;
            double edge = Math.min(1, Math.min(elapsed, width - 1 - elapsed) / 160.0);
            if (section != 1) samples[i * 2] =
                    (short) (edge * (7400 * sine(i, 240) + 400 * sine(i, 180)));
            if (section != 0) samples[i * 2 + 1] =
                    (short) (edge * (7300 * sine(i, 225) + 450 * sine(i, 320)));
        }
        int bytes = samples.length * 2;
        ByteBuffer wav = ByteBuffer.allocate(44 + bytes).order(ByteOrder.LITTLE_ENDIAN);
        wav.put("RIFF".getBytes(StandardCharsets.US_ASCII)).putInt(bytes + 36)
                .put("WAVEfmt ".getBytes(StandardCharsets.US_ASCII)).putInt(16)
                .putShort((short) 1).putShort((short) 2).putInt(PcmClip.RATE).putInt(PcmClip.RATE * 4)
                .putShort((short) 4).putShort((short) 16)
                .put("data".getBytes(StandardCharsets.US_ASCII)).putInt(bytes);
        for (short sample : samples) wav.putShort(sample);
        Files.write(Paths.get(args[0]), wav.array());
    }
}
