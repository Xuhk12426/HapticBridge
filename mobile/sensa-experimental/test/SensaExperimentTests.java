package dev.kishilab.diagnostics;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;

public final class SensaExperimentTests {
    private static final int SLOT = SensaSpectralRenderer.SLOT_PAIRS, RATE = SensaSpectralRenderer.RATE;
    private static final int[] LEFT = {12, 42, 96}, RIGHT = {18, 61, 116};
    private static final double[] AMPLITUDES = {.32, .22, .14};
    private static final double[] PHASES = {.4, .8, -.5};
    private static final String VENDOR_BODY =
            "153c49e24f12789be8df46fa37d1ffabfd5feaff56f9802fffffffffffffdf46fa37d1be8e7803c01e00f01fcc0900";

    public static void main(String[] args) {
        reports();
        rawPcm();
        scheduling();
        attacks();
        reconstruction();
        movingSweepAndTiming();
        resampling();
        performance();
        System.out.println("Offline Sensa HD experiment tests passed.");
    }

    private static void reports() {
        byte[] report = new byte[64];
        SensaExtendedReport.Frame frame = new SensaExtendedReport.Frame(10);
        fill(frame.grips[0], new int[]{15, 31, 63}, new int[]{9, 35, 85}, 31, 1);
        fill(frame.grips[1], new int[]{63, 31, 15}, new int[]{127, 35, 0}, 63, 9);
        int length = SensaExtendedReport.encode(frame, report);
        check(length == 52, "Vendor three-band, one-transient body length");
        check(SensaLab.hex(Arrays.copyOf(report, length)).equals("023300010e" + VENDOR_BODY),
                "Bit-exact Interhaptics ARM64 vendor fixture");
        vendorFixture(new int[]{6, 12, 18}, new int[]{3, 24, 54}, 31, 1,
                new int[]{12, 6, 25}, new int[]{8, 30, 72}, 63, 9,
                "151818c0c6063039860c3061830c526c93649b24daf98029820c10608304463c31e18f0c7acc86643321991fcc0900");
        vendorFixture(new int[]{63, 63, 63}, new int[]{127, 127, 127}, 31, 1,
                new int[]{0, 0, 0}, new int[]{0, 0, 0}, 63, 9,
                "15fffffffffffffffffffffffffffffffffffffffef98028000000000000400000000000020000000000001fcc0900");
        length = SensaExtendedReport.encode(frame, report);
        check(SensaExtendedReport.decode(Arrays.copyOf(report, length)).grips[1].transients[0].offset == 9,
                "Decode vendor fixture");
        for (int side = 0; side < 2; side++) {
            SensaExtendedReport.Grip grip = frame.grips[side];
            grip.transientCount++;
            grip.transients[0].offset = 0;
            grip.transients[1].amplitude = side == 0 ? 63 : 10;
            grip.transients[1].frequency = side == 0 ? 0 : 127;
            grip.transients[1].offset = 9;
            grip.bands[1].amplitudes[3] = side + 25;
            grip.bands[1].frequencies[3] = side + 110;
        }
        length = SensaExtendedReport.encode(frame, report);
        check(length == 57, "409 packed body bits for both full grips");
        SensaExtendedReport.Frame decoded = SensaExtendedReport.decode(report);
        check(decoded.duration == 10 && decoded.grips[0].transientCount == 2 && decoded.grips[1].transientCount == 2,
                "Experimental second transient on each grip");
        check(decoded.grips[0].transients[1].amplitude == 63 && decoded.grips[1].transients[1].frequency == 127 &&
                decoded.grips[1].bands[1].amplitudes[3] == 26 && decoded.grips[1].bands[1].frequencies[3] == 111,
                "Independent points and transients survive round trip");
        byte[] reencoded = new byte[64];
        check(SensaExtendedReport.encode(decoded, reencoded) == length && Arrays.equals(report, reencoded),
                "Full report round trip");
        byte[] echo = report.clone();
        echo[0] = 1;
        check(SensaExtendedReport.acknowledges(report, echo) &&
                SensaExtendedReport.acknowledges(report, Arrays.copyOf(echo, length)), "Short or padded echo");
        echo[10] ^= 4;
        check(!SensaExtendedReport.acknowledges(report, echo), "Stale or altered full frame echo");
        final int truncated = length - 1;
        reject(() -> SensaExtendedReport.decode(Arrays.copyOf(report, truncated)), "Length exceeds bytes");
        report[63] = 1;
        reject(() -> SensaExtendedReport.decode(report), "Unexpected padding");
        frame.grips[1].transients[1].offset = 10;
        reject(() -> SensaExtendedReport.encode(frame, report), "Offset outside frame");
        frame.grips[1].transients[1].offset = 0;
        reject(() -> SensaExtendedReport.encode(frame, report), "Duplicate offset");

        int[] rails = {63, 63, 63, 63, 63, 63, 63, 63};
        byte[] baseline = new byte[SensaHdProtocol.REPORT_BYTES];
        SensaHdProtocol.encode(baseline, rails, new int[]{10, 35});
        SensaExtendedReport.Frame small = SensaExtendedReport.decode(baseline);
        check(small.duration == 30 && small.grips[0].bandCount == 1 && small.grips[1].transientCount == 0,
                "Baseline flag interpretation");
        length = SensaExtendedReport.encode(small, report);
        check(Arrays.equals(baseline, Arrays.copyOf(report, length)), "Baseline packet remains byte-exact");

        small.duration = 40;
        small.grips[0].bands[0].amplitudes[0] = 16;
        small.grips[0].bands[0].amplitudes[1] = 32;
        small.grips[0].bands[0].amplitudes[2] = 47;
        small.grips[0].bands[0].amplitudes[3] = 63;
        Arrays.fill(small.grips[0].bands[0].frequencies, 24);
        Arrays.fill(small.grips[1].bands[0].amplitudes, 0);
        Arrays.fill(small.grips[1].bands[0].frequencies, 58);
        length = SensaExtendedReport.encode(small, report);
        check(length == 20 && SensaLab.hex(Arrays.copyOf(report, length))
                .equals("021300010e5140c4062f31f98203a01d00e80740"), "OpenNOW 10 ms one-band reference");
    }

