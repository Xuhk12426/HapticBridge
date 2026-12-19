package dev.kishilab.diagnostics;

import java.util.Arrays;

public final class ProtocolTests {
    public static void main(String[] args) throws java.io.IOException {
        byte[] quiet = HyperSenseProtocol.silentFrame();
        check(quiet.length == 64, "frame size");
        check("55aa000000000030fe79".equals(LabPcmFixtures.hex(quiet, 10)), "header");
        check((quiet[62] & 255) == 0xb7, "silent checksum");
        for (int i = 10; i < 62; i++) check(quiet[i] == 0, "silent payload");
        check(quiet[63] == 0, "trailer");

        byte[] frame = new byte[64];
        Arrays.fill(frame, (byte) 0x7f);
        short[] input = {Short.MAX_VALUE, Short.MIN_VALUE, 0x1234, -1};
        HyperSenseProtocol.encodeFirmwareNative(frame, input, 0);
        check(sample(frame, 0) == 32767 && sample(frame, 1) == -32768, "signed rails");
        check(sample(frame, 2) == 0x1234 && sample(frame, 3) == -1, "signed little-endian stereo");
        for (int i = 18; i < 62; i++) check(frame[i] == 0, "unused bytes cleared");
        check(frame[63] == 0 && (frame[62] & 255) == crc8(frame, 2, 62), "waveform CRC and trailer");
        HyperSenseProtocol.encodeFirmwareNative(frame, input, input.length);
        check(Arrays.equals(quiet, frame), "frame reuse and tail silence");

        byte[][] reports = HyperSenseProtocol.startupReports();
        int[] checksums = {0x2d, 0x80, 0x88, 0x87, 0x86, 0x87};
        int[] classes = {0x08, 0x05, 0x00, 0x0c, 0x0c, 0x0c};
        int[] commands = {0x06, 0x84, 0x8a, 0x8a, 0x8b, 0x8a};
        check(reports.length == checksums.length, "six reports");
        for (int i = 0; i < reports.length; i++) {
            check(reports[i].length == 90 && reports[i][63] == 0 && reports[i][89] == 0, "report format");
            check((reports[i][6] & 255) == classes[i] && (reports[i][7] & 255) == commands[i], "report order");
            check((reports[i][88] & 255) == checksums[i], "report checksum");
        }
        check(reports[0][9] == 0x21 && reports[0][5] == 2 && reports[1][5] == 1, "report arguments");

        checkCortexConfiguration(reports[0]);

        short[] a = HyperSenseProtocol.cue(true, false);
        short[] b = HyperSenseProtocol.cue(false, true);
        short[] both = HyperSenseProtocol.cue(true, true);
        check(HyperSenseProtocol.frameCount(a) == 300, "nominal cue size");
        check(HyperSenseProtocol.frameCount(input) == 1, "partial frame padded");
        check(HyperSenseProtocol.frameCount(new short[0]) == 0, "empty frame count");
        check(a[0] == 0 && a[a.length - 2] == 0, "cue fades to zero");
        boolean nonzero = false;
        boolean distinct = false;
        for (int i = 0; i < a.length; i += 2) {
            check(a[i + 1] == 0 && b[i] == 0 && a[i] == b[i + 1], "independent cue routing");
            check(Math.abs(both[i]) <= 5000 && Math.abs(both[i + 1]) <= 5000, "cue peak");
            nonzero |= a[i] != 0;
            distinct |= both[i] != both[i + 1];
        }
        check(nonzero && distinct, "separate nonzero signals");
        short[] reference = HyperSenseProtocol.referenceCue(HyperSenseProtocol.ReferenceTrial.BASELINE);
        short[] matched = HyperSenseProtocol.referenceCue(HyperSenseProtocol.ReferenceTrial.RATE_MATCHED);
        short[] primed = HyperSenseProtocol.referenceCue(HyperSenseProtocol.ReferenceTrial.KEEPALIVE);
        short[] settled = HyperSenseProtocol.referenceCue(HyperSenseProtocol.ReferenceTrial.SETTLING);
        short[] higher = HyperSenseProtocol.referenceCue(HyperSenseProtocol.ReferenceTrial.AMPLITUDE);
        short[] matchedA = HyperSenseProtocol.referenceCue(HyperSenseProtocol.ReferenceTrial.CHANNEL_A);
        short[] matchedB = HyperSenseProtocol.referenceCue(HyperSenseProtocol.ReferenceTrial.CHANNEL_B);
        check(HyperSenseProtocol.frameCount(reference) == 600 && reference[0] == 0 &&
                reference[reference.length - 1] == 0, "bounded reference cue");
        for (int i = 0; i < reference.length; i += 2) {
            check(reference[i] == reference[i + 1] && Math.abs(reference[i]) <= 8500, "reference cue routing");
            check(matchedA[i] == matched[i] && matchedA[i + 1] == 0 &&
                    matchedB[i] == 0 && matchedB[i + 1] == matched[i + 1], "matched channel isolation");
        }
        check(Arrays.equals(reference, primed) && Arrays.equals(settled, primed),
                "settling and keepalive leave waveform bytes unchanged");
        check(reference.length == matched.length && reference.length == higher.length, "same frame count across trials");
        check(reference[1000] < -7000 && matched[1000] == 0, "separate synthesis periods");
        check(reference[1088] > 8400 && higher[1088] > 11900, "peak-only variant");
        check(HyperSenseProtocol.ReferenceTrial.KEEPALIVE.keepalives == 6, "bounded keepalive count");
        check(HyperSenseProtocol.ReferenceTrial.KEEPALIVE.warmupMs ==
                HyperSenseProtocol.ReferenceTrial.SETTLING.warmupMs &&
                HyperSenseProtocol.ReferenceTrial.SETTLING.keepalives == 0, "same wait for keepalive comparison");
        checkRejects(new short[1]);
        checkRejects(new short[HyperSenseProtocol.MAX_FRAMES * 24 + 2]);
        System.out.println("HyperSense protocol fixtures passed.");
    }

