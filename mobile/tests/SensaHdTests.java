package dev.kishilab.diagnostics;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;

public final class SensaHdTests {
    private static final int PAIRS = SensaHdRenderer.PAIRS;
    private static final int RATE = SensaHdRenderer.RATE;
    private static final int SIZE = SensaHdProtocol.REPORT_BYTES;
    private static final long PERIOD = SensaHdPlayback.PERIOD_NS;
    private static final SensaHdRenderer RENDERER = new SensaHdRenderer();

    public static void main(String[] args) throws java.io.IOException {
        SensaRouteTests.run();
        descriptors();
        wire();
        signals();
        buffer();
        isolatedXlLiveCue();
        timingAndReconnect();
        extendedPlayback();
        benchmark();
        System.out.println("Sensa HD tests passed");
    }

    private static void descriptors() {
        check(SensaHdProtocol.isV3Pro(0x1532, 0x0724), "V3 Pro HID identity");
        for (int pid : new int[]{0x0717, 0x071a, 0x0727, 0x0037, 0x0719})
            check(!SensaHdProtocol.isV3Pro(0x1532, pid), "Do not offer V3 Pro protocol on " + pid);
        check(!SensaHdProtocol.isV3Pro(0x054c, 0x0724), "Wrong vendor");
        check(SensaHdProtocol.matchesInterface(4, 0, 3, 2, 4, 3, 64, 0x84, 3, 64), "HID descriptor");
        check(!SensaHdProtocol.matchesInterface(3, 0, 3, 2, 4, 3, 64, 0x84, 3, 64), "Wrong interface");
        check(!SensaHdProtocol.matchesInterface(4, 1, 3, 2, 4, 3, 64, 0x84, 3, 64), "Wrong alternate");
        check(!SensaHdProtocol.matchesInterface(4, 0, 3, 2, 4, 2, 64, 0x84, 3, 64), "Wrong type");
        check(!SensaHdProtocol.matchesInterface(4, 0, 3, 2, 4, 3, 64, 0x84, 3, 32), "Wrong max packet");
    }

    private static void wire() {
        byte[] report = new byte[SIZE];
        SensaHdProtocol.encode(report, new int[8], new int[2]);
        // Generated with rumblebridge ee612c4 frames.py before testing the independent encoder.
        check(hex(report).equals("021300010e3d0000000000000200000000000000"), "Golden silence");
        int[] full = {63, 63, 63, 63, 63, 63, 63, 63};
        SensaHdProtocol.encode(report, full, new int[]{10, 35});
        check(hex(report).equals("021300010e3dfc57e2bf15f8a3fa3fd1fe8ff460"), "Golden full-range stereo");
        int[] values = {0, 20, 41, 63, 63, 32, 1, 0};
        SensaHdProtocol.encode(report, values, new int[]{127, 2});
        check(Arrays.equals(decode(report, 127, 2), values), "Independent envelope round trip");
        byte[] reply = Arrays.copyOf(report, 64);
        reply[0] = 1;
        check(SensaHdProtocol.acknowledges(report, reply, SIZE), "Short HID reply with full echo");
        check(SensaHdProtocol.acknowledges(report, reply, 64), "Padded HID reply with full echo");
        check(!SensaHdProtocol.acknowledges(report, reply, SIZE - 1), "Short ACK fails");
        check(!SensaHdProtocol.acknowledges(report, reply, 65), "Impossible transfer count");
        check(!SensaHdProtocol.acknowledges(report, new byte[]{1}, SIZE), "Short receive buffer");
        check(!SensaHdProtocol.acknowledges(new byte[]{2}, reply, SIZE), "Short send buffer");
        reply[12] ^= 4;
        check(!SensaHdProtocol.acknowledges(report, reply, 64), "Mismatched body fails");
    }

    private static int[] decode(byte[] report, int left, int right) {
        int[] values = new int[8];
        int bit = 40;
        check(bits(report, bit, 7) == 30, "Duration field");
        bit += 7;
        for (int side = 0; side < 2; side++) {
            check(bits(report, bit++, 1) == 1, "Band marker");
            for (int point = 0; point < 4; point++) {
                values[side * 4 + point] = bits(report, bit, 6);
                bit += 6;
                check(bits(report, bit, 7) == (side == 0 ? left : right), "Frequency field");
                bit += 7;
            }
            check(bits(report, bit, 2) == 0, "No extra band or transient");
            bit += 2;
        }
        check(bits(report, bit, 3) == 0, "Zero pad bits");
        return values;
    }

