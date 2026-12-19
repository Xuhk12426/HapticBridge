package dev.kishilab.diagnostics;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import dev.kishilab.diagnostics.SensaHdProtocol.Mode;
import dev.kishilab.diagnostics.SensaHdProtocol.Route;

final class SensaRouteTests {
    private static final String GRIP = "{\"BodypartID\":216,\"StreamCharacteristics\":{\"Bands\":3,\"Points\":4,\"Transients\":2}," +
            "\"Characteristics\":{\"ValueReport\":[{\"FrequencyMin\":30,\"FrequencyMax\":400}]}}";
    private static final String DATA = "{\"StreamBodyType\":1,\"Bodypart\":[" + GRIP + "," + GRIP.replace("216","116") + "]}";

    static void run() throws IOException {
        for (int pid : new int[]{0x719,0x37,0x728,0x721}) check(Route.identify(0x1532, pid) == null);
        for (Route route : Route.values()) {
            check(Route.identify(0x1532, route.pid) == route && Route.identify(0, route.pid) == null);
            int ep = route == Route.ULTRA ? 5 : 4;
            String name = "Razer HD Haptics Specifications";
            check(route.matches(name,4,0,3,2,ep,3,64,128+ep,3,64));
            check(!route.matches(name,4,0,3,2,ep,3,64,129+ep,3,64));
            check(!route.matches(name,4,1,3,2,ep,3,64,128+ep,3,64));
            check(!route.matches(name,4,0,3,2,ep,3,32,128+ep,3,64));
            for (Mode m : Mode.values()) check(route.accepts(m) == Arrays.asList(route.modes()).contains(m));
        }
        check(!Route.XL_ANDROID.matches(null,4,0,3,2,4,3,64,132,3,64));
        check(!Route.ULTRA.matches(null,4,0,3,2,4,3,64,132,3,64));
        check(!Route.XL_HID.accepts(Mode.XL_STREAM) && !Route.PRO.accepts(Mode.ULTRA));
        for (Mode mode : new Mode[]{Mode.ULTRA, Mode.XL_STREAM, Mode.XL_DUAL, Mode.XL_DESIGN}) {
            for (int side = 0; side < 2; side++) playback(mode, side);
            failedExchange(mode);
            if (Route.XL_ANDROID.accepts(mode)) idleStream(mode);
        }
        dualTone();
        universalProvider();
        universalComparison();
        for (String invalid : new String[]{DATA.replace("216","116"), DATA.replace("400","401"),
                DATA.replace("\"Bands\":3","\"Bands\":3,\"Bands\":3"), DATA.replace("30,", "30.0,"),
                "{}", DATA+"!", DATA.replace("Points",""), "[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[["}) {
            try { SensaDesignSession.validate(invalid); throw new AssertionError(); }
            catch (IOException expected) { }
        }
        for (int fault = 0; fault < 9; fault++) {
            Peer peer = new Peer(fault);
            boolean failed = false;
            try (SensaDesignSession session = new SensaDesignSession(peer, peer.stop)) { session.open(); }
            catch (IOException expected) { failed = true; }
            check(failed == (fault != 0 && fault != 6));
            check(peer.modes.equals(fault == 0 || fault == 4 || fault == 7 ? Arrays.asList(0,2) : new ArrayList<Integer>()));
        }
        System.out.println("Sensa route isolation, stereo, cadence, metadata, cancellation and mode recovery passed.");
    }

