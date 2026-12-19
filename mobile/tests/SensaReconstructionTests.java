package dev.kishilab.diagnostics;

/** Regression checks for the encoded, eventless reconstruction paths. */
public final class SensaReconstructionTests {
    public static void main(String[] args) {
        closePair();
        weakRepeatedImpacts();
        movingCarrier();
        System.out.println("Sensa reconstruction regression tests passed");
    }

    private static void movingCarrier() {
        SensaSpectralRenderer renderer = new SensaSpectralRenderer();
        SensaExtendedReport.Frame frame = new SensaExtendedReport.Frame(10);
        short[] pcm = new short[80];
        double error = 0;
        for (int slot = 0; slot < 60; slot++) {
            for (int i = 0; i < 40; i++) {
                double t = (slot * 40 + i) / 4000.0;
                pcm[2*i] = (short)Math.round(19000 * Math.sin(2*Math.PI*t*(60+250*t)));
            }
            renderer.render(pcm, frame);
            if (slot >= 4) error += Math.abs(SensaSpectralRenderer.hertz(
                    frame.grips[0].bands[0].frequencies[0]) - (60+5*(slot+.5)));
        }
        if (error / 56 > 2) throw new AssertionError("Moving carrier error: " + error / 56);
    }

    private static void closePair() {
        SensaSpectralRenderer renderer = new SensaSpectralRenderer();
        SensaExtendedReport.Frame frame = new SensaExtendedReport.Frame(10);
        short[] pcm = new short[80];
        int matched = 0, count = 0;
        for (int slot = 0; slot < 60; slot++) {
            for (int i = 0; i < 40; i++) {
                double t = (slot * 40 + i) / 4000.0;
                pcm[2*i] = (short)(32768 * (.24*Math.sin(2*Math.PI*173.2*t + .4)
                    + .20*Math.sin(2*Math.PI*180.2*t + 1.3)));
            }
            renderer.render(pcm, frame, false);
            if (slot < 4) continue;
            SensaExtendedReport.Grip grip = frame.grips[0];
            for (int b = 0; b < grip.bandCount; b++) for (int p = 0; p < 4; p++) {
                double hz = SensaSpectralRenderer.hertz(grip.bands[b].frequencies[p]);
                if (Math.min(Math.abs(hz-173.2), Math.abs(hz-180.2)) <= 5) matched++;
                count++;
            }
            if (frame.grips[1].bandCount != 0) throw new AssertionError("Stereo isolation");
        }
        if (count < 400 || matched < .90 * count) throw new AssertionError("Close carrier tracking");
    }

    private static void weakRepeatedImpacts() {
        SensaSpectralRenderer renderer = new SensaSpectralRenderer();
        SensaExtendedReport.Frame frame = new SensaExtendedReport.Frame(10);
        short[] pcm = new short[80];
        double expected = 0, encoded = 0;
        for (int slot = 0; slot < 200; slot++) {
            for (int i = 0; i < 40; i++) {
                int sample = (slot * 40 + i) % 137 == 23 ? 1310 : 0;
                pcm[2*i] = (short)sample;
                expected += 2.0 * sample * sample * 63 * 63 / (10 * 32768.0 * 32768.0);
            }
            renderer.render(pcm, frame, false);
            for (int b = 0; b < frame.grips[0].bandCount; b++)
                for (int a : frame.grips[0].bands[b].amplitudes) encoded += a * a;
        }
        double ratio = Math.sqrt(encoded / expected);
        if (ratio < .85 || ratio > 1.15) throw new AssertionError("Weak impact energy: " + ratio);
    }
}