    private static void checkCortexConfiguration(byte[] legacyVolume) throws java.io.IOException {
        CortexConfiguration config = new CortexConfiguration(CortexConfiguration.Sensitivity.MEDIUM, 33);
        PcmPlayback.Stop stop = new PcmPlayback.Stop();
        java.util.List<byte[]> reports = new java.util.ArrayList<>();
        java.util.List<String> completed = new java.util.ArrayList<>();
        check(config.apply(stop, report -> { reports.add(report); return report.length; },
                (name, full) -> completed.add(name + ":" + full)), "complete configuration");
        check(completed.equals(Arrays.asList("master-volume:true", "startup-report-2:true", "startup-report-3:true",
                "startup-report-4:true", "startup-report-5:true", "startup-report-6:true",
                "sensitivity-selector-1:true", "sensitivity-selector-2:true")), "configuration sequence and transport result reporting");
        check(Arrays.equals(legacyVolume, reports.get(0)), "master volume 33 matches startup report");
        for (int i = 1; i < 6; i++)
            check(Arrays.equals(HyperSenseProtocol.startupReports()[i], reports.get(i)), "legacy startup checks unchanged");
        for (int i = 0; i < 2; i++) {
            byte[] report = reports.get(i + 6);
            String expected = i == 0 ? "0000000000031102000142" : "0000000000031102000242";
            check(report.length == 90 && LabPcmFixtures.hex(report, 11).equals(expected), "grip sensitivity report");
            check((report[88] & 255) == (i == 0 ? 0x53 : 0x50) &&
                    (report[88] & 255) == crc8(report, 2, 88) && report[89] == 0, "grip report checksum");
        }

        completed.clear();
        try {
            config.apply(stop, report -> 89, (name, full) -> completed.add(name + ":" + full));
            throw new AssertionError("Accepted short configuration transfer");
        } catch (CortexConfiguration.TransferFailure expected) {
            check(completed.equals(Arrays.asList("master-volume:false")), "no later writes after failure");
        }

        completed.clear();
        final int[] transfers = {0};
        try {
            config.apply(stop, report -> ++transfers[0] == 7 ? 89 : report.length,
                    (name, full) -> completed.add(name + ":" + full));
            throw new AssertionError("Accepted incomplete sensitivity transfer");
        } catch (CortexConfiguration.TransferFailure expected) {
            check(completed.size() == 7 && completed.get(6).equals("sensitivity-selector-1:false"),
                    "right sensitivity stopped after left transfer failed");
        }

        completed.clear();
        check(!config.apply(stop, report -> { stop.request(0); return report.length; },
                (name, full) -> completed.add(name + ":" + full)), "configuration cancellation");
        check(completed.equals(Arrays.asList("master-volume:true")), "no later writes after cancellation");

        for (CortexConfiguration.Sensitivity sensitivity : CortexConfiguration.Sensitivity.values()) {
            for (int volume : new int[] {0, 100}) {
                reports.clear();
                CortexConfiguration boundary = new CortexConfiguration(sensitivity, volume);
                check(boundary.apply(new PcmPlayback.Stop(), report -> { reports.add(report); return report.length; },
                        (name, full) -> { }), "supported configuration boundary");
                check((reports.get(6)[10] & 255) == sensitivity.value &&
                        (reports.get(7)[10] & 255) == sensitivity.value &&
                        (reports.get(0)[9] & 255) == volume, "configuration value encoding");
            }
        }
        for (int invalid : new int[]{-1, 101}) {
            try {
                new CortexConfiguration(CortexConfiguration.Sensitivity.LOW, invalid);
                throw new AssertionError("Accepted out-of-range master volume");
            } catch (IllegalArgumentException expected) { }
        }
    }

    private static int sample(byte[] frame, int word) {
        int at = 10 + word * 2;
        return (short) ((frame[at] & 255) | frame[at + 1] << 8);
    }

    private static int crc8(byte[] bytes, int from, int until) {
        int crc = 0;
        for (int i = from; i < until; i++) {
            crc ^= bytes[i] & 255;
            for (int bit = 0; bit < 8; bit++) crc = ((crc << 1) ^ ((crc >>> 7) & 1)) & 255;
        }
        return crc;
    }

    private static void checkRejects(short[] stereo) {
        try {
            HyperSenseProtocol.frameCount(stereo);
        } catch (IllegalArgumentException expected) {
            return;
        }
        throw new AssertionError("Accepted malformed or oversize PCM");
    }

    private static void check(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }
}
