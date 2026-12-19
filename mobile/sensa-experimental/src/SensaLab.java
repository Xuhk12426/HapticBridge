package dev.kishilab.diagnostics;

import java.io.BufferedWriter;
import java.io.IOException;
import java.io.InputStream;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardOpenOption;
import java.util.Arrays;

/** Exports timestamped offline records or validates one captured report. Never opens a USB device. */
public final class SensaLab {
    private SensaLab() { }

    public static void main(String[] args) throws IOException {
        if (args.length == 2 && "inspect-stream".equals(args[0])) {
            describe(SensaExtendedReport.decode(parseHex(args[1])));
            return;
        }
        if (args.length == 2 && "inspect-pcm".equals(args[0])) {
            System.out.println(Arrays.toString(SensaLegacyPcm.decode(parseHex(args[1]))));
            return;
        }
        if (args.length == 3 && "inspect-echo".equals(args[0])) {
            byte[] report = parseHex(args[1]), reply = parseHex(args[2]);
            SensaExtendedReport.decode(report);
            if (!SensaExtendedReport.acknowledges(report, reply))
                throw new IllegalArgumentException("The reply does not echo the stream report.");
            System.out.println("Stream body echoed");
            return;
        }
        if (args.length != 3) {
            throw new IllegalArgumentException("Use MODE input output.tsv or inspect-stream/inspect-pcm HEX. " +
                    "Modes: baseline, sdk10, opennow10, pcm, pcm3k (raw signed stereo LE).");
        }

        Path input = Paths.get(args[1]), output = Paths.get(args[2]);
        String mode = args[0];
        if ("pcm3k".equals(mode)) {
            exportRaw3k(input, output);
            return;
        }
        int duration;
        if ("sdk10".equals(mode)) duration = SensaExtendedReport.SDK_DURATION_10_MS;
        else if ("opennow10".equals(mode)) duration = SensaExtendedReport.OPENNOW_DURATION_10_MS;
        else if ("baseline".equals(mode) || "pcm".equals(mode)) duration = 0;
        else throw new IllegalArgumentException("Unknown export mode.");
        LocalHapticSource source;
        try (InputStream stream = Files.newInputStream(input)) {
            source = LocalHapticSource.read(stream);
        }
        short[] pcm = FirmwareNativePreview.render(source, 100);
        try (BufferedWriter writer = Files.newBufferedWriter(output, StandardOpenOption.CREATE_NEW)) {
            if ("baseline".equals(mode)) exportBaseline(pcm, writer);
            else if ("pcm".equals(mode)) exportPcm(pcm, writer);
            else exportExtended(pcm, duration, writer);
        }
    }

    private static void exportExtended(short[] pcm, int duration, BufferedWriter writer) {
        SensaSpectralRenderer renderer = new SensaSpectralRenderer();
        SensaExtendedReport.Frame frame = new SensaExtendedReport.Frame(duration);
        short[] block = new short[SensaSpectralRenderer.SLOT_PAIRS * 2];
        byte[] report = new byte[SensaExtendedReport.USB_REPORT_BYTES];
        RecordWriter records = new RecordWriter(writer, SensaSpectralRenderer.SLOT_MS);
        for (int at = 0; at < pcm.length; at += block.length) {
            copyBlock(pcm, block, at);
            renderer.render(block, frame);
            SensaExtendedReport.encode(frame, report);
            records.put(report);
        }
    }

    private static void exportBaseline(short[] pcm, BufferedWriter writer) {
        short[] block = new short[2 * SensaHdRenderer.PAIRS];
        byte[] report = new byte[SensaHdProtocol.REPORT_BYTES];
        int[] amplitudes = new int[8], frequencies = new int[2];
        SensaHdRenderer renderer = new SensaHdRenderer();
        for (int at = 0; at < pcm.length; at += block.length) {
            copyBlock(pcm, block, at);
            renderer.render(block, amplitudes, frequencies);
            SensaHdProtocol.encode(report, amplitudes, frequencies);
            writeRecord(writer, (at / block.length + 1L) * SensaHdRenderer.FRAME_MS * 1_000_000L, report);
        }
    }

