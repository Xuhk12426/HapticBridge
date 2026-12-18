package dev.kishilab.diagnostics;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.security.MessageDigest;
import java.util.Arrays;
import dev.hapticbridge.mobile.WirelessReceiver;

public final class PcmTests {
    public static void main(String[] args) throws Exception {
        byte[] wav = Files.readAllBytes(Paths.get(args[0]));
        CortexConfiguration matched = new CortexConfiguration(CortexConfiguration.Sensitivity.MEDIUM, 33);
        PcmClip fixture = FirmwareNativePreview.prepare(LocalHapticSource.read(new ByteArrayInputStream(wav)), 100, matched);
        expect(fixture.samples.length == 24_000 && fixture.outputPeak > 6000, "fixture length and signal");
        expect(fixture.samples[2001] == 0 && fixture.samples[9_000] == 0, "independent WAV regions");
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

        short[] offset = new short[16000];
        Arrays.fill(offset, (short)16000);
        LocalHapticSource bias = new LocalHapticSource(offset, 4000);
        expect(Arrays.equals(offset, FirmwareNativePreview.prepare(bias, 100, matched).samples),
                "E preserves native offsets and sustained levels in host simulation");
        verifyFirmwareNative(bias, matched);
        verifyGameplayCues();
        short[] fullRange = new short[4800 * 2];
        for (int i = 0; i < fullRange.length; i += 2) {
            fullRange[i] = Short.MIN_VALUE;
            fullRange[i + 1] = Short.MAX_VALUE;
        }
        for (int strength : new int[]{100, 75, 50, 25, 0})
            verifyNativeWireless(fullRange, strength, "asymmetric signed rails");
        short[] tone = new short[48000];
        for (int i=0; i<tone.length; i+=2) tone[i]=(short)(30000*Math.sin(i*.05));
        verifyNativeWireless(tone, 100, "tone");
        FakeClock clock = new FakeClock();
        int[] progress = {0};
        PcmPlayback.Result normal = PcmPlayback.play(fixture.atStrength(100), 1000, clock, packet -> {
            clock.ns += 997_000;
            return packet.length;
        }, new PcmPlayback.Stop(), (completed, first, last) -> {
            expect(completed >= progress[0] && first <= last, "monotonic progress");
            progress[0] = completed;
        });
        expect(normal.completed == 1000 && normal.stopWrites == 3 && normal.error == null, "finite playback");
        expect(normal.lastFrameNs - normal.firstFrameNs == 2_997_000_000L, "three millisecond cadence");
        expect(progress[0] == normal.completed, "final progress includes the last packet");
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
            HyperSenseProtocol.encodeFirmwareNative(frame, verified, i);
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
            LocalHapticSource.read(new ByteArrayInputStream(wav));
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

    private static void verifyGameplayCues() {
        CortexConfiguration config = new CortexConfiguration(CortexConfiguration.Sensitivity.MEDIUM, 33);
        short[] left = GameplayCue.LEFT_GRIP.source().samples;
        short[] right = GameplayCue.RIGHT_GRIP.source().samples;
        expect(left.length == right.length, "Grip cue durations match");
        for (int i = 0; i < left.length; i += 2) {
            expect(left[i] == right[i + 1] && left[i + 1] == 0 && right[i] == 0,
                    "Grip cues place the exact same waveform on the selected side");
        }
        for (GameplayCue cue : GameplayCue.values()) {
            LocalHapticSource source = cue.source();
            short[] retained = source.samples.clone();
            expect(source.sampleRate() == PcmClip.RATE && Arrays.equals(retained, cue.source().samples),
                    "A selected cue has deterministic source PCM");
            expect(source.peak() >= 10000 && source.peak() < Short.MAX_VALUE,
                    "Gameplay cues have a distinct strong transient with numerical headroom");
            expect(retained.length < 2 * PcmClip.RATE * 2, "Gameplay cues are finite");
            expect(retained[0] == 0 && retained[1] == 0 &&
                    retained[retained.length - 2] == 0 && retained[retained.length - 1] == 0,
                    "Cue begins and ends at silence");
            PcmClip e = FirmwareNativePreview.prepare(source, 100, config);
            PcmClip eQuarter = FirmwareNativePreview.prepare(source, 25, config);
            expect(Arrays.equals(retained, source.samples), "Strength changes leave the retained source unchanged");
            expect(e.outputPeak > 12000 && eQuarter.gainFraction() == .25,
                    "E preserves full peaks at unity and applies the explicit default gain");
            for (PcmClip clip : new PcmClip[]{e, eQuarter}) {
                if (cue != GameplayCue.RIGHT_GRIP && cue != GameplayCue.LEFT_GRIP) continue;
                int silentGrip = cue == GameplayCue.LEFT_GRIP ? 1 : 0;
                for (int i = silentGrip; i < clip.samples.length; i += 2)
                    expect(clip.samples[i] == 0, "Both strengths preserve the silent grip");
            }
            verifyFirmwareNativePackets(e);
            verifyFirmwareNativePackets(eQuarter);
            // Wireless input is native Windows 48 kHz PCM. Supply the same
            // explicitly mapped source to both renderers at that wire rate.
            short[] wireInput = new short[((retained.length / 2 * 4 + 239) / 240) * 480];
            for (int i = 0; i < retained.length / 2 * 4; i++) {
                int at = i / 4 * 2;
                int next = Math.min(retained.length - 2, at + 2);
                for (int grip = 0; grip < 2; grip++)
                    wireInput[2 * i + grip] = (short)Math.round(retained[at + grip]
                            + (retained[next + grip] - retained[at + grip]) * ((i % 4) / 4.0));
            }
            verifyNativeWireless(wireInput, 100, cue.label);
        }
        short[] stereo = GameplayCue.STEREO.source().samples;
        int activeLeft = 0, activeRight = 0;
        for (int i = 0; i < stereo.length; i += 2) {
            if (Math.abs(stereo[i]) > 1000 && stereo[i + 1] == 0) activeLeft++;
            if (Math.abs(stereo[i + 1]) > 1000 && stereo[i] == 0) activeRight++;
        }
        expect(activeLeft > 200 && activeRight > 200, "Stereo events have independently active grips");
        System.out.println("Gameplay cue strength, stereo isolation, shared source and E packets passed.");
    }

    private static void verifyNativeWireless(short[] input, int strength, String label) {
        expect(input.length % 480 == 0, "Windows records contain 240 pairs");
        PcmClip finite = FirmwareNativePreview.prepare(new LocalHapticSource(input, 48000),
                strength, new CortexConfiguration(CortexConfiguration.Sensitivity.MEDIUM, 33));
        java.util.List<byte[]> reference = new java.util.ArrayList<>();
        PcmPlayback.Result finiteRun = PcmPlayback.play(finite, 1000, new FakeClock(), packet -> {
            reference.add(packet.clone());
            return packet.length;
        }, new PcmPlayback.Stop());
        long[] time = {0};
        int[] submitted = {0}, writes = {-1};
        LivePcmBuffer live = LivePcmBuffer.firmwareNative(null, () -> time[0]);
        live.setStrength(strength);
        PcmPlayback.Stop stop = new PcmPlayback.Stop();
        byte[] payload = new byte[960];
        short[] decoded = new short[480];
        PcmPlayback.Result result = PcmPlayback.playLive(live, new PcmPlayback.Clock() {
            @Override public long now() { return time[0]; }
            @Override public void waitUntil(long deadline, PcmPlayback.Stop ignored) {
                time[0] = deadline;
                while (submitted[0] * 5_000_000L <= deadline && submitted[0] < input.length / 480) {
                    int first = submitted[0]++ * 480;
                    for (int i = 0; i < decoded.length; i++) {
                        short word = input[first + i];
                        payload[2 * i] = (byte)word;
                        payload[2 * i + 1] = (byte)(word >> 8);
                    }
                    WirelessReceiver.decodePayload(payload, decoded);
                    live.submit(decoded);
                }
            }
        }, packet -> {
            int index = writes[0]++;
            if (index < 5 || index >= 5 + finiteRun.planned) {
                expect(Arrays.equals(packet, HyperSenseProtocol.silentFrame()), "USB priming or stop silence");
            } else {
                expect(Arrays.equals(packet, reference.get(index - 5 + 1)),
                        label + " local/wireless packet mismatch at " + (index - 5));
                if (index == 5 + finiteRun.planned - 1) stop.request(time[0]);
            }
            return packet.length;
        }, stop, (completed, first, last) -> { });
        expect(result.error == null && finiteRun.error == null && result.stopWrites == 3 &&
                        live.droppedPairs() == 0 && result.completed == finiteRun.planned + 5 &&
                        result.lastFrameNs - result.firstFrameNs == (result.completed - 1L) * 3_000_000L,
                label + " wireless complete with 3 ms cadence and no sample loss");
        System.out.printf(java.util.Locale.ROOT,
                "%s %d%%: %d exact waveform packets; %s%n",
                label, strength, finiteRun.planned, finite.statistics());
    }

    private static void verifyFirmwareNative(LocalHapticSource strong, CortexConfiguration configuration) {
        short[] rails = {-32768, -20000, -12001, -12000, -8501, -6001, 0, 6001, 8501, 12000, 12001, 20000, 32767};
        short[] input = new short[rails.length * 2];
        for (int i = 0; i < rails.length; i++) {
            input[i * 2] = rails[i];
            input[i * 2 + 1] = rails[rails.length - 1 - i];
        }
        LocalHapticSource nativeSource = new LocalHapticSource(input, 4000);
        for (int level : new int[]{100, 75, 50, 25, 0}) {
            PcmClip nativeClip = FirmwareNativePreview.prepare(nativeSource, level, configuration);
            expect(nativeClip.configuration == configuration && nativeClip.gainFraction() == level / 100.0,
                    "E preserves the requested gain and firmware settings");
            for (int i = 0; i < input.length; i++)
                expect(nativeClip.samples[i] == Math.round(input[i] * level / 100.0), "E signed PCM16 linear scaling");
            verifyFirmwareNativePackets(nativeClip);
        }
        PcmClip unity = FirmwareNativePreview.prepare(strong, 100, configuration);
        expect(Arrays.equals(strong.samples, unity.samples), "E preserves sustained RMS above 6000 across both grips");
        verifyStopPackets(unity);
        short[] composite = Arrays.copyOf(strong.samples, strong.samples.length + 800);
        short[] quiet = new short[800];
        for (int i = 0; i < quiet.length; i++) quiet[i] = (short)(i % 20 - 10);
        System.arraycopy(quiet, 0, composite, strong.samples.length, quiet.length);
        LocalHapticSource loudThenQuiet = new LocalHapticSource(composite, 4000);
        PcmClip before = FirmwareNativePreview.prepare(loudThenQuiet, 75, configuration);
        PcmClip after = FirmwareNativePreview.prepare(loudThenQuiet, 75, configuration);
        expect(Arrays.equals(before.samples, after.samples), "E RMS and reference analysis cannot affect playback");
        expect(Arrays.equals(Arrays.copyOfRange(after.samples, strong.samples.length, after.samples.length),
                FirmwareNativePreview.prepare(new LocalHapticSource(quiet, 4000), 75, configuration).samples),
                "E quiet section is independent of clip peak and limiter recovery");

        for (int rate : new int[]{12000, 48000}) {
            int factor = rate / 4000;
            short[] step = new short[400 * factor * 2];
            for (int frame = 0; frame < step.length / 2; frame++) {
                step[frame * 2] = frame < 200 * factor ? Short.MIN_VALUE : Short.MAX_VALUE;
                step[frame * 2 + 1] = 321;
            }
            short[] resampled = FirmwareNativePreview.render(new LocalHapticSource(step, rate), 100);
            expect(resampled.length == 800 && resampled[398] < 0 && resampled[400] > 0,
                    "E centered FIR aligns the zero crossing at the source step");
            expect(resampled[396] == Short.MIN_VALUE && resampled[402] == Short.MAX_VALUE,
                    "E FIR overshoot saturates to the signed rails without wrapping");
            for (int i = 1; i < resampled.length; i += 2)
                expect(resampled[i] == 321, "E has unity DC response and independent stereo");
        }
        System.out.println("Profile E signed rails, gain, diagnostic independence, anti-alias alignment and USB lifecycle passed.");
    }

    private static void verifyFirmwareNativePackets(PcmClip clip) {
        int[] writes = {0};
        int[] peak = {0, 0};
        int packets = (clip.samples.length + 23) / 24;
        PcmPlayback.Result result = PcmPlayback.play(clip, 1000, new FakeClock(), packet -> {
            int write = writes[0]++;
            if (write == 0 || write > packets) {
                expect(Arrays.equals(packet, HyperSenseProtocol.silentFrame()), "E uses the existing silence frames");
                return packet.length;
            }
            for (int word = 0; word < 24; word++) {
                int index = (write - 1) * 24 + word;
                short sample = index < clip.samples.length ? clip.samples[index] : 0;
                expect(packet[10 + 2 * word] == (byte)sample && packet[11 + 2 * word] == (byte)(sample >> 8),
                        "E USB bytes match every rendered signed PCM16 word including frame padding");
                peak[word & 1] = Math.max(peak[word & 1], Math.abs((int)sample));
            }
            return packet.length;
        }, new PcmPlayback.Stop());
        expect(result.error == null && result.completed == packets && result.stopWrites == 3 &&
                result.encodedPeakLeft == peak[0] && result.encodedPeakRight == peak[1] &&
                result.lastFrameNs - result.firstFrameNs == (packets - 1L) * 3_000_000L,
                "E preserves frame cadence and reports peaks from completed serialized packets");
    }

    private static void verifyStopPackets(PcmClip clip) {
        FakeClock clock = new FakeClock();
        PcmPlayback.Stop stop = new PcmPlayback.Stop();
        int[] writes = {0};
        boolean[] output = {false};
        PcmPlayback.Result result = PcmPlayback.play(clip, 1000, clock, packet -> {
            int write = writes[0]++;
            if (write > 0 && write <= 6) {
                for (int word = 0; word < 24; word++) {
                    short actual = (short)((packet[10 + 2 * word] & 255) | packet[11 + 2 * word] << 8);
                    expect(actual == clip.samples[(write - 1) * 24 + word], "native PCM is unchanged by the USB encoder");
                    output[0] |= actual != 0;
                }
                if (write == 6) stop.request(clock.now());
            } else {
                expect(Arrays.equals(packet, HyperSenseProtocol.silentFrame()), "D/E cancel sends only silence");
            }
            return packet.length;
        }, stop);
        expect(output[0] && result.completed == 6 && result.stopWrites == 3 && result.error == null &&
                result.lastFrameNs - result.firstFrameNs == 15_000_000L,
                "D/E uses USB waveform playback, 3 ms pacing and immediate cancellation");
        int[] attempted = {0};
        PcmPlayback.Result fault = PcmPlayback.play(clip, 1000, new FakeClock(), packet -> {
            if (++attempted[0] == 2) return 0;
            expect(Arrays.equals(packet, HyperSenseProtocol.silentFrame()), "USB fault sends only silence");
            return packet.length;
        }, new PcmPlayback.Stop());
        expect(fault.error != null && fault.completed == 0 && fault.stopWrites == 3,
                "D/E short USB writes stop playback");
    }

    private static void expect(boolean condition, String field) {
        if (!condition) throw new AssertionError(field);
    }
}
