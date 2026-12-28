package dev.kishilab.diagnostics;

import java.nio.*;
import java.nio.file.*;
import java.util.Arrays;
import java.util.Locale;

/** Digital-only cross-language audit of actual PC-generated stereo haptic PCM.
 * Uses production decimation, finite playback/packet encoders and fake USB writer.
 * Does not identify an attached device or infer physical actuator response. */
public final class SpatialProviderAudit {
    private static final class Clock implements PcmPlayback.Clock {
        long now;
        public long now(){return now;}
        public void waitUntil(long deadline,PcmPlayback.Stop stop){now=Math.max(now,deadline);}
    }
    private static final class Metrics {
        int total,active,peakL,peakR,maxBands,maxTransients;
        void report(int l,int r){total++;if(l>0||r>0)active++;peakL=Math.max(peakL,l);peakR=Math.max(peakR,r);}
    }
    private static void require(boolean ok,String reason){if(!ok)throw new AssertionError(reason);}
    private static int bits(byte[] data,int offset,int width){
        int result=0;
        for(int i=0;i<width;i++){int bit=offset+i;result=(result<<1)|((data[bit/8]>>>(7-bit%8))&1);}
        return result;
    }
    private static void compact(byte[] packet,Metrics m){
        int[] max=new int[2];int at=47;
        for(int side=0;side<2;side++){
            require(bits(packet,at++,1)==1,"compact grip");
            for(int k=0;k<4;k++){max[side]=Math.max(max[side],bits(packet,at,6));at+=13;}
            require(bits(packet,at,2)==0,"compact terminators");at+=2;
        }
        m.maxBands=1;m.report(max[0],max[1]);
    }
    private static void extended(byte[] packet,Metrics m){
        SensaExtendedReport.Frame frame=SensaExtendedReport.decode(packet);
        int[] max=new int[2];
        for(int side=0;side<2;side++){
            SensaExtendedReport.Grip grip=frame.grips[side];
            m.maxBands=Math.max(m.maxBands,grip.bandCount);m.maxTransients=Math.max(m.maxTransients,grip.transientCount);
            for(int k=0;k<grip.bandCount;k++)for(int a:grip.bands[k].amplitudes)max[side]=Math.max(max[side],a);
            for(int k=0;k<grip.transientCount;k++)max[side]=Math.max(max[side],grip.transients[k].amplitude);
        }
        m.report(max[0],max[1]);
    }
    private static void pcmReport(byte[] packet,Metrics m){
        int[] max=new int[2];
        ByteBuffer data=ByteBuffer.wrap(packet).order(ByteOrder.LITTLE_ENDIAN);
        for(int word=0;word<HyperSenseProtocol.PAIRS_PER_FRAME*2;word++)
            max[word%2]=Math.max(max[word%2],Math.abs((int)data.getShort(10+word*2)));
        m.report(max[0],max[1]);
    }
    private static void row(String fixture,String provider,Metrics m){
        System.out.printf(Locale.ROOT,"%s,%s,%d,%d,%d,%d,%d,%d%n",fixture,provider,m.total,m.active,m.peakL,m.peakR,m.maxBands,m.maxTransients);
        int wanted=fixture.endsWith("left")?m.peakL:m.peakR,other=fixture.endsWith("left")?m.peakR:m.peakL;
        require(other<=(fixture.startsWith("bass")?Math.max(1,wanted*.06):0),"cross-channel leakage "+fixture+" "+provider);
        if(fixture.startsWith("bass")||provider.equals("E")) require(wanted>0,"lost established PCM "+fixture+" "+provider);
    }
    public static void main(String[] args)throws Exception{
        System.out.println("fixture,provider,reports,active_reports,peak_left,peak_right,max_bands,max_transients");
        for(String fixture:new String[]{"bass-left","presence-right","air-right"}){
            byte[] bytes=Files.readAllBytes(Paths.get(args[0],fixture+".pcm"));
            require(bytes.length==230400,"expected exact 1.2 seconds PCM");
            short[] pcm=new short[bytes.length/2];
            ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer().get(pcm);
            LocalHapticSource source=new LocalHapticSource(pcm,48000);
            PcmClip decimated=FirmwareNativePreview.prepare(source,100,new CortexConfiguration(CortexConfiguration.Sensitivity.MEDIUM,33));
            Metrics e=new Metrics();
            PcmPlayback.Result er=PcmPlayback.play(decimated,PcmPlayback.PACKETS_PER_SECOND,new Clock(),
                packet->{pcmReport(packet,e);return packet.length;},new PcmPlayback.Stop());
            require(er.error==null,"E playback: "+er.error);row(fixture,"E",e);
            for(SensaHdProtocol.Route route:SensaHdProtocol.Route.values()){
                SensaHdCapabilities caps=SensaHdCapabilities.forApprovedRoute(route);
                for(boolean universal:new boolean[]{false,true}){
                    Metrics m=new Metrics();int pairs=caps.mode.pairs(),frames=(decimated.pairCount()+pairs-1)/pairs;
                    SensaHdPlayback.Source slots=(out,n)->{
                        Arrays.fill(out,(short)0);int start=n*pairs*2;
                        if(start<decimated.samples.length)System.arraycopy(decimated.samples,start,out,0,Math.min(out.length,decimated.samples.length-start));
                    };
                    PcmPlayback.Writer writer=packet->{if(packet.length==SensaHdProtocol.REPORT_BYTES)compact(packet,m);else extended(packet,m);return packet.length;};
                    PcmPlayback.Result result=universal?SensaHdPlayback.playUniversal(caps,slots,frames,new Clock(),writer,new PcmPlayback.Stop(),(n,a,b)->{}):
                            SensaHdPlayback.play(caps.mode,slots,frames,new Clock(),writer,new PcmPlayback.Stop(),(n,a,b)->{});
                    require(result.error==null,"Sensa playback: "+result.error);
                    require(m.maxBands<=caps.bands&&m.maxTransients<=caps.transients,"negotiated bounds");
                    row(fixture,(universal?"G-":"F-")+route.name(),m);
                }
            }
            for(SensaPreviewTarget target:SensaPreviewTarget.values()){
                Metrics m=new Metrics();
                PcmPlayback.Result result=SensaPcmPreviewPlayback.play(target,decimated,null,new Clock(),packet->{
                    pcmReport(packet,m);return packet.length;
                },new PcmPlayback.Stop(),(n,a,b)->{});
                require(result.error==null,"G preview "+result.error);row(fixture,"G-PCM-"+target.name(),m);
            }
        }
    }
}
