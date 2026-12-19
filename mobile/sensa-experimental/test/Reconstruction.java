package dev.kishilab.diagnostics;

import java.util.*;
import static dev.kishilab.diagnostics.SensaHdProtocol.*;

public class Reconstruction {
    static class Clock implements PcmPlayback.Clock {
        long now;
        public long now(){return now;}
        public void waitUntil(long deadline,PcmPlayback.Stop stop){now=deadline;}
    }

    public static void main(String[] args) {
        for (Route route:Route.values()) for(boolean g:new boolean[]{false,true}) {
            SensaHdCapabilities c=SensaHdCapabilities.forApprovedRoute(route);
            System.out.print(route+(g?" G ":" F "));
            for(String kind:"har tone glide step ramp close wide hit quiet noise rest".split(" ")) {
                Random random=new Random(args.length==0?42:813);
                double phase=random.nextDouble()*6, slope=args.length==0?500:735;
                int count=600/c.frameMillis;
                double[] target=new double[count], level=new double[count];
                SensaHdPlayback.Source source=(pcm,n)->{
                    Arrays.fill(pcm,(short)0);
                    for(int i=0;i<c.mode.pairs();i++){
                        double t=(n*c.mode.pairs()+i)/4000., time=(n+.5)*c.frameMillis/1000.;
                        double hz=kind.equals("step")?(n%4<2?110:310):173.7+phase;
                        double a=kind.equals("ramp")?.75*t/.6:.75;
                        double x=a*Math.sin(phase+2*Math.PI*hz*t);
                        target[n]=hz;
                        level[n]=a*63;
                        switch(kind){
                            case "glide":
                                double u=t%.3;
                                x=a*Math.sin(phase+2*Math.PI*u*(80+slope*u/2));
                                target[n]=80+slope*(time%.3); break;
                            case "close": case "wide":
                                x=.5*Math.sin(phase+2*Math.PI*hz*t)+.36*Math.sin(2*Math.PI*(hz+(kind.equals("close")?26:126))*t);
                                level[n]=31.5; break;
                            case "hit": case "quiet": x=i==6?(kind.equals("hit")?1:.04):0; break;
                            case "noise": x=random.nextDouble()*1.6-.8; break;
                            case "rest": x=0; break;
                        }
                        if (kind.equals("har")) {
                            double angle=(n*c.mode.pairs()+i)*2*Math.PI/4000;
                            pcm[2*i]=(short)(24576*Math.sin(100*angle));
                            pcm[2*i+1]=(short)(16384*Math.sin(300*angle));
                            continue;
                        }
                        pcm[2*i]=(short)Math.round(32767*x);
                        if(kind.equals("tone")) pcm[2*i+1]=(short)Math.round(16384*Math.sin(600*Math.PI*t));
                    }
                };
                List<byte[]> packets=new ArrayList<>();
                PcmPlayback.Writer w=b->{packets.add(b.clone());return b.length;};
                PcmPlayback.Stop stop=new PcmPlayback.Stop();
                PcmPlayback.Result r=g?SensaHdPlayback.playUniversal(c,source,count,new Clock(),w,stop,(i,j,k)->{}):
                        SensaHdPlayback.play(c.mode,source,count,new Clock(),w,stop,(i,j,k)->{});
                if(r.error!=null) throw new AssertionError(r.error);
                if (kind.equals("har")) {
                    SensaExtendedReport.Frame pair=SensaExtendedReport.decode(packets.get(4));
                    for (SensaExtendedReport.Grip grip:pair.grips)
                        System.out.print(grip.bands[0].amplitudes[0]+"/"+grip.bands[0].frequencies[0]+" ");
                    continue;
                }
                double freq=0,amp=0,previous=0,jump=0;
                int peak=0,mixed=0;
                for(int n=0;n<count;n++){
                    SensaExtendedReport.Frame frame=SensaExtendedReport.decode(packets.get(Math.min(n+1,packets.size()-1)));
                    SensaExtendedReport.Grip grip=frame.grips[0];
                    if(!kind.equals("tone")) for(SensaExtendedReport.Band b:frame.grips[1].bands)
                        for(int v:b.amplitudes) if(v!=0) throw new AssertionError("leak");
                    double f=SensaSpectralRenderer.hertz(grip.bands[0].frequencies[0]);
                    if(n>0) jump+=Math.abs((f-previous)-(target[n]-target[n-1]));
                    previous=f;
                    freq+=Math.abs(target[n]-f);
                    for(int v:grip.bands[0].amplitudes) amp+=Math.abs(level[n]-v)/4;
                    boolean first=false,second=false;
                    for(int b=0;b<grip.bandCount;b++){
                        double delta=SensaSpectralRenderer.hertz(grip.bands[b].frequencies[0])-target[n];
                        first|=Math.abs(delta)<5;
                        second|=Math.abs(delta-(kind.equals("close")?26:126))<5;
                        for(int v:grip.bands[b].amplitudes)peak=Math.max(peak,v);
                    }
                    if(first&&second)mixed++;
                    for(int i=0;i<grip.transientCount;i++)peak=Math.max(peak,grip.transients[i].amplitude);
                }
                if(kind.equals("glide")) System.out.printf(Locale.ROOT,"delta %.2f ",jump/(count-1));
                System.out.printf(Locale.ROOT,"%s %.2f ",kind,kind.matches("wide|close")?100.*mixed/count:
                    kind.matches("hit|quiet|noise|rest")?peak:kind.equals("ramp")?amp/count:freq/count);
            }
            System.out.println();
        }
    }
}
