package dev.kishilab.diagnostics;

import java.io.IOException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** Exercises production Profile G analysis, quantization and the V2 PCM adapter. */
public final class SensaPcmPreviewTests {
    private static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }

    public static void main(String[] args) {
        for (SensaPreviewTarget target : SensaPreviewTarget.values()) {
            SensaPcmPreview preview = new SensaPcmPreview(target);
            int pairs = preview.pairs();
            short[] input = new short[2 * pairs], output = new short[input.length];
            double left = 0, right = 0, cross = 0;
            for (int slot = 0; slot < 20; slot++) {
                for (int i = 0; i < pairs; i++) {
                    int t = slot * pairs + i;
                    input[2 * i] = (short)Math.round(16000 * Math.sin(2 * Math.PI * 110 * t / 4000));
                    input[2 * i + 1] = (short)Math.round(9000 * Math.sin(2 * Math.PI * 295 * t / 4000));
                }
                preview.render(input, output, true);
                if (slot >= 5) for (int i = 0; i < pairs; i++) {
                    left += output[2 * i] * (double)output[2 * i];
                    right += output[2 * i + 1] * (double)output[2 * i + 1];
                    cross += output[2 * i] * (double)output[2 * i + 1];
                }
            }
            check(left > right && right > 0, target + " lost independent grip levels: " + left + ", " + right);
            check(Math.abs(cross) < .15 * Math.sqrt(left * right), target + " mixed the grips");
            Arrays.fill(input, (short)0);
            preview.render(input, output, false);
            for (short sample : output) check(sample == 0, target + " emitted stale PCM");
            for (int i = 0; i < pairs; i++) input[2 * i] = (short)(20000 * Math.sin(2 * Math.PI * 170 * i / 4000));
            preview.render(input, output, false);
            for (int i = 0; i < pairs; i++) check(output[2 * i + 1] == 0, target + " leaked into right grip");
        }
        precisionAndMeter();
        weakClosePair();
        playback(false);
        playback(true);
        for (SensaPreviewTarget target : SensaPreviewTarget.values()) liveRecovery(target);
        System.out.println("Profile G V2 PCM preview tests passed.");
    }

    private static void weakClosePair() {
        int strongPairs = 0;
        double strongRatio = 0;
        for (double scale : new double[]{1, .1, .02, .01}) {
            SensaSpectralRenderer renderer = new SensaSpectralRenderer();
            SensaPcmPreview preview = new SensaPcmPreview(SensaPreviewTarget.V2);
            short[] pcm = new short[80], output = new short[80];
            double[] frequencies = new double[3];
            int both = 0;
            double inputEnergy = 0, outputEnergy = 0;
            for (int slot = 0; slot < 60; slot++) {
                for (int t = 0; t < 40; t++) {
                    int k = slot * 40 + t;
                    pcm[2*t] = (short)Math.round(32768*scale*(.24*Math.sin(2*Math.PI*173.2*k/4000+.4)
                            +.20*Math.sin(2*Math.PI*180.2*k/4000+1.3)));
                }
                Arrays.fill(frequencies, 0);
                renderer.analyzeReference(pcm, new SensaSpectralRenderer.Analysis() {
                    public void carrier(int s, int b, int pt, double a, double hz) {
                        if (s == 0 && pt == 0 && a > 0) frequencies[b] = hz;
                    }
                    public void impulse(int s, double seconds, double a) { }
                });
                preview.render(pcm, output, true);
                if (slot < 4) continue;
                int a = -1, b = -1;
                for (int j = 0; j < 3; j++) {
                    if (Math.abs(frequencies[j]-173.2) <= 3.5) a = j;
                    if (Math.abs(frequencies[j]-180.2) <= 3.5) b = j;
                }
                if (a >= 0 && b >= 0 && a != b) both++;
                for (int t = 0; t < 40; t++) {
                    inputEnergy += pcm[2*t] * (double)pcm[2*t];
                    outputEnergy += output[2*t] * (double)output[2*t];
                    check(output[2*t+1] == 0, "V2 weak close pair crossed grips");
                }
            }
            double ratio = Math.sqrt(outputEnergy/inputEnergy);
            if (scale == 1) { strongPairs = both; strongRatio = ratio; check(both >= 44, "Strong close-pair control failed"); }
            else {
                check(both >= strongPairs-1, "Weak close-pair fit lost distinct tones at scale " + scale);
                check(Math.abs(ratio-strongRatio) < .07, "Weak close-pair level diverged from strong control");
            }
            check(preview.clippedSamples() == 0, "V2 close-pair output clipped");
            System.out.println("V2 close-pair scale=" + scale + " distinct=" + both + "/56 RMS ratio=" + ratio);
        }
    }
    private static void precisionAndMeter() {
        int priorPeak = -1;
        for (int strength : new int[]{0,32,64,128,200,259,500,16000,32767}) {
            short[] samples = new short[4000];
            for (int i = 0; i < samples.length / 2; i++)
                samples[2*i] = (short)Math.round(strength * Math.sin(2*Math.PI*143*i/4000+.817));
            PcmClip clip = new PcmClip(samples, strength, strength, 1, 4000, null);
            final long[] now = {0};
            PcmPlayback.Clock clock = new PcmPlayback.Clock() {
                public long now() {return now[0];}
                public void waitUntil(long due, PcmPlayback.Stop stop) { now[0] = due; }
            };
            PcmPlayback.takePeaks();
            long[] previous = {0}; int[] count={0}, peak={0};
            PcmPlayback.Result result = SensaPcmPreviewPlayback.play(SensaPreviewTarget.V2, clip, null, clock, bytes -> {
                long actual = PcmPlayback.takePeaks();
                if (!Boolean.getBoolean("hb.alpha3.baseline")) check(actual == previous[0], "Meter differs from previous successful V2 packet at " + strength + ", " + count[0]);
                short[] pcm = new short[24];
                for (int i=0;i<24;i++) pcm[i]=(short)((bytes[10+2*i]&255)|(bytes[11+2*i]<<8));
                check((int)PcmStrength.stereoPeaks(pcm,0,24)==0,"Opposite grip is not silent");
                previous[0] = PcmStrength.stereoPeaks(pcm,0,24);
                if (count[0]++ > 20) peak[0] = Math.max(peak[0], (int)(previous[0]>>>32));
                return bytes.length;
            }, new PcmPlayback.Stop(), (a,b,c)->{});
            check(result.error==null && result.stopWrites==3, "V2 reference playback failed: "+result.error);
            if (!Boolean.getBoolean("hb.alpha3.baseline")) {
                check(strength == 0 ? peak[0] == 0 : Math.abs(peak[0]-strength)<=Math.max(3, strength*.06),
                    "V2 digital output should follow input without a 6-bit floor: "+strength+" -> "+peak[0]);
                check(peak[0]>=priorPeak,"V2 digital strength is nonmonotonic");
            }
            priorPeak=peak[0];
            System.out.println("V2 output PCM peak: input="+strength+" emitted="+peak[0]+" clipped="+result.previewClippedSamples);
        }
        // An incomplete write must never publish a peak. Stop cleanup is still attempted.
        short[] strong = new short[400];
        for (int i=0;i<strong.length/2;i++) strong[2*i]=(short)(14000*Math.sin(2*Math.PI*200*i/4000));
        PcmPlayback.takePeaks();
        int[] writes = {0}; final long[] time={0};
        PcmPlayback.Result failed=SensaPcmPreviewPlayback.play(SensaPreviewTarget.V2,new PcmClip(strong,14000,14000,1,4000,null),null,
            new PcmPlayback.Clock(){ public long now(){return time[0];} public void waitUntil(long d,PcmPlayback.Stop stop){time[0]=d;} },
            bytes->{ int index=++writes[0]; if(index==2)return bytes.length-1;
                check(PcmPlayback.takePeaks()==0,"Unconfirmed packet updated meter");return bytes.length; },
            new PcmPlayback.Stop(),(a,b,c)->{});
        check(failed.error!=null && failed.stopWrites==3,"Short write was not safely stopped");
    }

    private static void liveRecovery(SensaPreviewTarget target) {
        LivePcmBuffer live = new LivePcmBuffer(null, () -> 0L);
        short[] source = new short[2 * 1920]; // 40 ms of incoming 48 kHz stereo.
        for (int i = 0; i < source.length / 2; i++) {
            source[2*i] = (short)(18000 * Math.sin(2 * Math.PI * 130 * i / 48000));
            source[2*i+1] = (short)(9000 * Math.sin(2 * Math.PI * 280 * i / 48000));
        }
        live.submit(source);
        final long[] now = {0};
        PcmPlayback.Clock clock = new PcmPlayback.Clock() {
            public long now() { return now[0]; }
            public void waitUntil(long deadline, PcmPlayback.Stop stop) { now[0] = Math.max(now[0], deadline); }
        };
        PcmPlayback.Stop stop = new PcmPlayback.Stop();
        List<byte[]> writes = new ArrayList<byte[]>();
        PcmPlayback.Result result = SensaPcmPreviewPlayback.play(target, null, live, clock, bytes -> {
            writes.add(bytes.clone());
            if (writes.size() == 2) now[0] += 40_000_000L;
            if (writes.size() == 3) live.submit(source);
            if (writes.size() == 7) stop.request(now[0]);
            return bytes.length;
        }, stop, (count, first, last) -> { });
        byte[] silence = HyperSenseProtocol.silentFrame();
        check(result.error == null && result.stopWrites == 3, target + " failed live recovery");
        check(Arrays.equals(writes.get(2), silence), target + " failed to silence a missed deadline");
        check(!Arrays.equals(writes.get(1), silence), target + " did not start live output");
        check(!Arrays.equals(writes.get(4), silence), target + " did not resume live output");
        check(Arrays.equals(writes.get(writes.size()-1), silence), target + " failed stop silence");
        live.close();
    }

    private static void playback(boolean fail) {
        short[] samples = new short[400];
        for (int i = 0; i < samples.length / 2; i++)
            samples[2 * i] = (short)(15000 * Math.sin(2 * Math.PI * 120 * i / 4000));
        PcmClip clip = new PcmClip(samples, 15000, 15000, 1, 4000, null);
        final long[] now = {0};
        PcmPlayback.Clock clock = new PcmPlayback.Clock() {
            public long now() { return now[0]; }
            public void waitUntil(long deadline, PcmPlayback.Stop stop) { now[0] = Math.max(now[0], deadline); }
        };
        List<byte[]> writes = new ArrayList<byte[]>();
        PcmPlayback.Result result = SensaPcmPreviewPlayback.play(SensaPreviewTarget.PRO, clip, null, clock, bytes -> {
            writes.add(bytes.clone());
            if (fail && writes.size() == 3) throw new IOException("short transfer");
            return bytes.length;
        }, new PcmPlayback.Stop(), (count, first, last) -> { });
        check(result.planned == 17, "Native packet count changed.");
        check(fail ? result.error != null : result.error == null, "Unexpected playback outcome.");
        check(result.stopWrites == 3, "Stop silence was not attempted.");
        byte[] silence = HyperSenseProtocol.silentFrame();
        check(Arrays.equals(writes.get(0), silence), "Missing startup silence.");
        check(Arrays.equals(writes.get(writes.size() - 1), silence), "Missing stop silence.");
        for (byte[] packet : writes) check(packet.length == 64 && packet[0] == 0x55 && packet[9] == 0x79,
                "Preview sent a non-V2 report.");
    }
}