    private static int bits(byte[] report, int bit, int width) {
        int value = 0;
        for (int end = bit + width; bit < end; bit++)
            value = value * 2 + (report[bit / 8] >>> (7 - bit % 8) & 1);
        return value;
    }

    private static void signals() {
        int[] amp = new int[8], freq = new int[2];
        short[] pcm = new short[PAIRS * 2];
        RENDERER.render(pcm, amp, freq);
        check(Arrays.equals(amp, new int[8]), "Silence");
        pcm[2 * 51] = Short.MAX_VALUE;
        RENDERER.render(pcm, amp, freq);
        check(freq[0] == 10 && amp[1] >= 15 && amp[0] < 2 && amp[2] < 2 && amp[3] < 2, "Localized impulse");
        check(sum(amp, 4) == 0, "Impulse stays on left");

        for (int side = 0; side < 2; side++) {
            Arrays.fill(pcm, (short)0);
            tone(pcm, side, 200, 32767, 0, 0);
            RENDERER.render(pcm, amp, freq);
            check(sum(amp, (1 - side) * 4) == 0, "No channel crosstalk");
            for (int point = 0; point < 4; point++) check(amp[side * 4 + point] >= 62, "Full scale sine");
        }
        tone(pcm, 0, 90, 20000, .25, 0);
        RENDERER.render(pcm, amp, freq);
        check(Math.abs(SensaHdRenderer.hertz(freq[0]) - 90) < 3, "Independent left frequency");
        check(Math.abs(SensaHdRenderer.hertz(freq[1]) - 200) < 3, "Independent right frequency");
        for (int i = 0; i < 30; i++) {
            RENDERER.render(pcm, amp, freq);
            check(sum(amp, 0) > 125 && sum(amp, 4) >= 248, "Sustained stereo consumes no dynamic gain");
        }
    }

    private static void buffer() {
        FakeClock clock = new FakeClock();
        LivePcmBuffer live = LivePcmBuffer.firmwareNative(null, clock::now);
        short[] file = new short[2 * 4800];
        for (int i = 0; i < file.length / 2; i++) file[i * 2] = (short)(10000 * Math.sin(i * 120 * 2 * Math.PI / 48000));
        live.setStrength(100);
        live.setGripStrength(100, 100);
        short[] frame = new short[PAIRS * 2];
        short[] scratch = new short[2 * PcmPlayback.PAIRS_PER_PACKET];
        for (int period = 0; period < 3; period++) {
            // A 30 ms slot consists of six actual 5 ms capture callbacks.
            // Do not timestamp the whole burst 30 ms before its first read:
            // that is an idle segment, not a still-arriving refill.
            for(int packet=0;packet<6;packet++) {
                clock.time += PERIOD/6;
                int offset=period*2880+packet*480;
                live.submit(Arrays.copyOfRange(file,offset,offset+480));
            }
            boolean complete=live.readForSensa(frame, scratch);
            if (period == 0) {
                check(!complete && Arrays.equals(frame,new short[frame.length]) && live.bufferedPairs()==113,
                    "First 30 ms slot primes without flushing seven FIR pairs");
                continue;
            }
            check(complete,"Long slot commits complete stereo block");
            int leftPeak = 0;
            for (int i = 0; i < frame.length; i += 2) {
                leftPeak = Math.max(leftPeak, Math.abs(frame[i]));
                check(frame[i + 1] == 0, "Live path preserves isolation");
            }
            check(leftPeak >= 9900 && leftPeak <= 10100, "Live path unity PCM gain");
        }
        check(live.bufferedPairs() <= PAIRS, "Live queue bounded");
        live.recoverSensa(scratch);
        live.readForSensa(frame, scratch);
        check(Arrays.equals(frame, new short[frame.length]), "Recovery clears queued PCM and filter state");
    }

