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
    /** Perceived location on a schematic, not a separately controllable actuator. */
    public enum Location {
        LEFT_SHOULDER(Grip.LEFT,"Left trigger",.12f,.065f),
        LEFT_BUMPER(Grip.LEFT,"Left bumper",.12f,.1375f),
        LEFT_STICK(Grip.LEFT,"Left stick",.12f,.31f),
        LEFT_DPAD(Grip.LEFT,"Left D-pad center",.12f,.58f),
        DPAD_UP(Grip.LEFT,"D-pad up",.12f,.51f),
        DPAD_DOWN(Grip.LEFT,"D-pad down",.12f,.65f),
        DPAD_LEFT(Grip.LEFT,"D-pad left",.09f,.58f),
        DPAD_RIGHT(Grip.LEFT,"D-pad right",.15f,.58f),
        LEFT_INNER(Grip.LEFT,"Left inner edge",.225f,.45f),
        LEFT_MENU(Grip.LEFT,"Left buttons",.20f,.77f),
        LEFT_UPPER_GRIP(Grip.LEFT,"Left upper grip",.045f,.37f),
        LEFT_GRIP(Grip.LEFT,"Left lower grip",.075f,.87f),
        RIGHT_SHOULDER(Grip.RIGHT,"Right trigger",.88f,.065f),
        RIGHT_BUMPER(Grip.RIGHT,"Right bumper",.88f,.1375f),
        BUTTON_Y(Grip.RIGHT,"Y button",.88f,.22f),
        BUTTON_X(Grip.RIGHT,"X button",.835f,.32f),
        BUTTON_B(Grip.RIGHT,"B button",.925f,.32f),
        BUTTON_A(Grip.RIGHT,"A button",.88f,.42f),
        RIGHT_STICK(Grip.RIGHT,"Right stick",.88f,.60f),
        RIGHT_MENU(Grip.RIGHT,"Right buttons",.80f,.77f),
        RIGHT_UPPER_GRIP(Grip.RIGHT,"Right upper grip",.955f,.42f),
        RIGHT_INNER(Grip.RIGHT,"Right inner edge",.775f,.45f),
        RIGHT_GRIP(Grip.RIGHT,"Right lower grip",.925f,.87f),
        // Broad, selectable perceived zones; the old named locations remain readable.
        LEFT_TOP(Grip.LEFT,"Left top",.132f,.21f),
        LEFT_CENTER(Grip.LEFT,"Left center",.132f,.50f),
        LEFT_BOTTOM(Grip.LEFT,"Left bottom",.132f,.79f),
        RIGHT_TOP(Grip.RIGHT,"Right top",.868f,.21f),
        RIGHT_CENTER(Grip.RIGHT,"Right center",.868f,.50f),
        RIGHT_BOTTOM(Grip.RIGHT,"Right bottom",.868f,.79f),
        CENTER(Grip.UNSURE,"Phone / center",.50f,.50f),
        BOTH(Grip.BOTH,"Both sides",.50f,.88f),
        UNSURE(Grip.UNSURE,"Not sure where",.50f,.50f),
        NONE(Grip.NONE,"Not felt",.50f,.50f);
        public final Grip grip; public final String label; public final float x,y;
        Location(Grip grip,String label,float x,float y){this.grip=grip;this.label=label;this.x=x;this.y=y;}
        public static Location forGrip(Grip g){
            if(g==null)return null;
            switch(g){case LEFT:return LEFT_GRIP;case RIGHT:return RIGHT_GRIP;case BOTH:return BOTH;case NONE:return NONE;default:return UNSURE;}
        }
        public String zoneCode(){
            switch(this){
                case LEFT_TOP:return "LT";case LEFT_CENTER:return "LC";case LEFT_BOTTOM:return "LB";
                case RIGHT_TOP:return "RT";case RIGHT_CENTER:return "RC";case RIGHT_BOTTOM:return "RB";
                default:return "";
            }
        }
        public static Location[] zones(){return new Location[]{LEFT_TOP,LEFT_CENTER,LEFT_BOTTOM,RIGHT_TOP,RIGHT_CENTER,RIGHT_BOTTOM};}
        public static Location zoneAt(float x,float y,Grip allowed){
            if(!Float.isFinite(x)||!Float.isFinite(y)||x<0||x>1||y<0||y>1)return null;
            Grip side=x<=.25f?Grip.LEFT:x>=.75f?Grip.RIGHT:null;
            if(side==null||(allowed!=Grip.BOTH&&side!=allowed))return null;
            int row=y<.355f?0:y<.645f?1:2;
            return zones()[(side==Grip.LEFT?0:3)+row];
        }
        public static Location at(float x,float y){
            if(!Float.isFinite(x)||!Float.isFinite(y)||x<0||x>1||y<0||y>1)return UNSURE;
            if(x>.25f&&x<.75f)return CENTER;
            Grip side=x<=.25f?Grip.LEFT:Grip.RIGHT;
            Location best=forGrip(side);double distance=Double.POSITIVE_INFINITY;
            for(Location z:values())if(z.grip==side){
                // The schematic is roughly 2.5 times wider than tall.
                double dx=(x-z.x)*2.5,dy=y-z.y,d=dx*dx+dy*dy;
                if(d<distance){distance=d;best=z;}
            }
            return best;
        }
    }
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
        final Trial trial; final int strength; final Grip felt; final Location location; final Confidence confidence,gripConfidence,locationConfidence;
        Response(Trial trial,int strength,Grip felt,Location location,Confidence confidence,Confidence gripConfidence,Confidence locationConfidence){
            this.trial=trial;this.strength=strength;this.location=location;this.felt=felt;this.confidence=confidence;this.gripConfidence=gripConfidence;this.locationConfidence=locationConfidence;
        }
    }
    public static final class Result {
        public final boolean usable;
        public final String message;
        public final CalibrationCurve curve;
        public final int confident, catchConflicts, repeatConflicts, directionConflicts;
        public final int locationMatches, locationConfirmed, locationUncertain;
        private final int[] thresholds;
        private final Location[] perceivedLocations;
        Result(boolean usable,String message,CalibrationCurve curve,int confident,int catches,int repeats,int direction,int[] thresholds,int locations,int confirmed,int uncertain,Location[] perceivedLocations){
            this.usable=usable;this.message=message;this.curve=curve;this.confident=confident;
            catchConflicts=catches;repeatConflicts=repeats;directionConflicts=direction;
            this.thresholds=thresholds.clone();
            this.perceivedLocations=perceivedLocations.clone();
            locationMatches=locations;locationConfirmed=confirmed;locationUncertain=uncertain;
        }
        /** Lowest *reported* detected level. -1 means unresolved, not absence of response. */
        public int threshold(int side,int band){return thresholds[side*3+band];}
        public Location perceivedLocation(int side,int band){return perceivedLocations[side*3+band];}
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
        /** Adaptive refinement can add at most six trials. Never report fake completion. */
        public int plannedUpperBound(){return state==State.ACTIVE&&!adapted?Math.min(TRIAL_LIMIT,total()+6):total();}
        public boolean finalSchedule(){return adapted||state!=State.ACTIVE;}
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
            answer(id,strength,Location.forGrip(felt),confidence,confidence);
        }
        /** Strength and location are independently rated. A vague location
         * does not turn a confident intensity response into a false negative. */
        public void answer(int id,int strength,Grip felt,Confidence confidence,Confidence locationConfidence){
            answer(id,strength,Location.forGrip(felt),confidence,locationConfidence);
        }
        public void answer(int id,int strength,Location location,Confidence confidence,Confidence locationConfidence){
            answer(id,strength,location==null?null:location.grip,location,confidence,locationConfidence,locationConfidence);
        }
        /** Grip certainty and precise-zone certainty are distinct evidence. */
        public void answer(int id,int strength,Grip felt,Location location,Confidence confidence,Confidence gripConfidence,Confidence locationConfidence){
            if(state!=State.ACTIVE||current==null||id!=current.id)throw new IllegalStateException("No matching unanswered pulse.");
            if(strength<0||strength>4||felt==null||location==null||confidence==null||gripConfidence==null||locationConfidence==null||
                (strength==0&&(felt!=Grip.NONE||location!=Location.NONE))||(strength>0&&(felt==Grip.NONE||location==Location.NONE))||
                (locationConfidence==Confidence.CERTAIN&&gripConfidence==Confidence.CERTAIN&&
                 felt!=Grip.BOTH&&felt!=Grip.UNSURE&&location.grip!=Grip.UNSURE&&location.grip!=felt))
                throw new IllegalArgumentException("Invalid feedback.");
            Response n=new Response(current,strength,felt,location,confidence,gripConfidence,locationConfidence);
            if(current.silent()&&strength>0){catchConflicts++;catchWeight+=confidence.weight;}
            if(!current.silent()&&strength>0&&felt!=Grip.UNSURE&&felt!=current.grip&&gripConfidence!=Confidence.UNCERTAIN){
                directionConflicts++;directionWeight+=gripConfidence.weight;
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
            int confident=0,locations=0,confirmed=0,uncertain=0;double confidenceEvidence=0;
            for(Response r:responses){
                if(r.confidence==Confidence.CERTAIN)confident++;
                confidenceEvidence+=r.confidence.weight;
                if(!r.trial.silent()&&r.strength>0){
                    if(r.location==Location.UNSURE||r.locationConfidence==Confidence.UNCERTAIN)uncertain++;
                    else {confirmed++;if(r.felt==r.trial.grip)locations++;}
                }
            }
            int[] thresholds=new int[6];Arrays.fill(thresholds,-1);
            Location[] perceived=new Location[6];Arrays.fill(perceived,Location.UNSURE);
            double[][] localization=new double[6][Location.values().length];
            double[][] sums=new double[6][2], weights=new double[6][2];
            for(int i=0;i<6;i++){
                int side=i/3,frequency=FREQUENCIES[i%3];Grip grip=side==0?Grip.LEFT:Grip.RIGHT;
                for(Response r:responses){
                    if(r.trial.frequency!=frequency||r.trial.grip!=grip)continue;
                    if(r.strength>0&&r.locationConfidence!=Confidence.UNCERTAIN&&r.location!=Location.UNSURE)
                        localization[i][r.location.ordinal()]+=r.locationConfidence.weight;
                    if(r.confidence==Confidence.UNCERTAIN)continue;
                    boolean locationCompatible=r.felt==grip||r.felt==Grip.UNSURE||r.gripConfidence==Confidence.UNCERTAIN;

                    if(r.strength>0&&locationCompatible){
                        thresholds[i]=thresholds[i]<0?r.trial.level:Math.min(thresholds[i],r.trial.level);
                    }
                    int a=r.trial.level==40?0:r.trial.level==65?1:-1;
                    if(a>=0&&(locationCompatible||r.felt==Grip.NONE)){
                        sums[i][a]+=r.strength*r.confidence.weight;weights[i][a]+=r.confidence.weight;
                    }
                }
            }
            for(int i=0;i<6;i++){
                double best=0,second=0; Location winner=Location.UNSURE;
                for(Location z:Location.values()){
                    double w=localization[i][z.ordinal()];
                    if(w>best){second=best;best=w;winner=z;}else second=Math.max(second,w);
                }
                if(best>=1&&best>second+.24)perceived[i]=winner;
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
            String message=state==State.UNRELIABLE?(directionWeight>=3.5?"Reported locations repeatedly disagreed with the test channel. Check the selected controller route and retry; no changes saved.":"Feedback was inconsistent. Pause and retry; no changes saved."):
                state!=State.COMPLETE?"Finish the remaining trials.":
                !usable?"Not enough consistent, confident evidence. Defaults retained; retry when ready.":
                "Reliable relative-strength evidence for "+cells+" of 6 grip/band regions. Unresolved regions remain unchanged.";
            return new Result(usable,message,new CalibrationCurve(gains),confident,catchConflicts,repeatConflicts,directionConflicts,thresholds,locations,confirmed,uncertain,perceived);
        }
    }
}
