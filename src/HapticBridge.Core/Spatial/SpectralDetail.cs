namespace HapticBridge.Core.Spatial;

/// <summary>
/// Supplemental high-band onset detail. This is spectral re-synthesis, not a
/// classifier, frequency shifter, source separator, or physical motor model.
/// Persistent bright energy is deliberately not synthesized by this default;
/// an explicit Presence/Air route may opt into other behavior and
/// its active target consumes the same-side detail budget.
/// </summary>
internal sealed class SpectralDetail
{
    // Fixed analysis bands 820..19000 Hz map monotonically onto distinct
    // carriers inside the existing validated 35..220 Hz digital range.
    // Keep the two lowest groups on the established Low/Body rendering path.
    private const int First=6, Count=8;
    private static readonly double[] Carrier=[140,150,165,180,190,200,210,220];
    // Relative headroom allocation for the optional detail layer, NOT a
    // controller gain or actuator response estimate. For a given RMS feature
    // this is less than a sixth of the existing default impact route slope.
    private const double DetailSlope=.35;
    private readonly double[] left=new double[Count],right=new double[Count];
    private long elapsedSamples;
    private readonly double strength, gain, width;
    private readonly Projection projection;
    private readonly bool separateAmbient;

    // Eight 5 ms hops span the spectral analysis window. Contrast with the
    // recent trough follows short accents through their body, without a
    // peak hold: a falling input immediately reduces the target and a steady
    // tone becomes its own baseline. Keep both sides and Low/Body separate.
    private const int Hops = 8;
    private readonly double[,] history = new double[2 * (Count + 2), Hops];
    private int hop;

    internal void Reset()
    {
        Array.Clear(history); Array.Clear(left); Array.Clear(right);
        hop = 0; elapsedSamples = 0;
    }

    private double Rise(int index, double level)
    {
        double baseline = level;
        for (int j = 0; j < Hops; j++)
            baseline = Math.Min(baseline, history[index, j]);
        history[index, hop] = level;
        return level - baseline;
    }

    // A single onset often lights up several neighboring filters. Rendering
    // their separate carriers causes beats unrelated to the source envelope.
    // Keep each local maximum (first of a tie) and share the strongest rise's
    // budget across resolved peaks. Low/Body and explicit routes get priority.
    private double Scale(Span<double> levels, double low, double body, double covered)
    {
        double previous = 0, strongest = 0, power = 0;
        for (int i = 0; i < levels.Length; i++)
        {
            double value = levels[i];
            if (value <= previous || (i + 1 < levels.Length && value < levels[i + 1]))
                levels[i] = 0;
            previous = value;
            strongest = Math.Max(strongest, levels[i]);
            power += levels[i] * levels[i];
        }
        double available = strongest - Math.Max(low, body);
        double budget = Math.Max(0, available * DetailSlope * gain - covered);
        return power > 1e-24 ? budget / Math.Sqrt(power) : 0;
    }

    internal SpectralDetail(SpatialProfile p)
    {
        var graph=p.Graph!;
        var voice=p.Voices.FirstOrDefault(v=>v.Match==Texture.Impact);
        gain=voice?.Gain??0;width=voice?.Width??0;
        strength=p.Strength*16000;projection=graph.Device;separateAmbient=graph.SeparateAmbient;
    }

    internal void Mix(Band[] fine, Feature[] features, Band low,Band body,
        double coveredL,double coveredR,SourceBand? suppressed,Span<double> mixed)
    {
        if(gain==0)return;
        Span<double> tl=stackalloc double[Count],tr=stackalloc double[Count];
        tl.Clear();tr.Clear();
        for(int i=0;i<Count;i++)
        {
            // Always advance history, including suppressed and diffuse hops.
            var b = fine[First+i];
            double l = Rise(2*i, b.Left), r = Rise(2*i+1, b.Right);
            if(suppressed==(i<3?SourceBand.Presence:SourceBand.Air))continue;
            var f=features[First+i];
            // Reject unresolved diffuse/antiphase fields, not centered cues.
            double confidence=separateAmbient?Math.Clamp((f.Direct-.35)/.65,0,1):1;
            tl[i]=l*confidence;tr[i]=r*confidence;
        }
        double sl = Scale(tl, Rise(2*Count, low.Left), Rise(2*Count+2, body.Left), coveredL);
        double sr = Scale(tr, Rise(2*Count+1, low.Right), Rise(2*Count+3, body.Right), coveredR);
        hop = (hop + 1) % Hops;
        for(int k=0;k<Count;k++)
        {
            double a=tl[k]*sl,b=tr[k]*sr;
            // Width and device projection share the profile's existing
            // semantics, with no manufactured stereo separation.
            double mid=(a+b)*.5, side=(b-a)*.5*width;
            if(projection==Projection.Mono)side=0;
            else if(projection==Projection.Swap)side=-side;
            a=mid-side;b=mid+side;
            // Attack 1 ms, release over one hop (5 ms). Preserve inter-block phase
            // and envelope; no per-block phase resets or zero-order clicks.
            if(a==0&&b==0&&left[k]<1e-8&&right[k]<1e-8){left[k]=right[k]=0;continue;}
            // Just as for measured event spectra, derive carrier phase from
            // the continuous sample timeline even after a fully silent interval.
            // Pausing a band until the next cue made an expired bright pulse
            // change the later cue's mixed energy and digital envelope.
            double step=Math.Tau*Carrier[k]/48000;
            double phase=(elapsedSamples*Carrier[k]%48000)*Math.Tau/48000;
            for(int i=0;i<mixed.Length;i+=2)
            {
                left[k]+=(a-left[k])/(a>left[k]?48:240);
                right[k]+=(b-right[k])/(b>right[k]?48:240);
                double wave=Math.Sin(phase)*strength;
                mixed[i]+=wave*left[k];mixed[i+1]+=wave*right[k];
                phase+=step;if(phase>=Math.Tau)phase-=Math.Tau;
            }
        }
        elapsedSamples+=mixed.Length/2;
    }
}
