package dev.kishilab.diagnostics;

import java.util.Arrays;

/** Relative low/mid/high output trims for independent grips. Values are
 * intentionally attenuation-only and cannot override existing USB limits.
 * Identity has no processing or storage side effect. */
public final class CalibrationCurve {
    private final int[] gains;
    public static final CalibrationCurve IDENTITY=new CalibrationCurve(new int[]{100,100,100,100,100,100});
    public CalibrationCurve(int[] values){
        if(values==null||values.length!=6)throw new IllegalArgumentException("Expected six gain values.");
        gains=values.clone();
        for(int g:gains)if(g<80||g>100)throw new IllegalArgumentException("Calibration gain must be 80–100%.");
    }
    public int gain(int side,int band){return gains[side*3+band];}
    public boolean identity(){for(int g:gains)if(g!=100)return false;return true;}
    public String encode(){
        return "1:"+gains[0]+","+gains[1]+","+gains[2]+","+gains[3]+","+gains[4]+","+gains[5];
    }
    public static CalibrationCurve decode(String text){
        if(text==null||text.length()>40||!text.startsWith("1:"))throw new IllegalArgumentException("Invalid calibration record.");
        String[] v=text.substring(2).split(",",-1);
        if(v.length!=6)throw new IllegalArgumentException("Invalid calibration dimensions.");
        int[] a=new int[6];for(int i=0;i<a.length;i++)a[i]=Integer.parseInt(v[i]);
        return new CalibrationCurve(a);
    }
    /** Causal complementary three-region trim at the existing 4 kHz
     * front end. Independent states, no per-sample allocations; identity
     * bypasses it completely. These are broad regions, not tuned motor curves. */
    public static final class Filter {
        private final CalibrationCurve curve;
        private final double slow,fast;
        private final double[] low=new double[2],middle=new double[2];
        Filter(CalibrationCurve curve,int rate){
            if(rate<1000||rate>48000)throw new IllegalArgumentException("Invalid rate.");
            this.curve=curve;slow=1-Math.exp(-2*Math.PI*100/rate);fast=1-Math.exp(-2*Math.PI*180/rate);
        }
        public short process(short sample,int side){
            double x=sample;
            low[side]+=slow*(x-low[side]);middle[side]+=fast*(x-middle[side]);
            double corrected=(low[side]*curve.gain(side,0)+(middle[side]-low[side])*curve.gain(side,1)
                +(x-middle[side])*curve.gain(side,2))*.01;
            return (short)Math.max(Short.MIN_VALUE,Math.min(Short.MAX_VALUE,Math.round(corrected)));
        }
        public void reset(){Arrays.fill(low,0);Arrays.fill(middle,0);}
    }
    public Filter newFilter(int rate){return identity()?null:new Filter(this,rate);}
}
