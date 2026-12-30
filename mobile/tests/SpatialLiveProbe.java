package dev.kishilab.diagnostics;

import java.nio.*;
import java.util.Arrays;
import java.util.concurrent.locks.LockSupport;

/** Real-time live playback through the same production entry points used by
 * USB. Only the physical writer is replaced with a report decoder. */
public final class SpatialLiveProbe {
    private final String route;
    private final boolean priority, left, silent, spread, game, partial;
    private int right, leftActive, nativeLeft, afterNative, firstRight, packets;
    private int peakRight, peakLeft;
    private long start,lastActive;
    private int quietAfterActivity, liveQuietAfterActivity;
    private long firstLiveQuiet;
    private final PcmPlayback.Stop stop = new PcmPlayback.Stop();
    public SpatialLiveProbe(String route,String side) {
        this.route=route; priority=route.equals("priority");
        game=side.equals("game"); partial=side.equals("partial"); left=side.startsWith("left"); silent=side.equals("silent"); spread=side.equals("left-spread");
    }
    public void stop(){stop.request(System.nanoTime());}
    private static int bits(byte[] data,int offset,int width){
        int result=0;
        for(int i=0;i<width;i++){int bit=offset+i;result=(result<<1)|((data[bit/8]>>>(7-bit%8))&1);}
        return result;
    }
    private int[] levels(byte[] data,boolean pcm,boolean compact){
        int[] max=new int[2];
        if(pcm){
            ByteBuffer b=ByteBuffer.wrap(data).order(ByteOrder.LITTLE_ENDIAN);
            for(int i=10;i<58;i+=4){
                max[0]=Math.max(max[0],Math.abs((int)b.getShort(i)));
                max[1]=Math.max(max[1],Math.abs((int)b.getShort(i+2)));
                if(priority&&b.getShort(i)==1234)nativeLeft++;
            }
        }else if(compact){
            int at=47;
            for(int side=0;side<2;side++){
                if(bits(data,at++,1)!=1)throw new AssertionError("compact grip");
                for(int k=0;k<4;k++){max[side]=Math.max(max[side],bits(data,at,6));at+=13;}
                if(bits(data,at,2)!=0)throw new AssertionError("compact terminator");at+=2;
            }
        }else{
            SensaExtendedReport.Frame frame=SensaExtendedReport.decode(data);
            for(int side=0;side<2;side++){
                SensaExtendedReport.Grip g=frame.grips[side];
                for(int k=0;k<g.bandCount;k++)for(int a:g.bands[k].amplitudes)max[side]=Math.max(max[side],a);
                for(int k=0;k<g.transientCount;k++)max[side]=Math.max(max[side],g.transients[k].amplitude);
            }
        }
        return max;
    }
    public void run(LivePcmBuffer live)throws Exception{
        start=System.nanoTime();long until=start+(game?30_000_000_000L:partial?4_200_000_000L:3_600_000_000L);
        PcmPlayback.Clock clock=new PcmPlayback.Clock(){
            public long now(){return System.nanoTime();}
            public void waitUntil(long deadline,PcmPlayback.Stop token){
                long delay;
                while((delay=deadline-now())>0&&token.requestedAt()<0)LockSupport.parkNanos(delay);
                if(now()>=until)token.request(now());
            }
        };
        boolean isPcm=priority||route.equals("E")||route.startsWith("PCM-");
        final boolean[] compact={false};
        PcmPlayback.Writer writer=data->{
            packets++;
            int[] level=levels(data,isPcm,compact[0]);
            peakLeft=Math.max(peakLeft,level[0]);peakRight=Math.max(peakRight,level[1]);
            if(silent&&(level[0]!=0||level[1]!=0))
                throw new AssertionError("Silence produced provider output "+route);
            if(!game&&!silent&&!priority&&!spread&&level[left?1:0]!=0)
                throw new AssertionError("Unexpected opposite-side provider output "+route);
            if((left||game)&&level[0]>0)leftActive++;
            if(level[0]>0||level[1]>0){
                lastActive=System.nanoTime();quietAfterActivity=0;liveQuietAfterActivity=0;firstLiveQuiet=0;
            } else if(lastActive!=0){
                quietAfterActivity++;
                if(stop.requestedAt()<0){
                    if(liveQuietAfterActivity++==0)firstLiveQuiet=System.nanoTime();
                }
            }
            if(level[1]>0){right++;if(nativeLeft==0)firstRight++;else if(level[0]==0)afterNative++;}
            return data.length;
        };
        PcmPlayback.Result result;
        if(priority||route.equals("E"))result=PcmPlayback.playLive(live,clock,writer,stop,(a,b,c)->{});
        else if(route.startsWith("PCM-"))result=SensaPcmPreviewPlayback.play(SensaPreviewTarget.valueOf(route.substring(4)),null,live,clock,writer,stop,(a,b,c)->{});
        else{
            boolean universal=route.startsWith("G-");
            SensaHdCapabilities caps=SensaHdCapabilities.forApprovedRoute(SensaHdProtocol.Route.valueOf(route.substring(2)));
            compact[0]=caps.route==SensaHdProtocol.Route.ULTRA;
            SensaHdPlayback.Source source=SensaHdPlayback.liveSource(caps.mode,live);
            result=universal?SensaHdPlayback.playUniversal(caps,source,-1,clock,writer,stop,(a,b,c)->{}):
                    SensaHdPlayback.play(caps.mode,source,-1,clock,writer,stop,(a,b,c)->{});
        }
        if(result.error!=null)throw new AssertionError(route+": "+result.error);
        if(System.nanoTime()-start<3_400_000_000L)throw new AssertionError("Live session closed early");
        if(game&&(leftActive<3||right<3||lastActive==0||System.nanoTime()-lastActive<1_000_000_000L||
                liveQuietAfterActivity<(isPcm?8:1)||firstLiveQuiet==0||System.nanoTime()-firstLiveQuiet<750_000_000L))throw new AssertionError("Actual gameplay provider did not show both grips and final silence: "+leftActive+"/"+right);
        // Profile E continues emitting PCM silence; Sensa F/G intentionally
        // send a single explicit idle-clear report and suppress repeated idle
        // USB traffic (SensaHdPlayback). Neither route may rely on teardown's
        // own silence command: prove a live clear and no renewed output.
        if(partial&&(liveQuietAfterActivity<(isPcm?8:1)||firstLiveQuiet==0||
                System.nanoTime()-firstLiveQuiet<750_000_000L||
                lastActive==0||System.nanoTime()-lastActive<1_000_000_000L))
            throw new AssertionError("Partial runtime lease did not end in sustained provider silence: live="+liveQuietAfterActivity+" total="+quietAfterActivity);
        if(!silent&&(left?leftActive:right)<3)throw new AssertionError("No sustained live frequency evidence "+route+" packets="+packets+" right="+right+" peak="+peakRight+" dropped="+live.droppedPairs()+" underrun="+live.underrunPairs()+" recoveries="+live.timingRecoveries());
        // The direct DSP control measured 123/5600 peak in the default
        // 113 Hz left-panned profile, zero with width=1. A 5% peak bound
        // allows asynchronous transport to miss some active-side peaks,
        // but rejects a reversed or centered result.
        if(spread&&(peakRight>160||peakRight*20>peakLeft))
            throw new AssertionError("Unexpected spread beyond authored profile: "+peakLeft+"/"+peakRight);
        if(priority&&(firstRight<3||nativeLeft<20||afterNative<3))
            throw new AssertionError("Native priority transition did not complete: "+firstRight+"/"+nativeLeft+"/"+afterNative);
        System.out.println("SPATIAL_LIVE_OK "+route+" reports="+packets+" side="+(game?"game":partial?"partial":silent?"silent":left?"left":"right")+" active="+(left?leftActive:right)+" leftPeak="+peakLeft+" rightPeak="+peakRight+" trailingSilentReports="+quietAfterActivity+" liveSilentReports="+liveQuietAfterActivity+" liveSilenceMs="+(firstLiveQuiet==0?0:(System.nanoTime()-firstLiveQuiet)/1_000_000)+" native="+nativeLeft+" resumed="+afterNative+" dropped="+live.droppedPairs()+" underrun="+live.underrunPairs()+" recoveries="+live.timingRecoveries());
    }
}
