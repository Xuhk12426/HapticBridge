package dev.kishilab.diagnostics;
import java.util.*;

public final class HapticResponseCurveTests {
    private static final HapticResponseCurve NEUTRAL=HapticResponseCurve.IDENTITY;
    private static final HapticResponseCurve BOOST=HapticResponseCurve.decode("0,10,30,60,90,100");
    private static final HapticResponseCurve MUTE=HapticResponseCurve.decode("0,0,0,0,0,100");
    private static void check(boolean ok,String message){if(!ok)throw new AssertionError(message);}
    static final class Clock implements PcmPlayback.Clock {
        long t; public long now(){return t;}
        public void waitUntil(long d,PcmPlayback.Stop s){t=Math.max(t,d);}
    }
    static List<byte[]> run(SensaHdProtocol.Route route,SensaHdProtocol.Mode mode,boolean g,int peak,int right,double hz,double phase, boolean impact) {
        List<byte[]> out=new ArrayList<>(); int slots=12; int pairs=mode.pairs();
        SensaHdPlayback.Source source=(pcm,n)->{
            Arrays.fill(pcm,(short)0);
            if(n==slots-1)return;
            if(impact){pcm[2*(pairs-1)]=(short)peak;if(right!=0)pcm[11]=(short)right;return;}
            for(int i=0;i<pairs;i++){
                int sample=n*pairs+i;
                pcm[2*i]=(short)Math.round(peak*Math.sin(2*Math.PI*hz*sample/4000+phase));
                pcm[2*i+1]=(short)Math.round(right*Math.sin(2*Math.PI*147*sample/4000+.87));
            }
        };
        PcmPlayback.Writer w=bytes->{out.add(bytes.clone());return bytes.length;};
        PcmPlayback.Result r=g?SensaHdPlayback.playUniversal(SensaHdCapabilities.forApprovedRoute(route),source,slots,new Clock(),w,new PcmPlayback.Stop(),(a,b,c)->{}):
                SensaHdPlayback.play(mode,source,slots,new Clock(),w,new PcmPlayback.Stop(),(a,b,c)->{});
        check(r.error==null && !out.isEmpty(), mode+" playback "+r.error);
        check(Arrays.equals(out.get(0),out.get(out.size()-1)), mode+" stop/silence");
        return out;
    }
    static int peak(List<byte[]> reports,int side) {
        int max=0;
        for(byte[] report:reports){
            SensaExtendedReport.Grip g=SensaExtendedReport.decode(report).grips[side];
            for(int i=0;i<g.bandCount;i++)for(int amp:g.bands[i].amplitudes)max=Math.max(max,amp);
            for(int i=0;i<g.transientCount;i++)max=Math.max(max,g.transients[i].amplitude);
        }
        return max;
    }
    static void same(List<byte[]> a,List<byte[]> b,String why){
        check(a.size()==b.size(),why+" count");
        for(int k=0;k<a.size();k++)check(Arrays.equals(a.get(k),b.get(k)),why+" packet "+k);
    }
    static int preview(SensaPreviewTarget target,int amplitude){
        short[] pcm=new short[2*480];
        for(int i=0;i<pcm.length/2;i++)pcm[2*i]=(short)Math.round(amplitude*Math.sin(2*Math.PI*73*i/4000+.27));
        PcmPlayback.Result r=SensaPcmPreviewPlayback.play(target,new PcmClip(pcm,amplitude,amplitude,1,4000,null),null,new Clock(),bytes->bytes.length,new PcmPlayback.Stop(),(a,b,c)->{});
        check(r.error==null&&r.encodedPeakRight==0&&r.previewClippedSamples==0,target+" preview isolation");
        return r.encodedPeakLeft;
    }
    static List<byte[]> nativeE(){
        short[] pcm=new short[2*240];for(int i=0;i<240;i++){pcm[2*i]=(short)(500*Math.sin(i*.21));pcm[2*i+1]=(short)(20000*Math.sin(i*.17));}
        List<byte[]> out=new ArrayList<>();
        PcmPlayback.Result r=PcmPlayback.play(new PcmClip(pcm,20000,20000,1,4000,null),PcmPlayback.PACKETS_PER_SECOND,new Clock(),b->{out.add(b.clone());return b.length;},new PcmPlayback.Stop());
        check(r.error==null,"E");return out;
    }
    public static void main(String[] args){
        check(NEUTRAL.isIdentity()&&!BOOST.isIdentity()&&!MUTE.isIdentity(),"curve parse");
        check(HapticResponseCurve.decode("0,90,0,0,0,100").isIdentity(),"invalid monotonic/cap");
        check(HapticResponseCurve.decode("1,5,15,30,60,100").isIdentity(),"invalid silence");
        check(HapticResponseCurve.decode("0,5,15,30,60,100").isIdentity(),"reset persistence");
        check(BOOST.withPoint(1,99).outputAt(1)==10&&BOOST.withPoint(2,-1).outputAt(2)==10,"point bounds");
        for(int p=1;p<=32768;p++){double g=BOOST.gainForPeak(p);check(g>=0&&g<=2&&p*g<=32768.0001,"gain bounds");}
        HapticResponseCurve.GainState state=new HapticResponseCurve.GainState(BOOST,40);
        short[] weak=new short[80];weak[2]=180;
        short[] strong=new short[80];strong[1]=Short.MIN_VALUE;
        check(state.gain(weak,true)==2&&state.gain(strong,true)==1&&state.gain(weak,true)==1,"common peak context");
        check(state.gain(new short[80],true)==1&&state.gain(weak,true)==2,"silence clears peak history");
        state.gain(strong,true);check(state.gain(weak,false)==2&&state.gain(weak,true)==2,"discontinuity resets");
        HapticResponseCurve.configure(false,NEUTRAL);HapticResponseCurve.configure(true,NEUTRAL);
        List<byte[]> e=nativeE();
        try {
            for(boolean g:new boolean[]{false,true})for(SensaHdProtocol.Route route:SensaHdProtocol.Route.values()){
                SensaHdProtocol.Mode[] modes=g?new SensaHdProtocol.Mode[]{SensaHdCapabilities.forApprovedRoute(route).mode}:route.modes();
                for(SensaHdProtocol.Mode mode:modes){
                    HapticResponseCurve.configure(g,NEUTRAL);HapticResponseCurve.configure(!g,BOOST);
                    List<byte[]> baseline=run(route,mode,g,500,0,35,.19,false);
                    HapticResponseCurve.configure(!g,MUTE);
                    same(baseline,run(route,mode,g,500,0,35,.19,false),"other profile leaked "+mode);
                    HapticResponseCurve.configure(g,BOOST);
                    List<byte[]> boosted=run(route,mode,g,500,0,35,.19,false);
                    check(peak(boosted,0)>peak(baseline,0)&&peak(boosted,1)==0,"weak 35Hz not improved or opposite grip "+mode);
                    for(double phase:new double[]{.29,1.19}){
                        List<byte[]> low=run(route,mode,g,500,0,41,phase,false);
                        check(peak(low,0)>=1&&peak(low,1)==0,"offgrid weak "+mode);
                    }
                    List<byte[]> mixed=run(route,mode,g,22000,2000,73,.47,false);
                    check(peak(mixed,0)>peak(mixed,1)&&peak(mixed,0)<=63&&peak(mixed,1)>0,"relative grip/cap "+mode);
                    List<byte[]> rail=run(route,mode,g,32767,0,73,.13,false);
                    check(peak(rail,0)<=63&&peak(rail,1)==0,"rail isolation "+mode);
                    List<byte[]> attacks=run(route,mode,g,5000,0,73,0,true);
                    check(peak(attacks,0)>0&&peak(attacks,1)==0,"boundary attack "+mode);
                    HapticResponseCurve.configure(g,MUTE);
                    List<byte[]> mute=run(route,mode,g,500,0,35,.19,false);
                    check(peak(mute,0)==0&&peak(mute,1)==0,"zero target "+mode);
                    HapticResponseCurve.configure(g,NEUTRAL);
                    same(baseline,run(route,mode,g,500,0,35,.19,false),"neutral reset "+mode);
                    System.out.println((g?"G ":"F ")+mode+" weak codes "+peak(baseline,0)+" -> "+peak(boosted,0)+"; opposite silent; mute/reset PASS");
                }
            }
            for(SensaPreviewTarget target:SensaPreviewTarget.values()){
                HapticResponseCurve.configure(true,NEUTRAL);int b=preview(target,500);
                HapticResponseCurve.configure(true,BOOST);int a=preview(target,500);
                check(a>b,target+" preview boost not applied");
                HapticResponseCurve.configure(true,MUTE);check(preview(target,500)==0,target+" preview mute");
                System.out.println("G preview "+target+" weak PCM peak "+b+" -> "+a);
            }
            HapticResponseCurve.configure(false,BOOST);HapticResponseCurve.configure(true,BOOST);
            same(e,nativeE(),"Profile E changed");
        } finally { HapticResponseCurve.configure(false,NEUTRAL);HapticResponseCurve.configure(true,NEUTRAL); }
        System.out.println("PASS F/G curve points, per-profile isolation, actual route payloads, mute/reset and Profile E unchanged");
    }
}