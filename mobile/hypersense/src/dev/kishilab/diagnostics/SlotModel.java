package dev.kishilab.diagnostics;

import java.util.Arrays;

/** Model selection on the current slot only. The long fit remains the mixture fallback. */
final class SlotModel {
    private final double[] pitch = new double[3], magnitude = new double[3];
    private final double[] cosine = new double[40], sine = new double[40];
    private final double[] sparseEnergyRemainder = new double[2];
    private double outputGain = 1;
    void setOutputGain(double gain) { outputGain = gain; if (gain == 0) reset(); }

    // Fit x[i-4]+x[i+4] = 2 cos(4w) x[i] + bias. No folding below 500 Hz.
    // Independently verify the entire waveform against the recovered sinusoid plus DC.
    private boolean fit(short[] pcm, int start, int part) {
        double x=0, y=0, xx=0, xy=0;
        for (int i=start+8; i<start+72; i+=2) {
            double a=pcm[i], b=pcm[i-8]+pcm[i+8];
            x+=a;
            y+=b;
            xx+=a*a;
            xy+=a*b;
        }
        double energy=xx-x*x/32;
        if (energy<=0) return false;
        double angle=Math.acos((xy-x*y/32)/(2*energy))/4;
        double hz=angle*4000/(2*Math.PI);
        if (!(hz>=29 && hz<=401)) return false;
        double mean=0, dc=0;
        for (int i=0; i<40; i++) {
            mean+=pcm[start+2*i];
            dc+=cosine[i]=Math.cos(angle*(i-19.5));
            sine[i]=Math.sin(angle*(i-19.5));
        }
        double cc=0, ss=0, cx=0, sx=0, total=0;
        for (int i=0; i<40; i++) {
            double a=pcm[start+2*i]-mean/40, c=cosine[i]-dc/40, s=sine[i];
            cc+=c*c;
            ss+=s*s;
            cx+=a*c;
            sx+=a*s;
            total+=a*a;
        }
        if (total-cx*cx/cc-sx*sx/ss > .0005*total) return false;
        pitch[part]=hz;
        magnitude[part]=Math.hypot(cx/cc,sx/ss);
        return true;
    }

    boolean apply(short[] pcm, int side, SensaExtendedReport.Grip grip) {
        int parts=pcm.length/80;
        for (int i=0; i<parts; i++)
            if (!fit(pcm,side+80*i,i)) return false;
        // A single pitch per report cannot represent an abrupt intra-slot jump.
        if (parts==3 && (Math.abs(pitch[0]-pitch[2])>18 ||
                Math.abs(pitch[0]+pitch[2]-2*pitch[1])>4)) return false;
        SensaExtendedReport.Band band=grip.bands[0];
        int code=(int)Math.round((pitch[parts/2]-30)*127/370);
        Arrays.fill(band.frequencies,code);
        grip.bandCount=grip.transientCount=0;
        for (int p=0; p<4; p++) {
            // Average overlapping 10 ms estimates into four equal envelope intervals.
            double a=0;
            for (int i=p*parts; i<(p+1)*parts; i++) a+=magnitude[i/4];
            band.amplitudes[p]=PcmStrength.codeForPeak(a/parts * outputGain, SensaHdProtocol.MAX_AMPLITUDE);
            if (band.amplitudes[p]>0) grip.bandCount=1;
        }
        sparseEnergyRemainder[side]=0;
        return true;
    }

    boolean hasTonalSegment(short[] pcm, int side) {
        for (int start=0; start+80<=pcm.length; start+=80)
            if (fit(pcm, side+start, 0)) return true;
        return false;
    }

    double middlePitch(int pairs) { return pitch[pairs / 40 / 2]; }

    // This slot fit has already passed the waveform recurrence and residual
    // checks. Keep the actual magnitude until V2's final PCM16 conversion.
    void emitReference(int side, int pairs, SensaSpectralRenderer.Analysis analysis) {
        int parts = pairs / 40;
        double hz = Math.max(30, Math.min(400, pitch[parts / 2]));
        for (int p = 0; p < 4; p++) {
            double a = 0;
            for (int i = p * parts; i < (p + 1) * parts; i++) a += magnitude[i / 4];
            analysis.carrier(side, 0, p, a / parts / PcmStrength.FULL_SCALE, hz);
        }
    }

    // Eventless routes have four amplitude keys. Carry quantization error in
    // squared amplitude so weak repeated hits retain their aggregate energy.
    boolean sparse(short[] pcm, int side, SensaExtendedReport.Grip grip) {
        double peak=0, sum=0;
        for (int i=side; i<pcm.length; i+=2) {
            double a=pcm[i];
            peak=Math.max(peak,Math.abs(a));
            sum+=a*a;
        }
        if (peak*peak*40<=16*sum) { if (sum>0) sparseEnergyRemainder[side]=0; return false; }
        SensaExtendedReport.Band band=grip.bands[0];
        Arrays.fill(band.frequencies,24);
        grip.bandCount=0;
        int width=pcm.length/8;
        for (int p=0; p<4; p++) {
            double power=0;
            for (int j=0; j<width; j++) {
                double x=pcm[side+2*(p*width+j)];
                power+=x*x;
            }
            if (power==0) { band.amplitudes[p]=0; continue; }
            if (outputGain == 0) { band.amplitudes[p]=0; sparseEnergyRemainder[side]=0; continue; }
            double target=2*power*63*63/(width*32768.0*32768.0)*outputGain*outputGain+sparseEnergyRemainder[side];
            target=Math.min(63*63, target);
            int low=(int)Math.sqrt(Math.max(0,target)), high=Math.min(63,low+1);
            int code=target-low*low < high*high-target ? low : high;
            band.amplitudes[p]=code;
            sparseEnergyRemainder[side]=target-code*code;
            if (code>0) grip.bandCount=1;
        }
        return true;
    }

    void reset() {
        Arrays.fill(sparseEnergyRemainder,0);
    }
}