    private static void exportPcm(short[] pcm, BufferedWriter writer) {
        SensaLegacyPcm.Packetizer packets = new SensaLegacyPcm.Packetizer(new RecordWriter(writer, 3));
        for (int i = 0; i < pcm.length; i += 2) packets.put(pcm[i], pcm[i + 1]);
        packets.finish();
    }

    private static void exportRaw3k(Path input, Path output) throws IOException {
        long bytes = Files.size(input);
        if (bytes == 0 || bytes % 4 != 0 || bytes > 3000 * 4 * 8)
            throw new IOException("Use a complete raw 3 kHz stereo PCM16-LE clip of up to eight seconds.");
        byte[] data = Files.readAllBytes(input);
        try (BufferedWriter writer = Files.newBufferedWriter(output, StandardOpenOption.CREATE_NEW)) {
            SensaLegacyPcm.Packetizer packets = new SensaLegacyPcm.Packetizer(new RecordWriter(writer, 3));
            SensaPcmResampler resampler = new SensaPcmResampler(3000, packets);
            for (int at = 0; at < data.length; at += 4)
                resampler.push(sample(data, at), sample(data, at + 2));
            resampler.finish();
            packets.finish();
        }
    }

    private static short sample(byte[] data, int at) {
        return (short)((data[at] & 255) | (data[at + 1] << 8));
    }

    private static void copyBlock(short[] source, short[] block, int at) {
        Arrays.fill(block, (short)0);
        System.arraycopy(source, at, block, 0, Math.min(block.length, source.length - at));
    }

    private static void describe(SensaExtendedReport.Frame frame) {
        System.out.println("Duration field " + frame.duration);
        for (int side = 0; side < frame.grips.length; side++) {
            SensaExtendedReport.Grip grip = frame.grips[side];
            System.out.println(side == 0 ? "Left" : "Right");
            for (int b = 0; b < grip.bandCount; b++) {
                SensaExtendedReport.Band band = grip.bands[b];
                System.out.println("  Band " + Arrays.toString(band.amplitudes) + " " + Arrays.toString(band.frequencies));
            }
            for (int t = 0; t < grip.transientCount; t++) {
                SensaExtendedReport.Transient event = grip.transients[t];
                System.out.println("  Transient amplitude=" + event.amplitude + " carrier=" + event.frequency +
                        " offset=" + event.offset);
            }
        }
    }

    private static final class RecordWriter implements SensaLegacyPcm.PacketSink {
        final BufferedWriter writer;
        final SensaExperimentSchedule schedule;

        RecordWriter(BufferedWriter writer, int slots) {
            this.writer = writer;
            schedule = new SensaExperimentSchedule(slots, 0);
        }

        @Override public void put(byte[] report) {
            long now = schedule.nextNs();
            schedule.take(now);
            writeRecord(writer, now, report);
        }
    }

    private static void writeRecord(BufferedWriter writer, long now, byte[] report) {
        try {
            writer.write(Long.toString(now));
            writer.write('\t');
            writer.write(hex(report));
            writer.newLine();
        } catch (IOException error) {
            throw new UncheckedIOException(error);
        }
    }

    static byte[] parseHex(String hex) {
        if ((hex.length() & 1) != 0) throw new IllegalArgumentException("Expected complete hex bytes.");
        byte[] bytes = new byte[hex.length() / 2];
        for (int i = 0; i < bytes.length; i++) {
            int hi = Character.digit(hex.charAt(i * 2), 16), lo = Character.digit(hex.charAt(i * 2 + 1), 16);
            if (hi < 0 || lo < 0) throw new IllegalArgumentException("Invalid hex byte.");
            bytes[i] = (byte)(hi * 16 + lo);
        }
        return bytes;
    }

    static String hex(byte[] bytes) {
        final String digits = "0123456789abcdef";
        StringBuilder result = new StringBuilder(bytes.length * 2);
        for (byte b : bytes) result.append(digits.charAt((b & 255) >>> 4)).append(digits.charAt(b & 15));
        return result.toString();
    }
}
