package dev.kishilab.diagnostics;

import static dev.kishilab.diagnostics.UniversalEffects.*;

public final class UniversalEffectsTests implements Sink {
    private int stops, submitted;
    private boolean fail;
    private double[] frame;

    public void submit(double[] effects, long slot) {
        if (fail) throw new IllegalStateException("Provider lost");
        submitted++;
        frame = effects.clone();
        for (int voice = 0; voice < VOICES; voice++) {
            int base = voice * STRIDE;
            for (int point = 0; point < VALUES; point += 2) {
                check(frame[base+point] == point*.00125, "time");
                check(frame[base+VALUES+point] == point*.00125, "pitch time");
                for (int offset : new int[]{1, VALUES+1}) {
                    double value = frame[base+point+offset];
                    check(value >= 0 && value <= 1, "normalized range");
                }
            }
        }
    }
    public void stop() { stops++; frame = null; }

    private boolean contains(int side, double frequency, double strength) {
        for (int i=side*3; i<side*3+3; i++) {
            int base = i*STRIDE;
            if (Math.abs(frame[base+9]-strength) < .035*strength &&
                    Math.abs(30+370*frame[base+VALUES+9]-frequency) < 4) return true;
        }
        return false;
    }

    private static void check(boolean result, String name) {
        if (!result) throw new AssertionError(name);
    }

    public static void main(String[] args) {
        UniversalEffectsTests monitor = new UniversalEffectsTests();
        short[] mix = new short[80];
        for (int i=0; i<40; i++) {
            double t = 2*Math.PI*i/40;
            mix[2*i] = (short)Math.round(16384*Math.sin(t)+8192*Math.sin(3*t));
            mix[2*i+1] = (short)Math.round(128*Math.sin(2*t));
        }
        try (UniversalEffects game = new UniversalEffects(monitor)) {
            for (int i=0; i<5; i++) game.accept(mix,i);
            check(monitor.contains(0,100,.5) && monitor.contains(0,300,.25), "two simultaneous partials");
            check(monitor.contains(1,200,128./32768), "quiet right grip below USB quantization");
            game.accept(new short[80],5);
            check(monitor.stops==1, "silence");
            short[] impact = new short[80];
            impact[24] = Short.MIN_VALUE;
            game.accept(impact,6);
            check(monitor.frame[26]==3 && monitor.frame[20]==.003 && monitor.frame[21]==1, "impact");
            game.accept(mix,8);
            check(monitor.stops==2, "discontinuity");
            try { game.accept(mix,8); throw new AssertionError("duplicate"); }
            catch (IllegalStateException expected) { check(monitor.stops==3,"stale frame"); }
            monitor.fail = true;
            try { game.accept(mix,9); throw new AssertionError("lost provider"); }
            catch (IllegalStateException expected) { check(monitor.stops==4,"cleanup"); }
            monitor.fail = false;
            game.accept(mix,10);
        }
        check(monitor.stops==5, "close");
        UniversalEffectsTests stream = new UniversalEffectsTests();
        short[] packet = new short[480];
        try (GamePcm pcm = new GamePcm(stream)) {
            for (int k=0; k<10; k++) {
                for (int i=0; i<240; i++) {
                    double t = (i+k*240)*2*Math.PI/48000;
                    packet[2*i] = (short)Math.round(24576*Math.sin(100*t));
                    packet[2*i+1] = (short)Math.round(16384*Math.sin(300*t));
                }
                pcm.submit(packet);
            }
            pcm.finish();
            check(stream.frame[21] < .02, "no large synthetic impact at FIR tail");
            check(stream.submitted==5 && stream.contains(0,100,.75) && stream.contains(1,300,.5),
                    "48 kHz record framing and FIR flush");
            pcm.submit(packet);
            pcm.cancel();
            pcm.finish();
            check(stream.submitted==5 && stream.stops==1, "no stale tail on cancellation");
        }
        System.out.println("Universal effect mix, transients, timeline, stop and recovery passed.");
    }
}
