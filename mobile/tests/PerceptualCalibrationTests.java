package dev.kishilab.diagnostics;

import static dev.kishilab.diagnostics.PerceptualCalibration.*;
import java.util.Arrays;

public final class PerceptualCalibrationTests {
    public static void main(String[] args){
        reliableFit();
        rejectUnreliable();
        uncertainNoSave();
        boundedPulse();
        filterSafetyAndParity();
        System.out.println("Adaptive pulse scheduling, weighted feedback, negative controls, safe trims and live/finite calibration passed.");
    }
    private static void check(boolean b,String msg){if(!b)throw new AssertionError(msg);}
    private static Result run(long seed,Confidence confidence){
        Session s=new Session(seed); Trial t;
        while((t=s.next())!=null){
            check(s.next().id==t.id,"current trial id stable");
            int rating=t.silent()||t.level<20?0:t.level<40?1:t.level<65?2:3;
            if(t.grip==Grip.LEFT&&t.frequency==140&&rating>=2)rating++;
            s.answer(t.id,rating,rating==0?Grip.NONE:t.grip,confidence);
            try{s.answer(t.id,rating,rating==0?Grip.NONE:t.grip,confidence);throw new AssertionError("duplicate response accepted");}
            catch(IllegalStateException expected){}
        }
        check(s.answered()<=TRIAL_LIMIT,"bounded trial count");
        return s.result();
    }
    private static void reliableFit(){
        Result r=run(19,Confidence.CERTAIN);check(r.usable,"reliable simulated answers rejected: "+r.message);
        check(r.curve.gain(0,1)<100,"known stronger band not corrected");
        check(r.curve.gain(1,1)==100,"reference grip modified");
        for(int i=0;i<2;i++)for(int j=0;j<3;j++)check(r.threshold(i,j)==20,"threshold discovery mismatch");
        check(CalibrationCurve.decode(r.curve.encode()).encode().equals(r.curve.encode()),"curve roundtrip");
        check(run(19,Confidence.SOMEWHAT).usable,"consistent somewhat-certain evidence should not require artificial certainty");
    }
    private static void rejectUnreliable(){
        Session s=new Session(1); Trial t;
        while((t=s.next())!=null)s.answer(t.id,t.silent()?3:2,t.silent()?Grip.LEFT:t.grip,Confidence.CERTAIN);
        check(s.state()==State.UNRELIABLE&&!s.result().usable&&s.result().curve.identity(),"repeated silence false positive accepted");
        Session wrong=new Session(3);
        while((t=wrong.next())!=null)wrong.answer(t.id,t.silent()?0:2,
            t.silent()?Grip.NONE:t.grip==Grip.LEFT?Grip.RIGHT:Grip.LEFT,Confidence.CERTAIN);
        check(wrong.state()==State.UNRELIABLE&&!wrong.result().usable,"direction contradictions accepted");
        Session repeat=new Session(7);
        java.util.Map<String,Integer> seen=new java.util.HashMap<>();
        while((t=repeat.next())!=null){
            String key=t.frequency+":"+t.level+":"+t.grip;
            int rating=t.silent()?0:seen.containsKey(key)?4:1;
            seen.put(key,rating);
            repeat.answer(t.id,rating,rating==0?Grip.NONE:t.grip,Confidence.CERTAIN);
        }
        check(repeat.state()==State.UNRELIABLE&&!repeat.result().usable,"contradictory repeats accepted");
    }
    private static void uncertainNoSave(){
        Result r=run(8,Confidence.UNCERTAIN);
        check(!r.usable&&r.curve.identity(),"uncertain-only evidence must not alter output");
        Session s=new Session(4);Trial t;
        while((t=s.next())!=null)s.answer(t.id,0,Grip.NONE,Confidence.CERTAIN);
        check(!s.result().usable,"no sensation must not invent a gain");
    }
    private static void boundedPulse(){
        Session s=new Session(5);Trial t;
        while((t=s.next())!=null){
            LocalHapticSource src=t.source();
            check(src.samples.length==PcmClip.RATE*300/1000*2,"pulse length not bounded");
            for(int i=0;i<src.samples.length;i+=2){
                check(Math.abs((int)src.samples[i])<=21300&&Math.abs((int)src.samples[i+1])<=21300,"pulse beyond limit");
                if(t.silent()||t.grip==Grip.RIGHT)check(src.samples[i]==0,"left leakage");
                if(t.silent()||t.grip==Grip.LEFT)check(src.samples[i+1]==0,"right leakage");
                if(i>=2*(PcmClip.RATE*120/1000))check(src.samples[i]==0&&src.samples[i+1]==0,"silence tail");
            }
            s.answer(t.id,t.silent()?0:2,t.grip,Confidence.CERTAIN);
        }
    }
    private static void filterSafetyAndParity(){
        CalibrationCurve curve=new CalibrationCurve(new int[]{82,90,100,100,80,85});
        try{CalibrationCurve.decode("1:100,200,100,100,100,100");throw new AssertionError("unbounded gain");}
        catch(IllegalArgumentException expected){}
        for(int hz:new int[]{35,70,100,140,180,220,300,400,800,1400}){
            CalibrationCurve.Filter f=curve.newFilter(4000);
            double a=0,b=0;
            for(int i=0;i<8000;i++){
                short x=(short)(14000*Math.sin(2*Math.PI*hz*i/4000));
                short y=f.process(x,0);short right=f.process((short)0,1);
                check(right==0,"crossed grips");
                if(i>=4000){a+=(double)x*x;b+=(double)y*y;}
            }
            check(b<=a*1.001,"unexpected energy amplification "+hz);
            f.reset();check(f.process((short)0,0)==0,"reset retained stale output");
        }
        short[] s=new short[2400];
        for(int i=0;i<s.length/2;i++)s[2*i]=(short)(12000*Math.sin(2*Math.PI*140*i/12000));
        PcmClip original=FirmwareNativePreview.prepare(LocalHapticSource.test(s),100,null);
        check(original.atCalibration(CalibrationCurve.IDENTITY)==original,"identity must be bit unchanged");
        check(original.atCalibration(curve).pairCount()==original.pairCount(),"finite length changed");
        long[] now={0};LivePcmBuffer before=new LivePcmBuffer(null,()->now[0]), after=new LivePcmBuffer(null,()->now[0]);
        after.setCalibration(curve);
        CalibrationCurve.Filter oracle=curve.newFilter(4000);
        short[] src=new short[480];
        for(int i=0;i<240;i++)src[2*i]=(short)(12000*Math.sin(2*Math.PI*140*i/48000));
        before.submit(src);after.submit(src);
        short[] raw=new short[24], adjusted=new short[24];
        before.read(raw);after.read(adjusted);
        for(int i=0;i<24;i++)check(oracle.process(raw[i],i&1)==adjusted[i],"live correction differs from same finite processing");
        before.discard();after.discard();after.read(adjusted);
        check(Arrays.equals(adjusted,new short[24]),"stopped calibration emitted stale data");
    }
}