    private static void isolatedXlLiveCue() {
        SensaHdCapabilities caps=SensaHdCapabilities.forApprovedRoute(SensaHdProtocol.Route.XL_ANDROID);
        for(boolean universal:new boolean[]{false,true}){
            FakeClock clock=new FakeClock();
            LivePcmBuffer live=LivePcmBuffer.firmwareNative(null,clock::now);
            short[] input=new short[480];
            for(int i=0;i<240;i++)input[i*2]=(short)(24000*Math.sin(2*Math.PI*200*i/48000));
            int[] active={0};
            PcmPlayback.Writer writer=data->{
                SensaExtendedReport.Frame frame=SensaExtendedReport.decode(data);
                for(int side=0;side<2;side++){
                    boolean nonzero=false;
                    SensaExtendedReport.Grip grip=frame.grips[side];
                    for(int b=0;b<grip.bandCount;b++)for(int a:grip.bands[b].amplitudes)nonzero|=a!=0;
                    for(int t=0;t<grip.transientCount;t++)nonzero|=grip.transients[t].amplitude!=0;
                    if(side==1)check(!nonzero,"Isolated XL cue did not preserve left grip");
                    else if(nonzero)active[0]++;
                }
                return data.length;
            };
            SensaHdPlayback.Source source=SensaHdPlayback.liveSource(caps.mode,live);
            // The source intentionally drops packets left by a prior session.
            // Inject the new cue only once this playback instance is ready.
            live.submit(input); // one 5 ms callback; no subsequent explicit idle record
            PcmPlayback.Stop stop=new PcmPlayback.Stop();
            PcmPlayback.Result result=universal?SensaHdPlayback.playUniversal(caps,source,3,clock,writer,stop,(a,b,c)->{}):
                    SensaHdPlayback.play(caps.mode,source,3,clock,writer,stop,(a,b,c)->{});
            check(result.error==null&&active[0]==1,"Isolated XL live cue should emit exactly one active device report: "+universal+" / "+active[0]);
        }
    }

    private static void timingAndReconnect() {
        FakeClock clock = new FakeClock();
        PcmPlayback.Stop stop = new PcmPlayback.Stop();
        List<Long> transfers = new ArrayList<>();
        SensaHdPlayback.Source tone = (pcm, frame) -> tone(pcm, 0, 200, 12000, 0, 0);
        PcmPlayback.Result result = SensaHdPlayback.play(tone, 4, clock, bytes -> {
            transfers.add(clock.time);
            clock.time += 1_000_000; // Simulated synchronous USB exchange.
            return bytes.length;
        }, stop, (packets, first, last) -> { });
        check(result.error == null && result.completed == 4 && result.stopWrites == 1, "Finite result");
        check(transfers.equals(Arrays.asList(0L, 1_000_000L, 31_000_000L, 61_000_000L, 91_000_000L, 121_000_000L)),
                "Cadence and final frame expiry");

        FakeClock idleClock = new FakeClock();
        PcmPlayback.Stop idleStop = new PcmPlayback.Stop();
        idleClock.stopAt = PERIOD * 12;
        List<Long> idleWrites = new ArrayList<>();
        SensaHdPlayback.Source idle = (pcm, frame) -> {
            Arrays.fill(pcm, (short)0);
            if (frame == 0) tone.read(pcm, frame);
        };
        result = SensaHdPlayback.play(idle, -1, idleClock, bytes -> {
            idleWrites.add(idleClock.time);
            return bytes.length;
        }, idleStop, (packets, first, last) -> { });
        check(idleWrites.equals(Arrays.asList(0L, PERIOD, PERIOD * 2)), "30 ms first live slot and no idle keepalive");
        check(result.stopRequestNs == PERIOD * 12, "Cancellation checked at slot boundary");

        FakeClock lostClock = new FakeClock();
        int[] writes = {0};
        result = SensaHdPlayback.play(tone, 4, lostClock, bytes -> ++writes[0] == 1 ? bytes.length : -1,
                new PcmPlayback.Stop(), (packets, first, last) -> { });
        check(result.error != null && result.completed == 0 && writes[0] == 3, "Lost ACK aborts and attempts one silence");
        result = SensaHdPlayback.play(null, 0, lostClock, bytes -> bytes.length, new PcmPlayback.Stop(),
                (packets, first, last) -> { });
        check(result.error == null && result.startBytes == SIZE && result.completed == 0, "New connection initializes silently");

        FakeClock delayed = new FakeClock();
        delayed.delayAt = PERIOD * 2;
        delayed.stopAt = PERIOD * 7;
        int[] recovered = {0};
        result = SensaHdPlayback.play(new SensaHdPlayback.Source() {
            @Override public void read(short[] pcm, int frame) { tone.read(pcm, frame); }
            @Override public void recover() { recovered[0]++; }
        }, -1, delayed, bytes -> bytes.length, new PcmPlayback.Stop(), (packets, first, last) -> { });
        check(result.error == null && recovered[0] == 1, "One recovery drops the late window");
    }