    private static void vendorFixture(int[] a, int[] f, int eventA, int offsetA,
            int[] b, int[] g, int eventB, int offsetB, String body) {
        SensaExtendedReport.Frame frame = new SensaExtendedReport.Frame(10);
        fill(frame.grips[0], a, f, eventA, offsetA);
        fill(frame.grips[1], b, g, eventB, offsetB);
        byte[] report = new byte[64];
        int length = SensaExtendedReport.encode(frame, report);
        check(SensaLab.hex(Arrays.copyOfRange(report, 5, length)).equals(body), "Additional vendor fixture");
    }

    private static void fill(SensaExtendedReport.Grip grip, int[] amplitudes, int[] frequencies,
            int transientAmplitude, int offset) {
        grip.bandCount = 3;
        for (int i = 0; i < grip.bandCount; i++) {
            Arrays.fill(grip.bands[i].amplitudes, amplitudes[i]);
            Arrays.fill(grip.bands[i].frequencies, frequencies[i]);
        }
        grip.transientCount = 1;
        grip.transients[0].amplitude = transientAmplitude;
        grip.transients[0].frequency = 24;
        grip.transients[0].offset = offset;
    }

    private static void rawPcm() {
        short[] pcm = new short[24];
        pcm[0] = Short.MIN_VALUE;
        pcm[1] = Short.MAX_VALUE;
        pcm[4] = 0x1234;
        byte[] packet = new byte[64];
        SensaLegacyPcm.encode(pcm, packet);
        check(SensaLab.hex(packet).equals("55aa000000000030fe790080ff7f000000003412000000000000000000000000" +
                "0000000000000000000000000000000000000000000000000000910000000000"),
                "Historical PCM header, signed interleave and XOR location");
        check(Arrays.equals(pcm, SensaLegacyPcm.decode(packet)), "Bit-exact PCM rails and interleave");
        packet[10] ^= 1;
        reject(() -> SensaLegacyPcm.decode(packet), "Changed PCM data fails XOR");
        packet[10] ^= 1;
        packet[62] = packet[58];
        packet[58] = 0;
        reject(() -> SensaLegacyPcm.decode(packet), "HyperSense checksum position is distinct");
        List<byte[]> reports = new ArrayList<>();
        SensaLegacyPcm.Packetizer packetizer = new SensaLegacyPcm.Packetizer(bytes -> reports.add(bytes.clone()));
        for (int i = 0; i < 13; i++) packetizer.put((short)0, (short)(i + 1));
        packetizer.finish();
        packetizer.finish();
        check(reports.size() == 2 && SensaLegacyPcm.decode(reports.get(1))[1] == 13 &&
                SensaLegacyPcm.decode(reports.get(1))[3] == 0, "Bounded PCM aggregation and silent tail");
    }

