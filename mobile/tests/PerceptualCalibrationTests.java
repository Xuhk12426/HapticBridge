package dev.kishilab.diagnostics;

import static dev.kishilab.diagnostics.PerceptualCalibration.*;
import java.util.Arrays;

public final class PerceptualCalibrationTests {
    public static void main(String[] args){
        reliableFit();
        rejectUnreliable();
        uncertainNoSave();
        independentLocationConfidence();
        mappedLocations();
        stagedFeedback();
        boundedPulse();
        filterSafetyAndParity();
        SpatialProviderAudit.calibrationProfiles();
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
    private static void independentLocationConfidence(){
        Session unsure=new Session(38); Trial t;
        while((t=unsure.next())!=null){
            int rating=t.silent()||t.level<20?0:t.level<40?1:t.level<65?2:3;
            if(t.grip==Grip.LEFT&&t.frequency==140&&rating>=2)rating++;
            Grip felt=rating==0?Grip.NONE:t.grip==Grip.LEFT?Grip.RIGHT:Grip.LEFT;
            unsure.answer(t.id,rating,felt,Confidence.CERTAIN,Confidence.UNCERTAIN);
        }
        Result r=unsure.result();
        check(r.usable&&r.curve.gain(0,1)<100,"uncertain location must not erase confident strength evidence");
        check(r.locationConfirmed==0&&r.locationUncertain>0&&r.directionConflicts==0,"uncertain location counted as verified or contradictory");
        Session cross=new Session(39);
        while((t=cross.next())!=null){
            int rating=t.silent()?0:2;
            cross.answer(t.id,rating,rating==0?Grip.NONE:t.grip==Grip.LEFT?Grip.RIGHT:Grip.LEFT,
                Confidence.UNCERTAIN,Confidence.CERTAIN);
        }
        check(cross.state()==State.UNRELIABLE&&!cross.result().usable,"confident wrong locations must pause even when intensity unclear");
        Session locationOnly=new Session(40);
        while((t=locationOnly.next())!=null){
            int rating=t.silent()?0:2;
            locationOnly.answer(t.id,rating,rating==0?Location.NONE:t.grip==Grip.LEFT?Location.LEFT_STICK:
                t.grip==Grip.RIGHT?Location.BUTTON_Y:Location.BOTH,Confidence.UNCERTAIN,Confidence.CERTAIN);
        }
        Result locationReport=locationOnly.result();
        check(!locationReport.usable&&locationReport.perceivedLocation(0,1)==Location.LEFT_STICK&&
              locationReport.perceivedLocation(1,1)==Location.BUTTON_Y,"certain location must remain independent from uncertain strength; don't save intensity");
        Result matched=run(19,Confidence.CERTAIN);
        check(matched.locationConfirmed>0&&matched.locationMatches==matched.locationConfirmed,"location count mismatch");
    }
    private static void mappedLocations(){
        for(Location location:Location.values()){
            if(location==Location.NONE||location==Location.UNSURE||location==Location.BOTH)continue;
            check(Location.at(location.x,location.y)==location,"drawing point maps to wrong location "+location);
        }
        check(Location.at(Float.NaN,0)==Location.UNSURE&&Location.at(-1,1)==Location.UNSURE,"invalid location accepted");
        Session s=new Session(19);Trial t;
        while((t=s.next())!=null){
            int rating=t.silent()||t.level<20?0:t.level<40?1:t.level<65?2:3;
            Location felt=rating==0?Location.NONE:t.grip==Grip.LEFT?Location.LEFT_STICK:
                t.grip==Grip.RIGHT?Location.BUTTON_Y:Location.BOTH;
            s.answer(t.id,rating,felt,Confidence.CERTAIN,Confidence.CERTAIN);
        }
        Result r=s.result();
        check(r.usable,"reliable mapped locations rejected");
        for(int i=0;i<3;i++){
            check(r.perceivedLocation(0,i)==Location.LEFT_STICK,"left location lost");
            check(r.perceivedLocation(1,i)==Location.BUTTON_Y,"button location lost");
        }
    }
    private static void stagedFeedback(){
        for(Location z:Location.zones()){
            check(Location.zoneAt(z.x,z.y,z.grip)==z,"zone touch failed "+z);
            check(Location.zoneAt(z.x,z.y,Grip.BOTH)==z,"both-grip zone failed "+z);
            check(Location.zoneAt(z.x,z.y,z.grip==Grip.LEFT?Grip.RIGHT:Grip.LEFT)==null,"wrong grip zone accepted");
        }
        check(Location.zoneAt(.5f,.5f,Grip.BOTH)==null,"center phone is not a grip zone");
        check(Location.zoneAt(Float.NaN,.5f,Grip.LEFT)==null,"invalid zone touch accepted");
        Session s=new Session(52);Trial t;
        int lastMaximum=TRIAL_LIMIT,previous=0,skips=0;
        while((t=s.next())!=null){
            check(s.answered()==previous++,"replay counted as answer");
            check(s.plannedUpperBound()<=lastMaximum&&s.plannedUpperBound()>=s.total(),"invalid progress maximum");
            lastMaximum=s.plannedUpperBound();
            int rating=t.silent()||t.level<20?0:t.level<40?1:t.level<65?2:3;
            Grip grip=rating==0?Grip.NONE:t.grip;
            Location loc=rating==0?Location.NONE:t.grip==Grip.LEFT?Location.LEFT_CENTER:t.grip==Grip.RIGHT?Location.RIGHT_CENTER:Location.BOTH;
            boolean skip=rating>0&&t.level==20;
            if(skip){loc=Location.UNSURE;skips++;}
            s.answer(t.id,rating,grip,loc,Confidence.CERTAIN,rating==0?Confidence.UNCERTAIN:Confidence.CERTAIN,
                rating==0||skip?Confidence.UNCERTAIN:Confidence.CERTAIN);
        }
        Result r=s.result();
        check(r.usable&&skips>0&&r.locationUncertain>=skips&&r.directionConflicts==0,"coarse grip certainty lost on detailed skip");
        check(r.perceivedLocation(0,1)==Location.LEFT_CENTER&&r.perceivedLocation(1,1)==Location.RIGHT_CENTER,"zone mapping lost");
        check(s.finalSchedule()&&s.plannedUpperBound()==s.answered(),"final progress not exact");
        Session invalid=new Session(53);Trial current=invalid.next();
        try{invalid.answer(current.id,2,Grip.LEFT,Location.RIGHT_CENTER,Confidence.CERTAIN,Confidence.CERTAIN,Confidence.CERTAIN);
            throw new AssertionError("conflicting detailed zone accepted");}
        catch(IllegalArgumentException expected){}
        check(invalid.answered()==0&&invalid.next().id==current.id,"invalid answer advanced trial");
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