    private static void extendedPlayback() {
        for (SensaHdProtocol.Mode mode : new SensaHdProtocol.Mode[]{
                SensaHdProtocol.Mode.SDK_10, SensaHdProtocol.Mode.OPENNOW_10}) {
            FakeClock clock = new FakeClock();
            List<Long> writes = new ArrayList<>();
            SensaHdPlayback.Source impulse = (stereo, frame) -> stereo[12] = Short.MAX_VALUE;
            PcmPlayback.Result result = SensaHdPlayback.play(mode, impulse, 1, clock, report -> {
                SensaExtendedReport.Frame decoded = SensaExtendedReport.decode(report);
                check(decoded.duration == mode.duration && report.length == 64, "Candidate framing");
                check(decoded.grips[1].bandCount == 0 && decoded.grips[1].transientCount == 0, "Grip isolation");
                if (writes.size() == 1) {
                    check(decoded.grips[0].transientCount == 1, "Finite playback encodes dedicated transient");
                    check(decoded.grips[0].transients[0].amplitude == 63, "No transient attenuation");
                } else {
                    check(decoded.grips[0].bandCount == 0 && decoded.grips[0].transientCount == 0, "Startup and stop silence");
                }
                byte[] echo = report.clone();
                echo[0] = 1;
                int logical = (report[1] & 255) + 1;
                check(SensaExtendedReport.acknowledges(report, echo, logical), "Logical-length echo");
                check(!SensaExtendedReport.acknowledges(report, echo, logical - 1), "Reject truncated echo");
                check(!SensaExtendedReport.acknowledges(report, Arrays.copyOf(echo, 65), 65), "Oversize ACK");
                for (int i = 0; i < logical; i++) {
                    echo[i] ^= 1;
                    check(!SensaExtendedReport.acknowledges(report, echo, logical), "Corrupt echo byte " + i);
                    echo[i] ^= 1;
                }
                writes.add(clock.now());
                return report.length;
            }, new PcmPlayback.Stop(), (packets, first, last) -> { });
            check(result.error == null && result.completed == 1 && result.stopWrites == 1, "Extended finite result");
            check(writes.equals(Arrays.asList(0L, 10_000_000L, 20_000_000L)), "10 ms finite cadence");

            FakeClock stalled = new FakeClock();
            stalled.stopAt = 60_000_000L;
            int[] recovery = {0};
            List<Boolean> effects = new ArrayList<>();
            result = SensaHdPlayback.play(mode, new SensaHdPlayback.Source() {
                @Override public void read(short[] pcm, int frame) {
                    impulse.read(pcm, frame);
                    if (frame == 1) stalled.time += 20_000_000L;
                }
                @Override public void recover() { recovery[0]++; }
            }, -1, stalled, report -> {
                effects.add(SensaExtendedReport.decode(report).grips[0].transientCount != 0);
                return report.length;
            }, new PcmPlayback.Stop(), (packets, first, last) -> { });
            check(result.error == null && recovery[0] == 1, "Recover after a blocked source");
            check(effects.equals(Arrays.asList(false, true, false, true, false)), "Drop stale effect, silence and resume");

            FakeClock liveClock = new FakeClock();
            liveClock.stopAt = 60_000_000L;
            LivePcmBuffer buffer = LivePcmBuffer.firmwareNative(null, liveClock::now);
            short[] input = new short[2 * 480];
            int[] active = {0};
            result = SensaHdPlayback.play(mode, new SensaHdPlayback.Source() {
                private boolean contiguous;
                @Override public void read(short[] stereo, int frame) {
                    if (frame < 3) {
                        for (int i = 0; i < 480; i++) {
                            double angle = (frame * 480 + i) * 2 * Math.PI / 48000;
                            input[i * 2] = (short)(7000 * (Math.sin(100 * angle) +
                                    Math.sin(200 * angle) + Math.sin(320 * angle)));
                        }
                        buffer.submit(input);
                    }
                    contiguous = buffer.readExtendedSensa(stereo);
                }
                @Override public boolean continuous() { return contiguous; }
            }, -1, liveClock, report -> {
                SensaExtendedReport.Frame decoded = SensaExtendedReport.decode(report);
                check(decoded.grips[1].bandCount == 0 && decoded.grips[1].transientCount == 0, "Live grip isolation");
                if (decoded.grips[0].bandCount == 3) active[0]++;
                return report.length;
            }, new PcmPlayback.Stop(), (packets, first, last) -> { });
            check(result.error == null && active[0] > 0, "Live 48 kHz PCM uses three bands");
            check(result.firstFrameNs >= 10_000_000L && result.stopRequestNs == 60_000_000L, "Live slot and stop");
        }
    }

