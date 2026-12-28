using HapticBridge.Core.Spatial;

internal static class EnvelopeAudit
{
    private static double Tone(double hz,int n)=>Math.Sin(Math.Tau*hz*n/48000d);
    private static short Q(double a)=>(short)Math.Clamp(Math.Round(a*32767),short.MinValue,short.MaxValue);
    // Independently chosen frequencies and timing, not internal filter centers.
    public static void Run()
    {
        Console.WriteLine("renderer,fixture,ms,input_l_rms,input_r_rms,output_l_rms,output_r_rms");
        foreach(var (name,p) in FullSpectrumAudit.Profiles())
            foreach(string fixture in new[]{"bright-pulses","bright-am","bright-steady","chasing-pan","quiet-high-with-bass","quiet-high-alone","broadband-impact","sweep"})
            {
                var engine=new SpatialEngine(p);short[] x=new short[480],y=new short[480];double sweepPhase=0;
                for(int b=0;b<400;b++)
                {
                    for(int i=0;i<240;i++)
                    {
                        int n=b*240+i;double t=n/48000d,L=0,R=0,fade=Math.Clamp(Math.Min((t-.1)*100,(1.7-t)*100),0,1);
                        double pulse=t>.1&&t<1.7?Math.Clamp(Math.Min((t-.1)%.19*400,(.055-(t-.1)%.19)*200),0,1):0;
                        switch(fixture)
                        {
                            case "bright-pulses":R=.30*pulse*Tone(12137,n);break;
                            case "bright-am":R=.3*fade*(.13+.87*Math.Pow(Tone(5.7,n),2))*Tone(8173,n);break;
                            case "bright-steady":R=.3*fade*Tone(15319,n);break;
                            case "chasing-pan":
                                double pan=Math.Clamp(2*(t-.1)/1.6-1,-1,1),a=.32*pulse*Tone(9371,n);
                                L=a*Math.Sqrt((1-pan)/2);R=a*Math.Sqrt((1+pan)/2);break;
                            case "quiet-high-with-bass":L=.35*fade*Tone(96,n);goto case "quiet-high-alone";
                            case "quiet-high-alone":R=.10*pulse*Tone(12683,n);break;
                            case "broadband-impact":
                                double hit=t-.35; if(hit>=0&&hit<.1)R=Math.Clamp(hit*500,0,1)*Math.Exp(-hit*35)*(.12*Tone(117,n)+.10*Tone(3677,n)+.08*Tone(11293,n)+.05*Tone(18821,n));break;
                            case "sweep":
                                double hz=20*Math.Pow(1000,Math.Clamp((t-.1)/1.6,0,1));sweepPhase+=Math.Tau*hz/48000;
                                R=.28*fade*Math.Sin(sweepPhase);break;
                        }
                        x[i*2]=Q(L);x[i*2+1]=Q(R);
                    }
                    engine.Render(x,y);
                    double il=0,ir=0,ol=0,or=0;
                    for(int i=0;i<480;i+=2)
                    {il+=(double)x[i]*x[i];ir+=(double)x[i+1]*x[i+1];ol+=(double)y[i]*y[i];or+=(double)y[i+1]*y[i+1];}
                    Console.WriteLine(FormattableString.Invariant($"{name},{fixture},{b*5},{Math.Sqrt(il/240):F3},{Math.Sqrt(ir/240):F3},{Math.Sqrt(ol/240):F3},{Math.Sqrt(or/240):F3}"));
                }
            }
    }
}