    private static final class Peer implements SensaDesignSession.Exchange {
        final byte[] data = DATA.getBytes(StandardCharsets.UTF_8);
        final List<Integer> modes = new ArrayList<>();
        final PcmPlayback.Stop stop = new PcmPlayback.Stop();
        final int fault;
        Peer(int fault) { this.fault = fault; }
        public int transfer(byte[] out, byte[] in) {
            check(out.length == 64 && out[0] == 2 && out[2] == 0 && out[3] == 1);
            System.arraycopy(out, 0, in, 0, 64);
            in[0] = 1;
            switch (out[4] & 255) {
                case 0x90:
                    in[5] = (byte)(data.length >> 8);
                    in[6] = (byte)data.length;
                    if (fault == 1) in[5] = 127;
                    if (fault == 8) return 6;
                    break;
                case 0x91:
                    int start = (out[5] & 255)*256 + (out[6] & 255);
                    check(out[7] > 0 && out[7] <= 50 && out[1] == 9);
                    System.arraycopy(data, start, in, 8, out[7]);
                    in[1] = (byte)(7 + out[7]);
                    if (fault == 2) in[6]++;
                    if (fault == 5) stop.request(1);
                    break;
                case 0x87: in[5] = (byte)(fault == 3 ? 1 : fault == 6 ? 0 : 2); break;
                case 7:
                    modes.add((int)out[5]);
                    if (fault == 4 && out[5] == 0 || fault == 7 && out[5] == 2) return -1;
                    break;
                default: throw new AssertionError();
            }
            return 64;
        }
    }

    private static void failedExchange(Mode mode) {
        List<byte[]> sent = new ArrayList<>();
        PcmPlayback.Result result = SensaHdPlayback.play(mode, (pcm, n) -> {
            for (int i = 0; i < mode.pairs(); i++)
                pcm[2*i] = (short)(27000*Math.sin(i*Math.PI/10));
        }, 4, new SlotClock(), bytes -> {
            sent.add(bytes.clone());
            return sent.size() == 2 ? -1 : bytes.length;
        }, new PcmPlayback.Stop(), (n,a,b) -> {});
        check(result.error != null && result.completed == 0 && result.stopWrites == 1);
        check(sent.size() == 3 && Arrays.equals(sent.get(0), sent.get(2)));
        check(!Arrays.equals(sent.get(0), sent.get(1)));
    }

    private static void idleStream(Mode mode) {
        List<byte[]> sent = new ArrayList<>();
        SlotClock clock = new SlotClock();
        PcmPlayback.Result result = SensaHdPlayback.play(mode, (pcm, n) -> {
            Arrays.fill(pcm, (short)0);
            if (n == 2) for (int i = 0; i < mode.pairs(); i++)
                pcm[2*i+1] = (short)(27000*Math.sin(i*Math.PI/10));
        }, 10, clock, bytes -> {
            sent.add(bytes.clone());
            return bytes.length;
        }, new PcmPlayback.Stop(), (n,a,b) -> {});
        check(result.error == null && clock.now() == 300_000_000L);
        check(sent.size() == 3 && Arrays.equals(sent.get(0), sent.get(2)));
        check(result.firstFrameNs == 90_000_000L && result.lastFrameNs == 120_000_000L);
    }

    private static final class SlotClock implements PcmPlayback.Clock {
        private long time;
        public long now() { return time; }
        public void waitUntil(long deadline, PcmPlayback.Stop stop) { time = Math.max(time, deadline); }
    }

    private static void dualTone() {
        SensaSpectralRenderer renderer = new SensaSpectralRenderer();
        SensaExtendedReport.Frame frame = new SensaExtendedReport.Frame(30);
        short[] pcm = new short[240];
        for (int n = 0; n < 4; n++) {
            for (int i = 0; i < 120; i++) {
                double phase = 2 * Math.PI * (120*n+i) / 4000;
                pcm[2*i] = (short)(16000*Math.sin(80*phase) + 13000*Math.sin(260*phase));
            }
            renderer.renderXlStream(pcm, frame);
        }
        check(frame.grips[0].bandCount == 2 && frame.grips[1].bandCount == 0);
        for (int hz : new int[]{80,260}) {
            boolean found = false;
            for (int band = 0; band < 2; band++) {
                SensaExtendedReport.Band b = frame.grips[0].bands[band];
                if (Math.abs(SensaHdRenderer.hertz(b.frequencies[0])-hz) < 4 && b.amplitudes[0] > 20)
                    found = true;
            }
            check(found);
        }
        renderer.renderXlStream(new short[240], frame);
        check(frame.grips[0].bandCount == 0 && frame.grips[1].bandCount == 0);
    }

