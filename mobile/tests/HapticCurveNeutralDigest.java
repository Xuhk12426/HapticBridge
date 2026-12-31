package dev.kishilab.diagnostics;
import java.security.*;
import java.util.*;

/** Compatible with the unmodified Alpha4 sources; exact encoded neutral byte transcript. */
public final class HapticCurveNeutralDigest {
    static final class Clock implements PcmPlayback.Clock {long t;public long now(){return t;}public void waitUntil(long d,PcmPlayback.Stop s){t=Math.max(t,d);}}
    static MessageDigest digest;
    static int writes;
    static void add(byte[] b){digest.update((byte)b.length);digest.update(b);writes++;}
    static void reset() throws Exception{digest=MessageDigest.getInstance("SHA-256");writes=0;}
    static void report(String title,PcmPlayback.Result r){
        if(r.error!=null)throw new AssertionError(title+" "+r.error);
        StringBuilder hex=new StringBuilder();for(byte b:digest.digest())hex.append(String.format(Locale.ROOT,"%02x",b&255));
        System.out.println(title+" "+writes+" "+hex);
    }
    static void fill(short[] pcm,int frame,int rate) {
        Arrays.fill(pcm,(short)0);int pairs=pcm.length/2;
        if(frame==4){pcm[2*(pairs-1)]=8000;return;}
        if(frame==5||frame==11)return;
        for(int i=0;i<pairs;i++){
            int n=frame*pairs+i;
            int amp=frame<3?500:17000;
            pcm[2*i]=(short)Math.round(amp*Math.sin(2*Math.PI*35*n/rate+.27)+(frame>=6?1500*Math.sin(2*Math.PI*51*n/rate):0));
            pcm[2*i+1]=(short)Math.round(amp*.31*Math.sin(2*Math.PI*147*n/rate+1.17));
        }
    }
    static void direct(SensaHdProtocol.Route route,SensaHdProtocol.Mode mode,boolean g,boolean live) throws Exception {
        reset();Clock clock=new Clock();PcmPlayback.Stop stop=new PcmPlayback.Stop();
        SensaHdPlayback.Source source=(pcm,n)->{ if(live&&n==12)stop.request(clock.now());fill(pcm,n,4000);};
        PcmPlayback.Writer w=bytes->{add(bytes);return bytes.length;};
        PcmPlayback.Result r=g?SensaHdPlayback.playUniversal(SensaHdCapabilities.forApprovedRoute(route),source,live?-1:12,clock,w,stop,(a,b,c)->{}):
            SensaHdPlayback.play(mode,source,live?-1:12,clock,w,stop,(a,b,c)->{});
        report((g?"G":"F")+" "+mode+" "+(live?"live":"finite"),r);
    }
    static PcmClip clip(){
        short[] all=new short[12*2*40];short[] slot=new short[80];
        for(int i=0;i<12;i++){fill(slot,i,4000);System.arraycopy(slot,0,all,i*80,80);}
        return new PcmClip(all,20000,20000,1,4000,null);
    }
    static LivePcmBuffer live(){
        LivePcmBuffer l=LivePcmBuffer.firmwareNative(null,()->0L);
        short[] input=new short[2*480];for(int i=0;i<12;i++){fill(input,i,48000);l.submit(input);}
        return l;
    }
    static void preview(SensaPreviewTarget target, boolean wireless) throws Exception {
        reset();Clock clock=new Clock();PcmPlayback.Stop stop=new PcmPlayback.Stop();
        PcmPlayback.Result r=SensaPcmPreviewPlayback.play(target,wireless?null:clip(),wireless?live():null,clock,bytes->{add(bytes);if(wireless&&writes==45)stop.request(clock.now());return bytes.length;},stop,(a,b,c)->{});
        report("G preview "+target+" "+(wireless?"live":"finite"),r);
    }
    public static void main(String[] args)throws Exception {
        for(boolean g:new boolean[]{false,true})for(SensaHdProtocol.Route route:SensaHdProtocol.Route.values()){
            SensaHdProtocol.Mode[] modes=g?new SensaHdProtocol.Mode[]{SensaHdCapabilities.forApprovedRoute(route).mode}:route.modes();
            for(SensaHdProtocol.Mode m:modes)for(boolean live:new boolean[]{false,true})direct(route,m,g,live);
        }
        for(SensaPreviewTarget target:SensaPreviewTarget.values())for(boolean live:new boolean[]{false,true})preview(target,live);
        reset();report("E finite",PcmPlayback.play(clip(),PcmPlayback.PACKETS_PER_SECOND,new Clock(),b->{add(b);return b.length;},new PcmPlayback.Stop()));
        reset();Clock clock=new Clock();PcmPlayback.Stop stop=new PcmPlayback.Stop();
        report("E live",PcmPlayback.playLive(live(),clock,b->{add(b);if(writes==45)stop.request(clock.now());return b.length;},stop,(a,b,c)->{}));
    }
}