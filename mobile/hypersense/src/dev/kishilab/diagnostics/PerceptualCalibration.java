package dev.kishilab.diagnostics;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Random;

/** Bounded, opt-in paired-grip perception experiment. Ratings are ordinal,
 * not acceleration or proof of physical actuator response. */
public final class PerceptualCalibration {
    private PerceptualCalibration() {}
    private static final int[] FREQUENCIES = {70, 140, 220};
    public static final int TRIAL_LIMIT = 40;
    private static final int[] BASE_LEVELS = {20, 40, 65};
    public enum Grip { LEFT, RIGHT, BOTH, NONE, UNSURE }
    public enum Confidence {
        UNCERTAIN(.25), SOMEWHAT(.65), CERTAIN(1);
        final double weight;
        Confidence(double weight) { this.weight=weight; }
    }
    public enum State { ACTIVE, COMPLETE, UNRELIABLE }
    public static final class Trial {
        public final int id, frequency, level;
        public final Grip grip;
        Trial(int id,int frequency,int level,Grip grip) {
            this.id=id;this.frequency=frequency;this.level=level;this.grip=grip;
        }
        boolean same(Trial b) { return frequency==b.frequency&&level==b.level&&grip==b.grip; }
        public boolean silent() { return level==0; }
        /** A single ramped 120 ms pulse, followed by 180 ms silence; at
         * most 65% signed PCM. No automatically repeating vibration. */
        public LocalHapticSource source() {
            int rate=PcmClip.RATE, pulse=rate*120/1000, ramp=rate*8/1000;
            short[] pcm=new short[rate*300/1000*2];
            for(int i=0;i<pulse&&!silent();i++){
                double a=Math.min(1,Math.min(i/(double)ramp,(pulse-1-i)/(double)ramp));
                double envelope=.5-.5*Math.cos(Math.PI*a);
                short v=(short)Math.round(32767*(level/100.0)*envelope*Math.sin(2*Math.PI*frequency*i/rate));
                if(grip==Grip.LEFT||grip==Grip.BOTH)pcm[i*2]=v;
                if(grip==Grip.RIGHT||grip==Grip.BOTH)pcm[i*2+1]=v;
            }
            return LocalHapticSource.test(pcm);
        }
    }
    static final class Response {
        final Trial trial; final int strength; final Grip felt; final Confidence confidence;
        Response(Trial trial,int strength,Grip felt,Confidence confidence){
            this.trial=trial;this.strength=strength;this.felt=felt;this.confidence=confidence;
        }
    }
    public static final class Result {
        public final boolean usable;
        public final String message;
        public final CalibrationCurve curve;
        public final int confident, catchConflicts, repeatConflicts, directionConflicts;
        private final int[] thresholds;
        Result(boolean usable,String message,CalibrationCurve curve,int confident,int catches,int repeats,int direction,int[] thresholds){
            this.usable=usable;this.message=message;this.curve=curve;this.confident=confident;
            catchConflicts=catches;repeatConflicts=repeats;directionConflicts=direction;
            this.thresholds=thresholds.clone();
        }
        /** Lowest *reported* detected level. -1 means unresolved, not absence of response. */
        public int threshold(int side,int band){return thresholds[side*3+band];}
    }
    public static final class Session {
        private final Random rng;
        private final List<Trial> pending=new ArrayList<>();
        private final List<Response> responses=new ArrayList<>();
        private int nextId, count, catchConflicts, repeatConflicts, directionConflicts;
        private double catchWeight, repeatWeight, directionWeight;
        private Trial current;
        private boolean adapted;
        private State state=State.ACTIVE;

