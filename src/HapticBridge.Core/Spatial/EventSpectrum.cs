namespace HapticBridge.Core.Spatial;

// Relative spectral power of an isolated authorized physical effect, in the
// same fourteen logarithmic analysis bands as V2. No raw game audio retained.
public static class EventSpectrum
{
    public const int Count = 14;
    public static bool Valid(double[]? spectrum)
    {
        if (spectrum is not {Length:Count}) return false;
        double total=0;
        foreach(var power in spectrum) { if(power is not (>=0 and <=1))return false; total+=power; }
        return Math.Abs(total-1)<.001;
    }
    public static int Band(double hz)
    {
        var centers=SpatialEngine.FineFrequencies;
        for(int k=0;k<Count-1;k++)if(hz<Math.Sqrt(centers[k]*centers[k+1]))return k;
        return Count-1;
    }
}

// Preserve the existing event projection/envelope and distribute its power
// across tactile carriers instead of substituting one generic carrier. The
// common stereo limiter still bounds every sample. No actuator curve assumed.
internal sealed class EventSpectrumRenderer(int routeCount)
{
    private static readonly double[] Carriers=[35,45,55,68,82,98,115,130,145,160,175,190,205,220];
    private readonly double[] targetL=new double[routeCount*EventSpectrum.Count],targetR=new double[routeCount*EventSpectrum.Count];
    private readonly double[] left=new double[routeCount*EventSpectrum.Count],right=new double[routeCount*EventSpectrum.Count];
    private long elapsedSamples;
    public void Begin(){Array.Clear(targetL);Array.Clear(targetR);}
    public void Reset(){Begin();Array.Clear(left);Array.Clear(right);elapsedSamples=0;}
    public void RevokeRoute(int route)
    {
        int start=route*EventSpectrum.Count;
        Array.Clear(targetL,start,EventSpectrum.Count);Array.Clear(targetR,start,EventSpectrum.Count);
        Array.Clear(left,start,EventSpectrum.Count);Array.Clear(right,start,EventSpectrum.Count);
    }
    public void Add(int route,double l,double r,double[] spectrum)
    {
        for(int k=0;k<EventSpectrum.Count;k++)
        {
            int n=route*EventSpectrum.Count+k;
            // Independent emitters have no shared phase evidence. Combine
            // measured powers instead of coherently multiplying vibration.
            targetL[n]+=l*l*spectrum[k];targetR[n]+=r*r*spectrum[k];
        }
    }
    public void Mix(Route[] routes,SpatialProfile profile,Span<double> mixed)
    {
        for(int j=0;j<routes.Length;j++)
        {
            if(routes[j].Source!=SourceBand.Event)continue;
            var route=routes[j];
            for(int k=0;k<EventSpectrum.Count;k++)
            {
                int n=j*EventSpectrum.Count+k; double a=Math.Sqrt(targetL[n]),b=Math.Sqrt(targetR[n]);
                if(a==0&&b==0&&left[n]<1e-8&&right[n]<1e-8){left[n]=right[n]=0;continue;}
                bool steer=a+b>0;
                var voice=profile.Voices[route.Voice];
                // A profiler-selected carrier moves the spectral emphasis but
                // preserves the entire bounded monotonic 35..220 Hz range.
                double anchor=voice.Match==Texture.Sustained?68:125;
                double chosen=Math.Clamp(voice.CarrierHz,40,215),hz=Carriers[k];
                hz=hz<=anchor?35+(hz-35)*(chosen-35)/(anchor-35):chosen+(hz-anchor)*(220-chosen)/(220-anchor);
                double step=Math.Tau*hz/48000;
                // The carrier clock advances through silence regardless of
                // which routes/voices are present. Pausing an inactive band's
                // oscillator makes unrelated, fully expired sources alter
                // later waveforms and contaminates concurrent ablations.
                // Derive a bounded phase from the timeline only when active;
                // idle bands still cost no per-sample oscillator work.
                var (stepSin,stepCos)=Math.SinCos(step);
                var (sin,cos)=Math.SinCos((elapsedSamples*hz%48000)*Math.Tau/48000);
                double attack=1/(48*route.AttackMs),release=1/(48*route.ReleaseMs),strength=profile.Strength*16000;
                for(int i=0;i<mixed.Length;i+=2)
                {
                    left[n]+=(a-left[n])*(steer||a>left[n]?attack:release);
                    right[n]+=(b-right[n])*(steer||b>right[n]?attack:release);
                    double wave=sin*strength;
                    mixed[i]+=wave*left[n];mixed[i+1]+=wave*right[n];
                    double next=sin*stepCos+cos*stepSin;cos=cos*stepCos-sin*stepSin;sin=next;
                }
            }
        }
        elapsedSamples+=mixed.Length/2;
    }
}
