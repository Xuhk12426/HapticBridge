package dev.kishilab.diagnostics;

import com.github.unidbg.AndroidEmulator;
import com.github.unidbg.linux.android.AndroidEmulatorBuilder;
import com.github.unidbg.linux.android.AndroidResolver;
import java.io.File;

public final class HarProbe {
    static short[] tone(int slot, double left, double right) {
        short[] samples = new short[80];
        for (int i=0;i<40;i++) {
            double phase = (40*slot+i) * 2 * Math.PI / 4000;
            samples[2*i] = (short)(left * Math.sin(100*phase));
            samples[2*i+1] = (short)(right * Math.sin(300*phase));
        }
        return samples;
    }

    public static void main(String[] args) throws Exception {
        try (AndroidEmulator em = AndroidEmulatorBuilder.for64Bit().setProcessName("dev.hapticbridge.mobile").build()) {
            em.getMemory().setLibraryResolver(new AndroidResolver(23));
            em.loadLibrary(new File(args[0]));
            com.github.unidbg.Module game = em.loadLibrary(new File(args[1]));
            var data = em.getMemory().malloc(8*UniversalEffects.STRIDE*6,true).getPointer();
            var out = em.getMemory().malloc(16,true).getPointer();
            int[] updates = {0};
            if (game.callFunction(em,"game_start_offline").intValue()!=1) throw new AssertionError("Init");
            try (UniversalEffects author = new UniversalEffects(new UniversalEffects.Sink() {
                public void submit(double[] frame, long slot) {
                    data.write(0, frame, 0, frame.length);
                    int result = game.callFunction(em,"game_frame",data,(int)slot).intValue();
                    if (result < 1) throw new IllegalStateException("Frame rejected");
                    updates[0]+=result-1;
                }
                public void stop() { game.callFunction(em,"game_stop"); }
            })) {
                for (int i=0;i<12;i++) {
                    author.accept(tone(i,i<4?24576:0,i>=4 && i<8?16384:0),i);
                    for (int side=0;side<2;side++) {
                        if (game.callFunction(em,"game_read",side,out).intValue()!=1) throw new AssertionError("Output");
                        double amp=out.getDouble(0), hz=out.getDouble(8);
                        if (!Double.isFinite(amp) || !Double.isFinite(hz)) throw new AssertionError("Nonfinite");
                        boolean expected = i < 4 ? side == 0 : i < 8 && side == 1;
                        if (!expected && amp != 0) throw new AssertionError("Crosstalk or stuck effect");
                        if (expected && (i == 3 || i == 7)) {
                            if (Math.abs(hz - (side == 0 ? 100 : 300)) > 2 ||
                                    Math.abs(amp - (side == 0 ? .75 : .5)) > .02)
                                throw new AssertionError("Wrong clip");
                        }
                        System.out.printf("%d %d %.4f %.3f%n",i,side,out.getDouble(0),out.getDouble(8));
                    }
                }
                short[] transientPcm = new short[80];
                transientPcm[24]=Short.MIN_VALUE;
                author.accept(transientPcm,12);
                author.interrupt();
                if (updates[0] == 0) throw new AssertionError("No update");
                System.out.println("In-place updates: "+updates[0]);
            } finally { game.callFunction(em,"game_close"); }
        }
    }
}
