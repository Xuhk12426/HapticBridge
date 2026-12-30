package dev.kishilab.diagnostics;
import java.util.*;
public final class SensaMeterReferenceTests {
  static final class Clock implements PcmPlayback.Clock {long t;public long now(){return t;}public void waitUntil(long d,PcmPlayback.Stop s){t=d;}}
  static int gripPeak(SensaExtendedReport.Grip grip){int max=0;for(int i=0;i<grip.bandCount;i++)for(int v:grip.bands[i].amplitudes)max=Math.max(max,v);for(int i=0;i<grip.transientCount;i++)max=Math.max(max,grip.transients[i].amplitude);return max;}
  public static void main(String[] args){
    // Verify the exact positive/negative PCM rail and true silence.
    if(PcmStrength.stereoPeaks(new short[]{Short.MIN_VALUE,Short.MAX_VALUE},0,2)!=((32768L<<32)|32767))throw new AssertionError("PCM rails");
    if(PcmStrength.codeForPeak(32768,63)!=63 || PcmStrength.codeForPeak(0,63)!=0 || PcmStrength.codeForPeak(130,63)!=0)throw new AssertionError("Protocol quantization");
    for(boolean universal:new boolean[]{false,true}) for(SensaHdProtocol.Route route:SensaHdProtocol.Route.values()){
      SensaHdProtocol.Mode[] modes=universal?new SensaHdProtocol.Mode[]{SensaHdCapabilities.forApprovedRoute(route).mode}:route.modes();
      for(SensaHdProtocol.Mode mode:modes){
        int total=0,errors=0,over=0;double mae=0;int maxError=0;
        for(int sideIndex=0;sideIndex<2;sideIndex++) for(int freq:sideIndex==0?new int[]{35,60,120,220,380}:new int[]{41,73,143,247,391}) for(int peak:new int[]{500,1000,4000,16000,32767}){
          final int side=sideIndex; int pairs=mode.pairs(); int slots=12;int[] maximum={0},meter={0},packets={0};Clock clock=new Clock();
          PcmPlayback.Stop stop=new PcmPlayback.Stop();
          SensaHdPlayback.Source audio=(stereo,k)->{for(int i=0;i<pairs;i++)stereo[2*i+side]=(short)Math.round(peak*Math.sin(2*Math.PI*freq*(k*pairs+i)/4000.0+(side==0?.29:.817)));PcmPlayback.recordSignal(stereo,0,stereo.length);long meterValue=PcmPlayback.takePeaks();meter[0]=Math.max(meter[0],side==0?(int)(meterValue>>>32):(int)meterValue);};
          PcmPlayback.Writer writer=bytes->{SensaExtendedReport.Frame f=SensaExtendedReport.decode(bytes);if(gripPeak(f.grips[1-side])!=0)throw new AssertionError("Opposite grip output");if(packets[0]++>3)maximum[0]=Math.max(maximum[0],gripPeak(f.grips[side]));return bytes.length;};
          PcmPlayback.Result result=universal?SensaHdPlayback.playUniversal(SensaHdCapabilities.forApprovedRoute(route),audio,slots,clock,writer,stop,(a,b,c)->{}):SensaHdPlayback.play(mode,audio,slots,clock,writer,stop,(a,b,c)->{});
          if(result.error!=null)throw new AssertionError(result.error); int ref=(int)Math.round(meter[0]*63.0/32768); int e=Math.abs(maximum[0]-ref); total++;mae+=e;maxError=Math.max(maxError,e);if(e>1)errors++;if(maximum[0]>ref+1)over++;
          if(e>2)System.out.printf("%s %s %dHz input=%d ref=%d actual=%d%n",universal?"G":"F",mode,freq,peak,ref,maximum[0]);
        }
        System.out.printf(Locale.ROOT,"%s %s %d cases MAE %.2f max %d >1 error %d overshoot %d%n",universal?"G":"F",mode,total,mae/total,maxError,errors,over);
        if(errors!=0)throw new AssertionError("Steady tone outside the independent 6-bit PCM peak reference: "+mode);
      }
    }
  }
}