    private static void universalProvider() {
        for (Route route : Route.values()) {
            SensaHdCapabilities caps = SensaHdCapabilities.forApprovedRoute(route);
            check(caps.route == route && caps.independentGrips && caps.acknowledgement);
            check(caps.bands == (route == Route.ULTRA ? 1 : route == Route.XL_ANDROID ? 2 : 3));
            check(caps.transients == (route == Route.ULTRA || route == Route.XL_ANDROID ? 0 : 2));
            recoveryAndImpact(caps);
            for (int side = 0; side < 2; side++) universalPlayback(caps, side);
        }
        try { SensaHdCapabilities.forApprovedRoute(null); throw new AssertionError("Unknown route admitted"); }
        catch (IllegalArgumentException expected) { }
    }

    private static void recoveryAndImpact(SensaHdCapabilities caps) {
        SlotClock clock = new SlotClock();
        PcmPlayback.Stop stop = new PcmPlayback.Stop();
        List<byte[]> reports = new ArrayList<>();
        long period = caps.frameMillis * 1_000_000L;
        SensaHdPlayback.Source source = new SensaHdPlayback.Source() {
            int resets;
            public void recover() { resets++; }
            public void read(short[] pcm, int n) {
                Arrays.fill(pcm, (short)0);
                if (n == 2) clock.time += period;
                if (n == 4) {
                    check(resets == 2);
                    stop.request(clock.now());
                }
                pcm[12] = Short.MAX_VALUE;
            }
        };
        PcmPlayback.Result result = SensaHdPlayback.playUniversal(caps, source, -1, clock, packet -> {
            reports.add(packet.clone());
            if (reports.size() == 2) clock.time += period * 2;
            return packet.length;
        }, stop, (n,a,b) -> {});
        check(result.error == null && reports.size() == 5);
        check(Arrays.equals(reports.get(0),reports.get(2)) && Arrays.equals(reports.get(0),reports.get(4)));
        for (int index : new int[]{1,3}) {
            SensaExtendedReport.Frame frame = SensaExtendedReport.decode(reports.get(index));
            check(frame.grips[0].transientCount > 0 || frame.grips[0].bands[0].amplitudes[0] > 0);
            check(frame.grips[1].transientCount == 0 && frame.grips[1].bands[0].amplitudes[0] == 0);
        }
    }

    private static void universalPlayback(SensaHdCapabilities caps, int side) {
        List<byte[]> reports = new ArrayList<>();
        SlotClock clock = new SlotClock();
        PcmPlayback.Result result = SensaHdPlayback.playUniversal(caps, (pcm, n) -> {
            for (int i = 0; i < caps.mode.pairs(); i++)
                pcm[2 * i + side] = (short)(29000 * Math.sin(2 * Math.PI * 200 * (n * caps.mode.pairs() + i) / 4000.0));
        }, 5, clock, report -> { reports.add(report.clone()); return report.length; },
                new PcmPlayback.Stop(), (n,a,b) -> {});
        check(result.error == null && result.completed == 5 && result.stopWrites == 1);
        check(reports.size() == 7 && Arrays.equals(reports.get(0), reports.get(6)));
        byte[] active = reports.get(2);
        if (caps.route == Route.ULTRA) {
            check(active.length == SensaHdProtocol.REPORT_BYTES && (active[4] & 255) == 0x0e);
            check(!Arrays.equals(active, reports.get(0)));
        } else {
            check(active.length == SensaExtendedReport.USB_REPORT_BYTES);
            SensaExtendedReport.Frame decoded = SensaExtendedReport.decode(active);
            check(decoded.grips[side].bandCount > 0);
            check(decoded.grips[side].bands[0].amplitudes[2] > 0);
            for (int band = 0; band < decoded.grips[1-side].bandCount; band++)
                for (int amplitude : decoded.grips[1-side].bands[band].amplitudes) check(amplitude == 0);
            check(decoded.grips[side].bandCount <= caps.bands);
        }
    }