    private static void scheduling() {
        for (int interval : new int[]{3, 10}) {
            long period = interval * 1_000_000L;
            SensaExperimentSchedule clock = new SensaExperimentSchedule(interval, 0);
            check(clock.take(period - 1) == -1 && clock.take(period) == 0, "First slot waits for samples");
            check(clock.take(2 * period) == 1, "Nominal cadence");
            check(clock.take(5 * period) == 4 && clock.skipped() == 2, "Late poll selects current slot");
            check(clock.take(5 * period) == -1 && clock.take(6 * period) == 5, "No catch-up burst");
            check(clock.take(8 * period - 1) == 6 && clock.nextNs() > 8 * period, "Short recovery interval is bounded");
        }
    }

    private static void attacks() {
        SensaSpectralRenderer renderer = new SensaSpectralRenderer();
        SensaExtendedReport.Frame frame = new SensaExtendedReport.Frame(10);
        short[] pcm = new short[SLOT * 2];
        renderer.render(pcm, frame);
        check(frame.grips[0].bandCount == 0 && frame.grips[1].transientCount == 0, "Exact silence");
        pcm[2 * 4] = Short.MIN_VALUE;
        pcm[2 * 28] = 16384;
        pcm[2 * 12 + 1] = Short.MAX_VALUE;
        pcm[2 * 39 + 1] = -24576;
        renderer.render(pcm, frame);
        SensaExtendedReport.Grip left = frame.grips[0], right = frame.grips[1];
        check(left.transientCount == 2 && right.transientCount == 2, "Two peaks on each grip");
        check(left.transients[0].offset == 1 && left.transients[1].offset == 7 &&
                right.transients[0].offset == 3 && right.transients[1].offset == 9, "Sorted impact offsets and slot boundary");
        check(left.transients[0].amplitude == 63 && left.transients[1].amplitude == 32 &&
                right.transients[0].amplitude == 63 && right.transients[1].amplitude == 47, "Peak strength stays full range");
        check(left.bandCount == 0 && right.bandCount == 0, "Impulses do not also drive the sustained bands");
        Arrays.fill(pcm, (short)0);
        renderer.render(pcm, frame);
        check(left.transientCount == 0 && right.transientCount == 0, "No replay of prior impacts");

        renderer.reset();
        for (int slot = 0; slot < 8; slot++) {
            synth(pcm, slot * SLOT, LEFT, null, 0);
            if (slot == 7) pcm[2 * 12] = (short)(pcm[2 * 12] + 8192);
            renderer.render(pcm, frame);
        }
        check(left.transientCount == 1 && left.transients[0].offset == 3 &&
                Math.abs(left.transients[0].amplitude - 16) <= 1 && left.bandCount == 3, "Attack over a three-tone texture");
        check(right.transientCount == 0 && right.bandCount == 0, "Right grip stays silent");
        short[] baseline = new short[SensaHdRenderer.PAIRS * 2];
        baseline[8] = Short.MIN_VALUE;
        int[] amplitudes = new int[8];
        new SensaHdRenderer().render(baseline, amplitudes, new int[2]);
        System.out.printf(Locale.ROOT, "Full-scale isolated impact: baseline %d/63 over 7.5 ms, candidate 63/63 at the event%n",
                amplitudes[0]);
    }

