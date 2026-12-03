package dev.kishilab.diagnostics;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.security.MessageDigest;
import java.util.Arrays;

public final class PcmTests {
    public static void main(String[] args) throws Exception {
        byte[] wav = Files.readAllBytes(Paths.get(args[0]));
        PcmClip fixture = PcmClip.readWave(new ByteArrayInputStream(wav));
        expect(fixture.samples.length == 72_000 && fixture.outputPeak > 6000, "fixture length and signal");
        expect(fixture.samples[6001] == 0 && fixture.samples[27_000] == 0, "independent WAV regions");
        expect(Math.abs(fixture.samples[1220]) > 0, "active WAV channel");
        expect(fixture.atStrength(100) == fixture, "100% strength preserves the conditioned clip");
        PcmClip halfStrength = fixture.atStrength(50);
        PcmClip muted = fixture.atStrength(0);
        for (int i = 0; i < fixture.samples.length; i++) {
            expect(halfStrength.samples[i] == fixture.samples[i] / 2, "50% attenuates each stereo word");
            expect(muted.samples[i] == 0, "0% is silent");
        }
        reject(Arrays.copyOf(wav, wav.length - 1));
        byte[] wrongRate = wav.clone();
        wrongRate[24] = 0;
        reject(wrongRate);
        byte[] wrongData = wav.clone();
        wrongData[40] |= 1;
        reject(wrongData);
        reject(new byte[450_000]);

        short[] signal = new short[48_000];
        for (int i = 0; i < signal.length; i += 2) {
            signal[i] = (short) ((i % 8 < 4) ? Short.MAX_VALUE : Short.MIN_VALUE);
            signal[i + 1] = 20_000;
        }
        PcmClip limited = PcmClip.fromStereo(signal);
        expect(limited.sourcePeak == 32768 && limited.outputPeak <= 8500 && limited.gain < 1, "peak limiter");
        for (int i = 1; i < limited.samples.length; i += 2) expect(limited.samples[i] == 0, "DC rejection");
        for (int i = 0; i <= limited.samples.length - 2400; i += 2400) {
            long power = 0;
            for (int j = i; j < i + 2400; j += 2) power += (long) limited.samples[j] * limited.samples[j];
            expect(power <= 1200L * 6000 * 6000, "sustained RMS limit");
        }

        LocalHapticSource local = LocalHapticSource.read(new ByteArrayInputStream(wav));
        CortexConfiguration matched = new CortexConfiguration(CortexConfiguration.Sensitivity.MEDIUM, 35);
        PcmClip localB = local.prepare(false, matched), localC = local.prepare(false, matched);
        expect(Arrays.equals(local.prepare(true, matched).samples, fixture.samples), "local A preserves the lab WAV");
        expect(localB.sampleRate() == 4000 && localB.pairCount() == 12000 &&
                Arrays.equals(localB.samples, localC.samples) && localB.configuration == matched,
                "B/C reuse the recording, duration and matched firmware settings");
        long rolling = 0;
        for (int frame = 0; frame < localB.pairCount(); frame++) {
            int leftSample = localB.samples[frame * 2];
            expect(Math.abs(leftSample) <= PcmClip.PEAK_LIMIT, "local 4 kHz peak");
            rolling += (long)leftSample * leftSample;
            if (frame >= 400) {
                int expired = localB.samples[(frame - 400) * 2];
                rolling -= (long)expired * expired;
            }
            expect(rolling <= 400L * PcmClip.RMS_LIMIT * PcmClip.RMS_LIMIT, "local 4 kHz rolling energy");
        }
        for (int frame = 0; frame < 800; frame++)
            expect(localB.samples[frame * 2 + 1] == 0, "local conditioning preserves inactive right grip");
        FakeClock localClock = new FakeClock();
        PcmPlayback.Result localRun = PcmPlayback.play(localB, 1000, localClock, packet -> packet.length,
                new PcmPlayback.Stop());
        expect(localRun.completed == 1000 && localRun.lastFrameNs - localRun.firstFrameNs == 2_997_000_000L &&
                localRun.stopWrites == 3, "local 4 kHz packet rate and final silence");

        short[] nativeInput = {Short.MIN_VALUE, 32000, 100, -2};
        LocalHapticSource nativeSource = new LocalHapticSource(nativeInput, 4000);
        expect(Arrays.equals(nativeInput, FirmwareNativePreview.render(nativeSource, 100)),
                "E preserves native stereo PCM16 and the rails");
        expect(Arrays.equals(new short[]{-16384, 16000, 50, -1}, FirmwareNativePreview.render(nativeSource, 50)),
                "E applies only requested linear attenuation");
        short[] tone = new short[4800 * 2];
        for (int frame = 0; frame < tone.length / 2; frame++)
            tone[frame * 2] = (short)(14000 * Math.sin(2 * Math.PI * 240 * frame / 48000));
        short[] nativeTone = FirmwareNativePreview.render(new LocalHapticSource(tone, 48000), 100);
        expect(nativeTone.length == 800 && Math.abs(nativeTone[42]) > 8500, "E preserves a strong in-band transient");
        for (int i = 1; i < nativeTone.length; i += 2) expect(nativeTone[i] == 0, "E stereo isolation");
        for (int frame = 0; frame < tone.length / 2; frame++)
            tone[frame * 2] = (short)(16000 * Math.sin(2 * Math.PI * 6000 * frame / 48000));
        short[] filtered = FirmwareNativePreview.render(new LocalHapticSource(tone, 48000), 100);
        for (int i = 20; i < filtered.length - 20; i += 2)
            expect(Math.abs(filtered[i]) < 100, "E suppresses aliases before 4 kHz conversion");

        LocalHapticSource ref = new LocalHapticSource(new short[]{-16384, 16000, 50, -1}, 4000);
        expect(FirmwareNativePreview.compare(nativeSource, 100, ref).contains("50.0% of E"),
                "E stock comparison bounds both grips with one constant gain");
        expect(FirmwareNativePreview.compare(nativeSource, 100, local).contains("same duration"),
                "E rejects mismatched stock references");
        expect(FirmwareNativePreview.compare(nativeSource, 100, null).contains("Import an aligned"),
                "E provides digital comparison without a reference");
        if (args.length == 3) {
            try (java.io.InputStream cue = Files.newInputStream(Paths.get(args[1]));
                 java.io.InputStream stock = Files.newInputStream(Paths.get(args[2]))) {
                System.out.println(FirmwareNativePreview.compare(LocalHapticSource.read(cue), 100,
                        LocalHapticSource.read(stock)));
            }
        }

        FakeClock clock = new FakeClock();
        MessageDigest fixtureWire = MessageDigest.getInstance("SHA-256");
        int[] progress = {0};
        PcmPlayback.Result normal = PcmPlayback.play(fixture.atStrength(100), 1000, clock, packet -> {
            clock.ns += 997_000;
            fixtureWire.update(packet);
            return packet.length;
        }, new PcmPlayback.Stop(), (completed, first, last) -> {
            expect(completed >= progress[0] && first <= last, "monotonic progress");
            progress[0] = completed;
        });
        expect(normal.completed == 3000 && normal.stopWrites == 3 && normal.error == null, "finite playback");
        expect(normal.lastFrameNs - normal.firstFrameNs == 2_999_000_000L, "one millisecond cadence");
        expect(progress[0] == normal.completed, "final progress includes the last packet");
        expect("9ac7244830f67a5fadf8640029b3e79dea2bd4ee93032b0b0a1b9118635d6c48"
                .equals(LabPcmFixtures.hex(fixtureWire.digest(), 32)), "0.1.6 WAV wire digest");
        PcmClip stress = PcmClip.fromStereo(LabPcmFixtures.sustained());
        FakeClock sustained = new FakeClock();
        MessageDigest sustainedWire = MessageDigest.getInstance("SHA-256");
        PcmPlayback.Result longRun = PcmPlayback.play(stress, 1000, sustained, packet -> {
            sustained.ns += 1_000_000;
            sustainedWire.update(packet);
            return 64;
        }, new PcmPlayback.Stop());
        expect(longRun.completed == 8000 && longRun.stopWrites == 3 && longRun.error == null,
                "bounded eight second run");
        expect("b3cb4f708c00e0761002a00d52d1157890b3269c9c599eb568b5d436ddae2b6c"
                .equals(LabPcmFixtures.hex(sustainedWire.digest(), 32)), "0.1.6 sustained cue wire digest");

        PcmClip marker = PcmClip.fromStereo(LabPcmFixtures.timing());
        FakeClock half = new FakeClock();
        PcmPlayback.Result slow = PcmPlayback.play(marker, 500, half, packet -> {
            half.ns += 997_000;
            return packet.length;
        }, new PcmPlayback.Stop());
        expect(slow.completed == 800 && slow.lastFrameNs - slow.firstFrameNs == 1_598_000_000L, "half cadence");

        FakeClock canceled = new FakeClock();
        PcmPlayback.Stop stop = new PcmPlayback.Stop();
        int[] writes = {0};
        PcmPlayback.Result interrupted = PcmPlayback.play(fixture, 1000, canceled, packet -> {
            canceled.ns += 1_000_000;
            if (++writes[0] == 21) stop.request(canceled.ns);
            if (writes[0] > 21) expect(Arrays.equals(packet, HyperSenseProtocol.silentFrame()), "stop sends only silence");
            return 64;
        }, stop);
        expect(interrupted.completed == 20 && interrupted.stopWrites == 3 &&
                interrupted.firstSilenceNs - interrupted.stopRequestNs == 1_000_000, "bounded stop");

        FakeClock lost = new FakeClock();
        int[] disconnect = {0};
        PcmPlayback.Result detached = PcmPlayback.play(fixture, 1000, lost, packet -> {
            if (++disconnect[0] == 2) return -1;
            if (disconnect[0] > 2) {
                expect(Arrays.equals(packet, HyperSenseProtocol.silentFrame()), "no waveform after loss");
                throw new IOException("USB detached");
            }
            return 64;
        }, new PcmPlayback.Stop());
        expect(detached.error != null && attachedChecks(detached, disconnect[0]), "unplug failure and bounded cleanup");

        FakeClock delayed = new FakeClock();
        PcmPlayback.Result timeout = PcmPlayback.play(fixture, 1000, delayed, packet -> {
            delayed.ns += 40_000_000;
            return 64;
        }, new PcmPlayback.Stop());
        expect(timeout.error != null && timeout.completed == 1 && timeout.stopWrites == 3, "timing deadline");

        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        for (byte[] report : HyperSenseProtocol.startupReports()) digest.update(report);
        short[] verified = HyperSenseProtocol.referenceCue(HyperSenseProtocol.ReferenceTrial.RATE_MATCHED);
        byte[] frame = new byte[64];
        for (int i = 0; i < verified.length; i += 24) {
            HyperSenseProtocol.encode(frame, verified, i);
            digest.update(frame);
        }
        expect("fe469c2e418a447b8fb9df2e43cf876d3706d321522a01578b9f08a840bc8c38"
                .equals(LabPcmFixtures.hex(digest.digest(), 32)), "0.1.5 startup and 600 rate-matched packets");
        System.out.println("Verified archived 0.1.5 startup and cue packet digest.");
        System.out.println("PCM format, limits, timing, stop and fault fixtures passed.");
    }

    private static boolean attachedChecks(PcmPlayback.Result detached, int writes) {
        return detached.completed == 0 && detached.stopWrites == 0 && writes == 5;
    }

    private static void reject(byte[] wav) throws Exception {
        try {
            PcmClip.readWave(new ByteArrayInputStream(wav));
        } catch (IOException expected) {
            return;
        }
        throw new AssertionError("Accepted malformed WAV");
    }

    private static final class FakeClock implements PcmPlayback.Clock {
        long ns;
        @Override public long now() { return ns; }
        @Override public void waitUntil(long deadline, PcmPlayback.Stop stop) { ns = Math.max(ns, deadline); }
    }

    private static void expect(boolean condition, String field) {
        if (!condition) throw new AssertionError(field);
    }
}