        public Session(long seed) {
            rng=new Random(seed);
            for(int band:FREQUENCIES)for(Grip side:new Grip[]{Grip.LEFT,Grip.RIGHT})
                for(int level:BASE_LEVELS) add(band,level,side);
            // Same nominal pulse on each side again, randomized with catch trials.
            for(int band:FREQUENCIES)for(Grip side:new Grip[]{Grip.LEFT,Grip.RIGHT})add(band,40,side);
            for(int band:FREQUENCIES)add(band,40,Grip.BOTH);
            for(int i=0;i<4;i++)add(FREQUENCIES[i%3],0,Grip.NONE);
            Collections.shuffle(pending,rng);
        }
        private void add(int hz,int level,Grip side){
            if(count+pending.size()>=TRIAL_LIMIT) return;
            pending.add(new Trial(++nextId,hz,level,side));
        }
        public State state(){return state;}
        public int answered(){return responses.size();}
        public int total(){return count+pending.size();}
        public Trial next(){
            if(state!=State.ACTIVE)return null;
            if(current!=null)return current;
            if(pending.isEmpty()&&!adapted){
                adapted=true;
                for(int band:FREQUENCIES)for(Grip side:new Grip[]{Grip.LEFT,Grip.RIGHT}){
                    int lowest=101; boolean evidence=false;
                    for(Response r:responses)if(r.trial.frequency==band&&r.trial.grip==side&&r.confidence!=Confidence.UNCERTAIN){
                        evidence=true;if(r.strength>0)lowest=Math.min(lowest,r.trial.level);
                    }
                    // One bounded threshold refinement for each grip/band.
                    if(evidence)add(band,lowest==20?10:lowest==40?30:lowest==65?50:65,side);
                }
                Collections.shuffle(pending,rng);
            }
            if(pending.isEmpty()){state=State.COMPLETE;return null;}
            current=pending.remove(0);count++;return current;
        }
        /** Re-playing an already-issued trial does not submit a new answer. */
        public void answer(int id,int strength,Grip felt,Confidence confidence){
            if(state!=State.ACTIVE||current==null||id!=current.id)throw new IllegalStateException("No matching unanswered pulse.");
            if(strength<0||strength>4||felt==null||confidence==null||
                (strength==0&&felt!=Grip.NONE)||(strength>0&&felt==Grip.NONE))
                throw new IllegalArgumentException("Invalid feedback.");
            Response n=new Response(current,strength,felt,confidence);
            if(current.silent()&&strength>0){catchConflicts++;catchWeight+=confidence.weight;}
            if(!current.silent()&&strength>0&&felt!=Grip.UNSURE&&felt!=current.grip){
                directionConflicts++;directionWeight+=confidence.weight;
            }
            // Detection disagreement or large rating changes on exact repeat
            // are evidence of inconsistency, not proof of malicious intent.
            for(Response r:responses){
                if(current.same(r.trial)&&!current.silent()&&
                   ((strength==0)!=(r.strength==0)||Math.abs(strength-r.strength)>=2)){
                    repeatConflicts++;repeatWeight+=Math.min(confidence.weight,r.confidence.weight);break;
                }
            }
            responses.add(n);current=null;
            if(catchWeight>=1.5||repeatWeight>=2.5||directionWeight>=3.5){state=State.UNRELIABLE;pending.clear();}
            else if(pending.isEmpty()&&adapted)state=State.COMPLETE;
        }

        public Result result(){
            int confident=0;double confidenceEvidence=0;
            for(Response r:responses){if(r.confidence==Confidence.CERTAIN)confident++;confidenceEvidence+=r.confidence.weight;}
            int[] thresholds=new int[6];Arrays.fill(thresholds,-1);
            double[][] sums=new double[6][2], weights=new double[6][2];
            for(int i=0;i<6;i++){
                int side=i/3,frequency=FREQUENCIES[i%3];Grip grip=side==0?Grip.LEFT:Grip.RIGHT;
                for(Response r:responses){
                    if(r.trial.frequency!=frequency||r.trial.grip!=grip||r.confidence==Confidence.UNCERTAIN)continue;
                    if(r.strength>0&&(r.felt==grip||r.felt==Grip.UNSURE)){
                        thresholds[i]=thresholds[i]<0?r.trial.level:Math.min(thresholds[i],r.trial.level);
                    }
                    int a=r.trial.level==40?0:r.trial.level==65?1:-1;
                    if(a>=0&&(r.felt==grip||r.felt==Grip.UNSURE||r.felt==Grip.NONE)){
                        sums[i][a]+=r.strength*r.confidence.weight;weights[i][a]+=r.confidence.weight;
                    }
                }
            }
            int[] gains={100,100,100,100,100,100};
            double[][] ratings=new double[6][2];
            double[] reference={Double.POSITIVE_INFINITY,Double.POSITIVE_INFINITY};
            boolean[] verified=new boolean[6];int cells=0;
            for(int i=0;i<6;i++){
                if(weights[i][0]<1.25||weights[i][1]<.65||thresholds[i]<0)continue;
                double mid=sums[i][0]/weights[i][0], high=sums[i][1]/weights[i][1];
                // Unresolved, inaudible or non-monotonic bands retain defaults.
                if(mid<=0||high<=0||high+.5<mid)continue;
                verified[i]=true;cells++;ratings[i][0]=mid;ratings[i][1]=high;
                reference[0]=Math.min(reference[0],mid);reference[1]=Math.min(reference[1],high);
            }
            boolean usable=state==State.COMPLETE&&confidenceEvidence-catchWeight-repeatWeight-directionWeight>=18&&cells>=2&&
                    catchWeight<1.5&&repeatWeight<=1.5&&directionWeight<=2;
            if(usable)for(int i=0;i<6;i++)if(verified[i]){
                // Ordinal ratings cannot provide a physical gain inverse.
                // Only if both tested strengths agree, recommend a modest
                // attenuation of comparatively stronger bands; no boost.
                double delta=Math.min(ratings[i][0]-reference[0],ratings[i][1]-reference[1]);
                gains[i]=100-(int)Math.round(Math.min(20,Math.max(0,delta)*8));
            }
            String message=state==State.UNRELIABLE?"Feedback was inconsistent. Pause and retry; no changes saved.":
                state!=State.COMPLETE?"Finish the remaining trials.":
                !usable?"Not enough consistent, confident evidence. Defaults retained; retry when ready.":
                "Reliable relative-strength evidence for "+cells+" of 6 grip/band regions. Unresolved regions remain unchanged.";
            return new Result(usable,message,new CalibrationCurve(gains),confident,catchConflicts,repeatConflicts,directionConflicts,thresholds);
        }
    }
}
