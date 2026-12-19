package dev.kishilab.diagnostics;

import java.security.MessageDigest;
import java.util.Locale;
import java.util.Random;

/** Independent deterministic signals for comparing the released and current G encoder. */
public final class CompareUniversal {
    private static final String[] SIGNALS = {"texture", "chirp", "close", "chord", "impacts", "weak_hits", "noise", "switch"};
    private static final int RATE = 4000, PAIRS = 2400;

    private static short[] signal(int kind, int seed) {
        Random random = new Random(seed);
        double f = 48 + random.nextDouble() * 270, g = 42 + random.nextDouble() * 340;
        double phase = random.nextDouble() * 6, other = random.nextDouble() * 6, noise = 0;
        short[] pcm = new short[PAIRS * 2];
        for (int i = 0; i < PAIRS; i++) {
            double t = i / (double)RATE, a, b;
            noise = .72 * noise + .28 * (2 * random.nextDouble() - 1);
            switch (kind) {
                case 0:
                    a = .48 * (.7 + .3 * Math.sin(2*Math.PI*7.3*t)) * Math.sin(2*Math.PI*f*t + phase);
                    b = .31 * Math.sin(2*Math.PI*g*t + other); break;
                case 1:
                    a = .52 * Math.sin(2*Math.PI*(f*t + 270*t*t) + phase);
                    b = .26 * Math.sin(2*Math.PI*(g*t - 95*t*t) + other); break;
                case 2:
                    a = .26 * Math.sin(2*Math.PI*f*t + phase) + .20 * Math.sin(2*Math.PI*(f+6.7)*t + other);
                    b = -.55 * a; break;
                case 3:
                    a = .21*Math.sin(2*Math.PI*f*t+phase) + .18*Math.sin(2*Math.PI*g*t+other)
                        + .12*Math.sin(2*Math.PI*317.3*t);
                    b = .32*Math.sin(2*Math.PI*(g+11)*t+other); break;
                case 4:
                case 5:
                    int interval = kind == 4 ? 137 + seed % 19 : 91 + seed % 13;
                    int age = (i + seed % interval) % interval;
                    double env = age < 15 ? Math.exp(-age / 3.1) : 0;
                    a = (kind == 4 ? .72 : .048) * env * Math.cos(2*Math.PI*170*age/RATE);
                    b = (kind == 4 ? .38 : .026) * env * Math.sin(2*Math.PI*240*age/RATE+.8); break;
                case 6:
                    a = .70 * noise;
                    b = .17 * (2*random.nextDouble()-1); break;
                default:
                    int block = (i / (120 + seed % 27)) % 4;
                    a = block == 0 || block == 2 ? .48*Math.sin(2*Math.PI*(block == 0 ? f : g)*t+phase) : 0;
                    b = block == 1 || block == 3 ? .38*Math.sin(2*Math.PI*(block == 1 ? g : f)*t+other) : 0;
            }
            pcm[2*i] = (short)Math.round(32767*a);
            pcm[2*i+1] = (short)Math.round(32767*b);
        }
        return pcm;
    }

    public static void main(String[] args) throws Exception {
        System.out.println("version,route,signal,clips,phase_fit_nrmse,phase_fit_rms_ratio,wire_sha256");
        for (SensaHdProtocol.Route route : SensaHdProtocol.Route.values()) {
            SensaHdCapabilities caps = SensaHdCapabilities.forApprovedRoute(route);
            for (int kind = 0; kind < SIGNALS.length; kind++) {
                double error = 0, energy = 0, output = 0;
                MessageDigest hash = MessageDigest.getInstance("SHA-256");
                for (int trial = 0; trial < 8; trial++) {
                    short[] pcm = signal(kind, 91237 + trial * 101 + kind * 701);
                    SensaUniversalProvider provider = new SensaUniversalProvider(caps);
                    byte[] wire = new byte[64];
                    int pairs = caps.mode.pairs();
                    short[] slot = new short[2*pairs];
                    for (int start = 0; start + pairs <= PAIRS; start += pairs) {
                        System.arraycopy(pcm, 2*start, slot, 0, slot.length);
                        provider.render(slot, true);
                        provider.encode(wire);
                        hash.update(wire);
                        SensaExtendedReport.Frame frame = SensaExtendedReport.decode(wire);
                        for (int side = 0; side < 2; side++) {
                            double[] score = AuditStress.toneError(pcm, start, pairs, side, frame.grips[side], true);
                            error += score[0]; energy += score[1]; output += score[2];
                        }
                    }
                }
                StringBuilder hex = new StringBuilder();
                for (byte b : hash.digest()) hex.append(String.format(Locale.ROOT, "%02x", b & 255));
                System.out.printf(Locale.ROOT, "%s,%s,%s,8,%.6f,%.6f,%s%n", args[0], route, SIGNALS[kind],
                        Math.sqrt(error/energy), Math.sqrt(output/energy), hex);
            }
        }
    }
}