    private static void universalComparison() {
        for (Route route : Route.values()) {
            SensaHdCapabilities caps = SensaHdCapabilities.forApprovedRoute(route);
            byte[] direct = capture(caps, false), universal = capture(caps, true);
            check(direct.length == universal.length && !Arrays.equals(direct, new byte[direct.length]) &&
                    !Arrays.equals(universal, new byte[universal.length]));
            if (route != Route.ULTRA) {
                SensaExtendedReport.Frame f = SensaExtendedReport.decode(direct);
                SensaExtendedReport.Frame g = SensaExtendedReport.decode(universal);
                check(f.grips[0].bandCount > 0 && g.grips[0].bandCount > 0);
                // Compare same-source output in the common logical representation.
                check(Math.abs(f.grips[0].bands[0].frequencies[0] - g.grips[0].bands[0].frequencies[0]) <= 1);
                check(Math.abs(f.grips[0].bands[0].amplitudes[2] - g.grips[0].bands[0].amplitudes[2]) <= 1);
            }
        }
        System.out.println("Profile G and F same-input route comparison passed.");
    }

    private static byte[] capture(SensaHdCapabilities caps, boolean universal) {
        List<byte[]> reports = new ArrayList<>();
        PcmPlayback.Writer writer = report -> { reports.add(report.clone()); return report.length; };
        PcmPlayback.Result result = universal ? SensaHdPlayback.playUniversal(caps, (pcm,n) -> {
            for (int i = 0; i < caps.mode.pairs(); i++) pcm[2*i] = (short)(24000*Math.sin(2*Math.PI*180*(n*caps.mode.pairs()+i)/4000.0));
        }, 4, new SlotClock(), writer, new PcmPlayback.Stop(), (n,a,b) -> {}) :
                SensaHdPlayback.play(caps.mode, (pcm,n) -> {
                    for (int i = 0; i < caps.mode.pairs(); i++) pcm[2*i] = (short)(24000*Math.sin(2*Math.PI*180*(n*caps.mode.pairs()+i)/4000.0));
                }, 4, new SlotClock(), writer, new PcmPlayback.Stop(), (n,a,b) -> {});
        check(result.error == null && result.completed == 4);
        return reports.get(2);
    }

    private static void playback(Mode mode, int side) {
        List<byte[]> frames = new ArrayList<>();
        SlotClock clock = new SlotClock();
        PcmPlayback.Result result = SensaHdPlayback.play(mode, (pcm, n) -> {
            for (int i = 0; i < mode.pairs(); i++)
                pcm[i*2+side] = (short)(31500*Math.sin(i*Math.PI/10));
        }, 5, clock, report -> {
            frames.add(report.clone());
            return report.length;
        }, new PcmPlayback.Stop(), (n,a,b) -> {});
        check(result.error == null && result.completed == 5 && result.stopWrites == 1);
        check(result.firstFrameNs == mode.periodMs*1_000_000L);
        check(result.lastFrameNs-result.firstFrameNs == mode.periodMs*4_000_000L);
        check(Arrays.equals(frames.get(0),frames.get(6)));
        byte[] packet = frames.get(5);
        check(packet.length == (mode == Mode.ULTRA ? 20 : 64));
        SensaExtendedReport.Frame decoded = SensaExtendedReport.decode(packet);
        check(decoded.duration == mode.duration && decoded.grips[side].bandCount > 0);
        check(decoded.grips[side].bands[0].amplitudes[2] > 50);
        for (SensaExtendedReport.Grip grip : decoded.grips) check(grip.transientCount == 0);
        for (int i=0;i<decoded.grips[1-side].bandCount;i++)
            for (int level : decoded.grips[1-side].bands[i].amplitudes) check(level == 0);
    }

    private static void check(boolean condition) { if (!condition) throw new AssertionError(); }
}