    private static void benchmark() {
        short[] pcm = new short[PAIRS * 2];
        int[] amp = new int[8], freq = new int[2];
        double adaptive = 0, crossings = 0, fixed = 0, amplitude = 0;
        int cases = 0, mixed = 0;
        for (int hz = 30; hz <= 400; hz += 2) {
            for (int phase = 0; phase < 4; phase++) {
                tone(pcm, 0, hz, 20000, .37 * phase, 0);
                RENDERER.render(pcm, amp, freq);
                adaptive += Math.abs(SensaHdRenderer.hertz(freq[0]) - hz);
                crossings += Math.abs(zeroCrossings(pcm) - hz);
                fixed += Math.abs(SensaHdRenderer.hertz(10) - hz);
                amplitude += Math.abs(sum(amp, 0) / 4.0 - 63 * 20000.0 / 32768);
                cases++;
            }
        }
        // Mix an independent second band at about 40% of the first across phase offsets.
        for (int phase = 0; phase < 16; phase++) {
            tone(pcm, 0, 118, 14000, .21 * phase, 246);
            RENDERER.render(pcm, amp, freq);
            if (Math.abs(SensaHdRenderer.hertz(freq[0]) - 118) <= 6) mixed++;
        }
        check(adaptive / cases < 1.5 && adaptive < crossings && adaptive < fixed, "Adaptive carrier improves sweep");
        check(mixed == 16, "Dominant mixed-frequency carrier selected");
        check(amplitude / cases < 2, "Window-average amplitude error");
        Arrays.fill(pcm, (short)0);
        pcm[2 * 51] = Short.MAX_VALUE;
        RENDERER.render(pcm, amp, freq);
        int impulsePoint = amp[1];
        int wholeWindowPoint = (int)Math.round(63 * Math.sqrt(2.0 / PAIRS));

        tone(pcm, 1, 220, 19000, 0, 0);
        for (int i = 0; i < 2000; i++) RENDERER.render(pcm, amp, freq);
        long[] timings = new long[2000];
        byte[] packet = new byte[SIZE];
        for (int i = 0; i < timings.length; i++) {
            long started = System.nanoTime();
            RENDERER.render(pcm, amp, freq);
            SensaHdProtocol.encode(packet, amp, freq);
            timings[i] = System.nanoTime() - started;
        }
        Arrays.sort(timings);
        System.out.printf(Locale.ROOT,
                "Sensa synthetic sweep (%d windows) MAE Hz: adaptive %.3f, zero crossings %.3f, fixed %.3f; mixed %d/16%n",
                cases, adaptive / cases, crossings / cases, fixed / cases, mixed);
        System.out.printf(Locale.ROOT,
                "Mean absolute window amplitude error %.3f/63; impulse point %d/63 vs uniform %d/63%n",
                amplitude / cases, impulsePoint, wholeWindowPoint);
        System.out.printf(Locale.ROOT, "Stereo render + encode p50 %.1f us, p95 %.1f us (%d windows)%n",
                timings[timings.length / 2] / 1000.0, timings[timings.length * 95 / 100] / 1000.0, timings.length);
    }

    private static double zeroCrossings(short[] pcm) {
        int crossings = 0;
        for (int i = 2; i < pcm.length; i += 2)
            if ((pcm[i] < 0) != (pcm[i - 2] < 0)) crossings++;
        return Math.max(30, Math.min(400, crossings * RATE / (2.0 * (PAIRS - 1))));
    }

    private static void tone(short[] pcm, int side, int frequency, int peak, double phase, int second) {
        for (int i = 0; i < PAIRS; i++) {
            double angle = 2 * Math.PI * i / RATE;
            pcm[2 * i + side] = (short)Math.round(peak * (Math.sin(angle * frequency + phase) +
                    (second == 0 ? 0 : .4 * Math.sin(angle * second - phase))));
        }
    }

    private static int sum(int[] amp, int at) {
        return amp[at] + amp[at + 1] + amp[at + 2] + amp[at + 3];
    }

    private static String hex(byte[] bytes) {
        StringBuilder result = new StringBuilder();
        for (byte value : bytes) result.append(String.format(Locale.ROOT, "%02x", value & 255));
        return result.toString();
    }

    private static void check(boolean valid, String description) {
        if (!valid) throw new AssertionError(description);
    }

    private static final class FakeClock implements PcmPlayback.Clock {
        long time, stopAt = Long.MAX_VALUE, delayAt = -1;
        @Override public long now() { return time; }
        @Override public void waitUntil(long deadline, PcmPlayback.Stop stop) {
            time = Math.max(time, deadline);
            if (time >= stopAt) stop.request(time);
            if (time == delayAt) time += PERIOD * 2;
        }
    }
}
