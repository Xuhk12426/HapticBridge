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
        int activeKeys;
        double frequencySum;
        int key(int amplitude,int frequency){
            if(amplitude>0){activeKeys++;frequencySum+=SensaSpectralRenderer.hertz(frequency);}
            return amplitude;
        }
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
            for(int k=0;k<4;k++){max[side]=Math.max(max[side],m.key(bits(packet,at,6),bits(packet,at+6,7)));at+=13;}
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
            for(int k=0;k<grip.bandCount;k++){
                SensaExtendedReport.Band band=grip.bands[k];
                for(int i=0;i<band.amplitudes.length;i++)
                    max[side]=Math.max(max[side],m.key(band.amplitudes[i],band.frequencies[i]));
            }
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
        // NeuralLab scenes can contain arbitrary stereo material, including silence.
        // Report observations without imposing the fixed calibration fixtures' direction.
        if(fixture.startsWith("scene-"))return;
        int wanted=fixture.endsWith("left")?m.peakL:m.peakR,other=fixture.endsWith("left")?m.peakR:m.peakL;
        require(other<=(fixture.startsWith("bass")?Math.max(1,wanted*.06):0),"cross-channel leakage "+fixture+" "+provider);
        // Same waveforms at 10% mobile strength must still reach E but
        // legitimately round to silence through the six-bit providers.
        boolean quiet=fixture.startsWith("quiet-")&&!provider.equals("E");
        require(quiet?wanted==0:wanted>0,"unexpected activity "+fixture+" "+provider);
        if(!fixture.startsWith("bass")&&!provider.equals("E")&&!provider.startsWith("G-PCM-")){
            require(wanted<=1,"unexpected high-band strength "+fixture+" "+provider);
            if(!quiet){
                require(m.activeKeys>0,"missing carrier "+fixture+" "+provider);
                System.err.printf(Locale.ROOT,"%s %s %d active keys, mean encoded %.1f Hz%n",
                    fixture,provider,m.activeKeys,m.frequencySum/m.activeKeys);
            }
        }
    }
    private static void envelope(String fixture,short[] pcm){
        // Five 40 ms right pulses, spaced 100 ms apart. Measure actual
        // decimated PCM over each quarter and the intervening 60 ms gap.
        double[] power=new double[5];
        for(int i=0;i<2000;i++){
            double v=pcm[2*i+1];
            power[Math.min(4,(i%400)/40)]+=v*v;
        }
        double body=power[0]+power[1]+power[2]+power[3];
        System.err.printf(Locale.ROOT,"%s RMS per 10 ms %.1f %.1f %.1f %.1f, gap energy %.2f%%%n",
            fixture,Math.sqrt(power[0]/200),Math.sqrt(power[1]/200),Math.sqrt(power[2]/200),
            Math.sqrt(power[3]/200),100*power[4]/(body+power[4]));
        require(power[2]+power[3]>body*.25&&power[4]<body*.1,"lost pulse shape "+fixture);
    }
    public static void main(String[] args)throws Exception{
        System.out.println("fixture,provider,reports,active_reports,peak_left,peak_right,max_bands,max_transients");
        if(args.length==1&&"--pairs".equals(args[0])){
            // Exactly one 500 ms clip per record, paired with an independent
            // 500 ms distractor. Fail on short clips and trailing bytes.
            java.io.DataInputStream input=new java.io.DataInputStream(new java.io.BufferedInputStream(System.in));
            byte[] raw=new byte[48000*2];
            for(String version:new String[]{"original","matched","same"}){
                for(String name:new String[]{"clean","v2","oracle","learned"}){
                    for(int i=0;i<20;i++){
                        for(String role:new String[]{"cue","control"}){
                            input.readFully(raw);
                            short[] pcm=new short[raw.length/2];
                            ByteBuffer.wrap(raw).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer().get(pcm);
                            PcmClip clip=FirmwareNativePreview.prepare(new LocalHapticSource(pcm,48000),100,
                                new CortexConfiguration(CortexConfiguration.Sensitivity.MEDIUM,33));
                            play("scene-"+version+"-"+name+"-"+i+"-"+role,clip);
                        }
                    }
                }
            }
            require(input.read()==-1,"extra paired PCM");
            return;
        }
        if(args.length==2&&"--neural".equals(args[0])){
            for(String name:new String[]{"v1","v2","clean","dsp","neural","static","combined"}){
                Path input=Paths.get(args[1],name+".raw");
                if(!Files.exists(input)&&(name.equals("static")||name.equals("combined")))continue;
                long length=Files.size(input);
                require(length>0&&length%960==0&&length<=115200000,"invalid renderer output");
                ByteBuffer raw=ByteBuffer.wrap(Files.readAllBytes(input)).order(ByteOrder.LITTLE_ENDIAN);
                int part=0;
                while(raw.hasRemaining()){
                    short[] pcm=new short[Math.min(raw.remaining()/2,48000*2*8)];
                    raw.asShortBuffer().get(pcm);
                    raw.position(raw.position()+2*pcm.length);
                    PcmClip clip=FirmwareNativePreview.prepare(new LocalHapticSource(pcm,48000),100,
                        new CortexConfiguration(CortexConfiguration.Sensitivity.MEDIUM,33));
                    play("scene-"+name+"-"+part++,clip);
                }
            }
            return;
        }
        for(String name:new String[]{"bass-left","presence-right","air-right"}){
            byte[] bytes=Files.readAllBytes(Paths.get(args[0],name+".pcm"));
            require(bytes.length==230400,"expected exact 1.2 seconds PCM");
            short[] pcm=new short[bytes.length/2];
            ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer().get(pcm);
            LocalHapticSource source=new LocalHapticSource(pcm,48000);
            CortexConfiguration config=new CortexConfiguration(CortexConfiguration.Sensitivity.MEDIUM,33);
            PcmClip decimated=FirmwareNativePreview.prepare(source,100,config);
            if(name.endsWith("right"))envelope(name,decimated.samples);
            play(name,decimated);
            if(name.endsWith("right"))play("quiet-"+name,FirmwareNativePreview.prepare(source,10,config));
        }
    }
    /** Independent packet inspection of a bounded calibration through each provider.
     * This verifies digital effect changes, not measured force. */
    static void calibrationProfiles() {
        short[] pcm=new short[4000*2];
        for(int i=0;i<4000;i++){
            short sample=(short)Math.round(18000*Math.sin(2*Math.PI*140*i/4000));
            pcm[i*2]=sample;pcm[i*2+1]=sample;
        }
        PcmClip original=FirmwareNativePreview.prepare(new LocalHapticSource(pcm,4000),100,null);
        PcmClip adjusted=original.atCalibration(new CalibrationCurve(new int[]{80,80,80,100,100,100}));
        for(SensaHdProtocol.Route route:SensaHdProtocol.Route.values()){
            SensaHdCapabilities caps=SensaHdCapabilities.forApprovedRoute(route);
            for(boolean universal:new boolean[]{false,true}){
                Metrics base=calibrationSensa(original,caps,universal), after=calibrationSensa(adjusted,caps,universal);
                String name=(universal?"G-":"F-")+route.name();
                require(base.peakL>0&&base.peakR>0&&after.peakL>0,name+" lost test signal");
                require(after.peakL<=base.peakL&&after.peakR==base.peakR,name+" incorrect grip adjustment");
                System.out.printf(Locale.ROOT,"%s calibration digital peaks %d/%d -> %d/%d%n", name,base.peakL,base.peakR,after.peakL,after.peakR);
            }
        }
        Metrics e0=new Metrics(),e1=new Metrics();
        PcmPlayback.Result before=PcmPlayback.play(original,PcmPlayback.PACKETS_PER_SECOND,new Clock(),
            packet->{pcmReport(packet,e0);return packet.length;},new PcmPlayback.Stop());
        PcmPlayback.Result after=PcmPlayback.play(adjusted,PcmPlayback.PACKETS_PER_SECOND,new Clock(),
            packet->{pcmReport(packet,e1);return packet.length;},new PcmPlayback.Stop());
        require(before.error==null&&after.error==null&&e1.peakL<e0.peakL&&e1.peakR==e0.peakR,"E calibrated packet routing");
        System.out.printf(Locale.ROOT,"E calibration digital peaks %d/%d -> %d/%d%n",e0.peakL,e0.peakR,e1.peakL,e1.peakR);
        for(SensaPreviewTarget target:SensaPreviewTarget.values()){
            Metrics a=new Metrics(),b=new Metrics();
            PcmPlayback.Result ar=SensaPcmPreviewPlayback.play(target,original,null,new Clock(),packet->{pcmReport(packet,a);return packet.length;},new PcmPlayback.Stop(),(n,x,y)->{});
            PcmPlayback.Result br=SensaPcmPreviewPlayback.play(target,adjusted,null,new Clock(),packet->{pcmReport(packet,b);return packet.length;},new PcmPlayback.Stop(),(n,x,y)->{});
            require(ar.error==null&&br.error==null&&a.peakL>0&&b.peakL>0&&b.peakL<=a.peakL&&b.peakR==a.peakR,target+" calibrated preview routing");
            System.out.printf(Locale.ROOT,"G-PCM-%s calibration digital peaks %d/%d -> %d/%d%n",target,a.peakL,a.peakR,b.peakL,b.peakR);
        }
    }
    private static Metrics calibrationSensa(PcmClip clip,SensaHdCapabilities caps,boolean universal){
        Metrics m=new Metrics();int pairs=caps.mode.pairs(),frames=(clip.pairCount()+pairs-1)/pairs;
        SensaHdPlayback.Source slots=(out,n)->{
            Arrays.fill(out,(short)0);int start=n*pairs*2;
            if(start<clip.samples.length)System.arraycopy(clip.samples,start,out,0,Math.min(out.length,clip.samples.length-start));
        };
        PcmPlayback.Writer writer=packet->{if(packet.length==SensaHdProtocol.REPORT_BYTES)compact(packet,m);else extended(packet,m);return packet.length;};
        PcmPlayback.Result result=universal?SensaHdPlayback.playUniversal(caps,slots,frames,new Clock(),writer,new PcmPlayback.Stop(),(n,a,b)->{}):
            SensaHdPlayback.play(caps.mode,slots,frames,new Clock(),writer,new PcmPlayback.Stop(),(n,a,b)->{});
        require(result.error==null&&m.maxBands<=caps.bands&&m.maxTransients<=caps.transients,"calibrated provider bounds");
        return m;
    }
    private static void play(String fixture,PcmClip decimated)throws Exception{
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
