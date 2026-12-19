package dev.kishilab.diagnostics;

import java.util.Locale;

/**
 * Offline only. Can a same-slot sinusoid recurrence reduce the 40 ms fit's
 * tracking lag? Deliberately include counterexamples to the single-tone model.
 */
public final class CarrierTracking {
    private static final int RATE = SensaSpectralRenderer.RATE;
    private static final int N = SensaSpectralRenderer.SLOT_PAIRS;

    // x[n-k]+x[n+k] = 2 cos(k*w) x[n]. Remain below the first cosine fold.
    private static int estimate(short[] pcm, int side, int fallback) {
        int k = 4;
        double energy = 0, projection = 0, power = 0;
        for (int i = k; i < N-k; i++) {
            int j = 2*i + side;
            double x = pcm[j], y = pcm[j-2*k] + pcm[j+2*k];
            energy += x*x;
            projection += x*y;
            power += y*y;
        }
        if (energy == 0) return fallback;
        double c = projection / energy;
        // Reject poor predictions and implausible jumps, including most mixtures.
        if (Math.abs(c) > 2 || power - c*projection > .002*energy) return fallback;
        double hz = Math.acos(c/2)*RATE/(2*Math.PI*k);
        int code = (int)Math.round((hz-30)*127/370);
        return code >= 0 && code <= 127 && Math.abs(code-fallback) <= 5 ? code : fallback;
    }

    public static void main(String[] args) {
        run("steady", 0, 0, 0);
        run("glide", 500, 0, 0);
        run("mixture", 500, 3500, 0);
        run("nearby partial", 500, 1500, 0);
        run("DC offset", 500, 0, 1500);
    }

    private static void run(String name, int speed, int partial, int bias) {
        SensaSpectralRenderer fit = new SensaSpectralRenderer();
        SensaExtendedReport.Frame frame = new SensaExtendedReport.Frame(10);
        short[] pcm = new short[2*N];
        double before = 0, after = 0;
        int changed = 0, worse = 0, count = 0;
        for (int phase = 0; phase < 8; phase++) {
            fit.reset();
            for (int slot = 0; slot < 60; slot++) {
                for (int side = 0; side < 2; side++) {
                    double start = side == 0 ? 60 : 360;
                    double slope = side == 0 ? speed : -speed;
                    for (int i = 0; i < N; i++) {
                        double t = (slot*N+i)/(double)RATE;
                        double angle = 2*Math.PI*(start*t + slope*t*t/2) + phase*Math.PI/4;
                        double extra = partial == 1500 ? angle + 2*Math.PI*18*t : 2*Math.PI*220*t;
                        pcm[2*i+side] = (short)Math.round(16000*Math.sin(angle)+partial*Math.cos(extra)+bias);
                    }
                }
                fit.render(pcm, frame);
                if (slot < 4) continue;
                for (int side = 0; side < 2; side++) {
                    double target = (side == 0 ? 60 : 360) + (side == 0 ? speed : -speed)*(slot+.5)*.01;
                    if (frame.grips[side].bandCount == 0) throw new AssertionError("Missing carrier");
                    int code = frame.grips[side].bands[0].frequencies[0];
                    int candidate = estimate(pcm, side, code);
                    double a = Math.abs(SensaSpectralRenderer.hertz(code)-target);
                    double b = Math.abs(SensaSpectralRenderer.hertz(candidate)-target);
                    before += a;
                    after += b;
                    if (candidate != code) changed++;
                    if (b > a) worse++;
                    count++;
                }
            }
        }
        System.out.printf(Locale.ROOT,"%s (%d): MAE %.3f -> %.3f Hz, changed %d, worse %d%n",
                name, count, before/count, after/count, changed, worse);
    }
}