    private static void reconstruction() {
        SensaSpectralRenderer renderer = new SensaSpectralRenderer();
        SensaExtendedReport.Frame frame = new SensaExtendedReport.Frame(10);
        SensaHdRenderer baseline = new SensaHdRenderer();
        int[] amplitudes = new int[8], bins = new int[2];
        short[] pcm = new short[SLOT * 2], reference = new short[SensaHdRenderer.PAIRS * 2];
        double inputEnergy = 0, extendedError = 0, baselineError = 0, carrierError = 0;
        int matches = 0, matchesTested = 0;
        for (int slot = 0; slot < 90; slot++) {
            int at = slot * SLOT;
            synth(pcm, at, LEFT, RIGHT, 0);
            renderer.render(pcm, frame);
            if (slot < 6) continue; // A full historical window is available for steady reconstruction.
            check(frame.grips[0].transientCount == 0 && frame.grips[1].transientCount == 0, "No stationary false impacts");
            if (slot % 3 == 0) {
                synth(reference, at, LEFT, RIGHT, 0);
                baseline.render(reference, amplitudes, bins);
            }
            for (int side = 0; side < 2; side++) {
                int[] expected = side == 0 ? LEFT : RIGHT;
                SensaExtendedReport.Grip grip = frame.grips[side];
                for (int bin : expected) {
                    int near = nearest(grip, bin);
                    if (near <= 1) matches++;
                    carrierError += near * (370.0 / 127);
                    matchesTested++;
                }
                for (int i = 0; i < SLOT; i++) {
                    int point = i / (SLOT / 4);
                    int baselinePoint = ((slot % 3) * SLOT + i) / SensaHdRenderer.SEGMENT;
                    double old = amplitudes[4 * side + baselinePoint] / 63.0 *
                            phaseAligned(bins[side], expected, at + i, at + SLOT / 2);
                    double next = 0;
                    for (int b = 0; b < grip.bandCount; b++) {
                        SensaExtendedReport.Band band = grip.bands[b];
                        next += band.amplitudes[point] / 63.0 *
                                phaseAligned(band.frequencies[point], expected, at + i, at + SLOT / 2);
                    }
                    double input = pcm[2 * i + side] / 32768.0;
                    inputEnergy += input * input;
                    extendedError += (input - next) * (input - next);
                    baselineError += (input - old) * (input - old);
                }
            }
        }
        double next = Math.sqrt(extendedError / inputEnergy), old = Math.sqrt(baselineError / inputEnergy);
        check(matches == matchesTested && next < old && next < .06, "Recover all six known carriers and their strengths");
        System.out.printf(Locale.ROOT,
                "Three-tone stereo: %d/%d carriers within one index, MAE %.3f Hz, ideal phase-aligned NRMSE candidate %.3f vs baseline %.3f%n",
                matches, matchesTested, carrierError / matchesTested, next, old);

        renderer.reset();
        int offGridMatches = 0, offGridCases = 0;
        for (int slot = 0; slot < 30; slot++) {
            synth(pcm, slot * SLOT, LEFT, RIGHT, .9);
            renderer.render(pcm, frame);
            if (slot < 6) continue;
            for (int side = 0; side < 2; side++) {
                for (int bin : side == 0 ? LEFT : RIGHT) {
                    if (nearest(frame.grips[side], bin) <= 1) offGridMatches++;
                    offGridCases++;
                }
            }
        }
        check(offGridMatches == offGridCases, "Joint fit preserves off-grid carriers");
        System.out.printf(Locale.ROOT, "Off-grid stereo mix: %d/%d carriers within one index%n",
                offGridMatches, offGridCases);

        double sweepError = 0, baselineSweepError = 0;
        int sweepCases = 0;
        for (int hz = 34; hz <= 398; hz += 7) {
            renderer.reset();
            for (int slot = 0; slot < 6; slot++) {
                sine(pcm, slot * SLOT, hz, 0, .6);
                renderer.render(pcm, frame);
            }
            sine(reference, 0, hz, 0, .6);
            baseline.render(reference, amplitudes, bins);
            check(frame.grips[0].bandCount > 0, "Sweep carrier found");
            sweepError += Math.abs(SensaSpectralRenderer.hertz(frame.grips[0].bands[0].frequencies[0]) - hz);
            baselineSweepError += Math.abs(SensaHdRenderer.hertz(bins[0]) - hz);
            sweepCases++;
        }
        check(sweepError / sweepCases < 2, "Off-grid frequency preservation");
        System.out.printf(Locale.ROOT, "Steady off-grid sweep (%d cases) MAE %.3f Hz candidate vs %.3f Hz baseline%n",
                sweepCases, sweepError / sweepCases, baselineSweepError / sweepCases);
    }

