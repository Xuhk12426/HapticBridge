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
    private readonly double[] phase=new double[Count], left=new double[Count],right=new double[Count];
    private readonly double strength, gain, width;
    private readonly Projection projection;
    private readonly bool separateAmbient;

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
        double energyL=0,energyR=0,maxL=0,maxR=0;
        for(int i=0;i<Count;i++)
        {
            if(suppressed==(i<3?SourceBand.Presence:SourceBand.Air))continue;
            var f=features[First+i];
            // Reject unresolved diffuse/antiphase fields, not centered cues.
            // Power-derived steering remains independent on opposing bands.
            double confidence=separateAmbient?Math.Clamp((f.Direct-.35)/.65,0,1):1;
            if(confidence==0)continue;
            var b=fine[First+i];
            // Relative-to-history positive spectral flux: no permanent
            // vibration for a constant high tone and no fixed output floor.
            double l=b.LeftFlux*confidence,r=b.RightFlux*confidence;
            tl[i]=l;tr[i]=r;
            energyL+=l*l;energyR+=r*r;
            maxL=Math.Max(maxL,l);maxR=Math.Max(maxR,r);
        }
        double totalL=Math.Sqrt(energyL),totalR=Math.Sqrt(energyR);
        // Adjacent constant-Q filters overlap. Limit their aggregate budget
        // to the strongest transient per channel, instead of treating each
        // filter as an independent sound and repeatedly increasing energy.
        // Softly taper detail when the same transient is already represented
        // by stronger Low/Body evidence on that side.
        double Scale(double total,double max,double lowFlux,double bodyFlux,double covered)
        {
            if(total<=1e-12)return 0;
            double available=max*Math.Clamp(1-Math.Max(lowFlux,bodyFlux)/(max+1e-12),0,1);
            double budget=Math.Max(0,available*DetailSlope*gain-covered);
            return budget/total;
        }
        double sl=Scale(totalL,maxL,low.LeftFlux,body.LeftFlux,coveredL);
        double sr=Scale(totalR,maxR,low.RightFlux,body.RightFlux,coveredR);
        for(int k=0;k<Count;k++)
        {
            double a=tl[k]*sl,b=tr[k]*sr;
            // Width and device projection share the profile's existing
            // semantics, with no manufactured stereo separation.
            double mid=(a+b)*.5, side=(b-a)*.5*width;
            if(projection==Projection.Mono)side=0;
            else if(projection==Projection.Swap)side=-side;
            a=mid-side;b=mid+side;
            // Attack 1 ms, short 12 ms release. Preserve inter-block phase
            // and envelope; no per-block phase resets or zero-order clicks.
            if(a==0&&b==0&&left[k]<1e-8&&right[k]<1e-8){left[k]=right[k]=0;continue;}
            double step=Math.Tau*Carrier[k]/48000;
            for(int i=0;i<mixed.Length;i+=2)
            {
                left[k]+=(a-left[k])/(a>left[k]?48:576);
                right[k]+=(b-right[k])/(b>right[k]?48:576);
                double wave=Math.Sin(phase[k])*strength;
                mixed[i]+=wave*left[k];mixed[i+1]+=wave*right[k];
                phase[k]+=step;if(phase[k]>=Math.Tau)phase[k]-=Math.Tau;
            }
        }
    }
}