    private static void movingSweepAndTiming() {
        SensaSpectralRenderer renderer = new SensaSpectralRenderer();
        SensaExtendedReport.Frame frame = new SensaExtendedReport.Frame(10);
        short[] pcm = new short[SLOT * 2];
        double frequencyError = 0, baselineError = 0;
        int checked = 0;
        short[] reference = new short[2 * SensaHdRenderer.PAIRS];
        SensaHdRenderer baseline = new SensaHdRenderer();
        int[] oldBands = new int[8], oldFrequency = new int[2];
        final int totalSlots = 60;
        final double slope = 300 / (totalSlots * .01);
        for (int slot = 0; slot < totalSlots; slot++) {
            for (int i = 0; i < SLOT; i++) {
                pcm[2 * i] = chirp(slot * SLOT + i, slope);
            }
            renderer.render(pcm, frame);
            if (slot < 4) continue;
            if (slot % 3 == 0 || slot == 4) {
                int start = slot / 3 * SensaHdRenderer.PAIRS;
                for (int i = 0; i < reference.length / 2; i++) reference[2 * i] = chirp(start + i, slope);
                baseline.render(reference, oldBands, oldFrequency);
            }
            double target = 60 + slope * (slot + .5) * .01;
            frequencyError += Math.abs(hz(frame.grips[0].bands[0].frequencies[0]) - target);
            baselineError += Math.abs(hz(oldFrequency[0]) - target);
            checked++;
        }
        double impactTimeError = 0, impactPeakError = 0, maxTimeError = 0;
        for (int at = 0; at < SLOT; at++) {
            renderer.reset();
            Arrays.fill(pcm, (short)0);
            pcm[2 * at] = Short.MIN_VALUE;
            renderer.render(pcm, frame);
            check(frame.grips[0].transientCount == 1, "Detect an impact at every slot position");
            SensaExtendedReport.Transient event = frame.grips[0].transients[0];
            double error = Math.abs(event.offset - at * 1000.0 / RATE);
            impactTimeError += error;
            maxTimeError = Math.max(error, maxTimeError);
            impactPeakError += 63 - event.amplitude;
        }
        check(maxTimeError <= .75 && impactPeakError == 0, "Reported impulse timing and magnitude");
        check(frequencyError / checked < 6, "Recent-weighted fitting tracks the moving sweep");
        System.out.printf(Locale.ROOT,
                "500 Hz/s moving sweep MAE %.3f Hz candidate vs %.3f Hz baseline%n",
                frequencyError / checked, baselineError / checked);
        System.out.printf(Locale.ROOT, "Impulse offset mean %.3f ms, max %.3f ms; peak MAE %.3f/63%n",
                impactTimeError / SLOT, maxTimeError, impactPeakError / SLOT);
    }

    private static short chirp(int pair, double slope) {
        double time = pair / (double)RATE;
        return (short)Math.round(19000 * Math.sin(2 * Math.PI * time * (60 + slope * time / 2)));
    }

    private static int nearest(SensaExtendedReport.Grip grip, int bin) {
        int distance = 128;
        for (int i = 0; i < grip.bandCount; i++) distance = Math.min(distance, Math.abs(grip.bands[i].frequencies[0] - bin));
        return distance;
    }

    private static double phaseAligned(int bin, int[] expected, int index, int center) {
        int closest = 0;
        for (int i = 1; i < expected.length; i++)
            if (Math.abs(bin - expected[i]) < Math.abs(bin - expected[closest])) closest = i;
        return Math.sin(PHASES[closest] + 2 * Math.PI / RATE * (hz(expected[closest]) * center + hz(bin) * (index - center)));
    }

    private static void resampling() {
        short[] src = new short[6000];
        double frequency = 380;
        for (int i = 0; i < src.length / 2; i++) src[i * 2] = tone(i, 3000, frequency, .8);
        List<Short> result = resample(src, 3000);
        check(result.size() == 8000, "Exact 3:4 output length");
        double sinc = 0, linear = 0, reference = 0;
        for (int i = 32; i < result.size() / 2 - 32; i++) {
            double input = tone(i, 4000, frequency, .8);
            double p = i * .75;
            int at = (int)p;
            double line = src[at * 2] * (1 - (p - at)) + src[(at + 1) * 2] * (p - at);
            sinc += Math.pow(input - result.get(i * 2), 2);
            linear += Math.pow(input - line, 2);
            reference += input * input;
            check(result.get(i * 2 + 1) == 0, "No interpolation across grips");
        }
        check(sinc < linear / 100 && Math.sqrt(sinc / reference) < .001, "Bandlimited resampling improves 380 Hz reconstruction");
        System.out.printf(Locale.ROOT, "380 Hz raw 3→4 kHz NRMSE %.6f sinc vs %.6f stereo linear%n",
                Math.sqrt(sinc / reference), Math.sqrt(linear / reference));
        short[] rails = {Short.MIN_VALUE, Short.MAX_VALUE, Short.MIN_VALUE, Short.MAX_VALUE, Short.MIN_VALUE, Short.MAX_VALUE};
        result = resample(rails, 3000);
        check(result.size() == 8, "Finite ceil of 3:4 conversion");
        for (int i = 0; i < result.size(); i++) check(result.get(i) == rails[i % 2], "DC unity and independent rails");
        result = resample(rails, 4000);
        for (int i = 0; i < rails.length; i++) check(result.get(i) == rails[i], "4 kHz direct path preserves samples");
    }

    private static List<Short> resample(short[] pcm, int rate) {
        List<Short> result = new ArrayList<>();
        SensaPcmResampler resampler = new SensaPcmResampler(rate, (left, right) -> {
            result.add(left);
            result.add(right);
        });
        for (int i = 0; i < pcm.length; i += 2) resampler.push(pcm[i], pcm[i + 1]);
        resampler.finish();
        resampler.finish();
        return result;
    }

    private static void performance() {
        SensaSpectralRenderer renderer = new SensaSpectralRenderer();
        SensaExtendedReport.Frame frame = new SensaExtendedReport.Frame(10);
        byte[] report = new byte[64];
        short[] pcm = new short[SLOT * 2];
        long[] timings = new long[1000];
        for (int i = 0; i < timings.length * 2; i++) {
            synth(pcm, i * SLOT, LEFT, RIGHT, 0);
            long started = System.nanoTime();
            renderer.render(pcm, frame);
            SensaExtendedReport.encode(frame, report);
            if (i >= timings.length) timings[i - timings.length] = System.nanoTime() - started;
        }
        Arrays.sort(timings);
        System.out.printf(Locale.ROOT, "Stereo 3-band render + pack p50 %.1f μs / p95 %.1f μs (10 ms slots)%n",
                timings[timings.length / 2] / 1000.0, timings[timings.length * 95 / 100] / 1000.0);
    }

    private static void synth(short[] pcm, int start, int[] left, int[] right, double detune) {
        for (int i = 0; i < pcm.length / 2; i++) {
            pcm[i * 2] = renderSample(start + i, left, detune);
            pcm[i * 2 + 1] = renderSample(start + i, right, detune);
        }
    }

    private static short renderSample(int index, int[] bins, double detune) {
        if (bins == null) return 0;
        double value = 0;
        for (int b = 0; b < bins.length; b++)
            value += AMPLITUDES[b] * Math.sin(2 * Math.PI * (hz(bins[b]) + detune) * index / RATE + PHASES[b]);
        return (short)Math.round(value * 32767);
    }

    private static void sine(short[] pcm, int start, int hz, int side, double amplitude) {
        Arrays.fill(pcm, (short)0);
        for (int i = 0; i < pcm.length / 2; i++) pcm[2 * i + side] = tone(start + i, RATE, hz, amplitude);
    }

    private static short tone(int pair, int rate, double hz, double amplitude) {
        return (short)Math.round(32767 * amplitude * Math.sin(2 * Math.PI * hz * pair / rate + .47));
    }

    private static double hz(int bin) { return SensaSpectralRenderer.hertz(bin); }

    private static void reject(Runnable action, String reason) {
        try {
            action.run();
        } catch (IllegalArgumentException expected) {
            return;
        }
        throw new AssertionError(reason);
    }

    private static void check(boolean valid, String reason) {
        if (!valid) throw new AssertionError(reason);
    }
}
