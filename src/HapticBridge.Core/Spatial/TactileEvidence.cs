namespace HapticBridge.Core.Spatial;

/// <summary>Private tactile evidence before game-specific routing; no audible PCM.
/// Four broad and fourteen fine bands, each with per-grip RMS/rise, signed
/// covariance pan/correlation and aggregate rise. Interchannel timing is separate.
/// A learned estimator is not yet qualified; this explicitly opted-in entry point
/// is for independent feasibility/replay. Default game capture is unchanged.</summary>
public static class TactileEvidence
{
    public const int Bands = 18, Fields = 7, Length = Bands * Fields + 2;
    public static bool Valid(ReadOnlySpan<double> frame)
    {
        if (frame.Length != Length) return false;
        for (int i = 0; i < Bands; i++)
        {
            var v = frame.Slice(i*Fields, Fields);
            if (v[0] is not (>=0 and <=2) || v[1] is not (>=0 and <=2) ||
                v[2] is not (>=0 and <=2) || v[3] is not (>=0 and <=2) ||
                v[4] is not (>=-1 and <=1) || v[5] is not (>=-1 and <=1) ||
                v[6] is not (>=0 and <=3)) return false;
        }
        return frame[^2] is >=-32 and <=32 && frame[^2] == Math.Truncate(frame[^2]) &&
            frame[^1] is >=0 and <=1;
    }

    /// <summary>Conservative oracle/estimator guard: no per-band side energy
    /// above the observed mixture. May lose partially cancelled effects;
    /// it deliberately cannot reconstruct unsupported energy.</summary>
    public static void Bound(ReadOnlySpan<double> predicted, ReadOnlySpan<double> observed, Span<double> output, bool redistribute=false)
        => BoundCore(predicted, observed, output, redistribute ? 1 : 0);

    /// <summary>Research-only local redistribution. Each observed band first
    /// reserves its own predicted energy; only surplus from immediate
    /// neighbors may cover a supported deficit. No cross-bank or cross-grip
    /// transfers. This caps feature energy, not physical actuator energy.
    /// </summary>
    public static void BoundAdjacent(ReadOnlySpan<double> predicted, ReadOnlySpan<double> observed, Span<double> output)
        => BoundCore(predicted, observed, output, 2);

    private static void BoundCore(ReadOnlySpan<double> predicted, ReadOnlySpan<double> observed, Span<double> output, int mode)
    {
        if (!Valid(predicted) || !Valid(observed) || output.Length != Length)
            throw new ArgumentException("Invalid tactile evidence");
        if (predicted.Overlaps(output) || observed.Overlaps(output))
            throw new ArgumentException("Tactile evidence inputs and output must not overlap");
        Span<double> adjacent=stackalloc double[Bands*2];
        if(mode==2)
        {
            AdjacentBudget(predicted,observed,adjacent,0,4);
            AdjacentBudget(predicted,observed,adjacent,4,Bands);
        }
        // Diagnostic alternative: preserve total per-grip evidence energy
        // within broad/fine banks rather than each bin. Partial cancellation
        // may depress individual mixed bins even when other bins support the
        // cue. The model may redistribute, never increase aggregate energy.
        Span<double> budget=stackalloc double[4];
        for(int bank=0;bank<2;bank++)
            for(int side=0;side<2;side++)
            {
                double p=0,m=0;
                for(int i=bank==0?0:4;i<(bank==0?4:Bands);i++)
                {
                    double a=predicted[i*Fields+side],b=observed[i*Fields+side];
                    p+=a*a;m+=b*b;
                }
                budget[bank*2+side]=p>0?Math.Min(1,Math.Sqrt(m/p)):0;
            }
        predicted.CopyTo(output);
        for (int i=0;i<Bands;i++)
        {
            var v=output.Slice(i*Fields,Fields);
            var m=observed.Slice(i*Fields,Fields);
            var l=v[0]; var r=v[1];
            v[0]=mode==2?adjacent[i*2]:mode==1?(m[0]>1e-9?l*budget[(i<4?0:2)]:0):Math.Min(l,m[0]);
            v[1]=mode==2?adjacent[i*2+1]:mode==1?(m[1]>1e-9?r*budget[(i<4?1:3)]:0):Math.Min(r,m[1]);
            double gl=l>0?v[0]/l:0,gr=r>0?v[1]/r:0;
            v[2]*=gl;v[3]*=gr;
            var e=Math.Sqrt(l*l+r*r);
            v[6]*=e>0?Math.Sqrt(v[0]*v[0]+v[1]*v[1])/e:0;
            if(v[0]==0 && v[1]==0 || m[5]<-.9 && Math.Abs(m[4])<.1) { v.Clear(); continue; }
            // Exact/coherent symmetric input cannot support new lateralization.
            if(m[5]>.99 && Math.Abs(m[4])<.01 && Math.Abs(m[0]-m[1])<1e-7)
            {
                double level=Math.Min(v[0],v[1]),rise=Math.Min(v[2],v[3]);
                v[0]=v[1]=level;v[2]=v[3]=rise;v[4]=0;
            }
            v[2]=Math.Min(v[2],v[0]);v[3]=Math.Min(v[3],v[1]);
            v[6]=Math.Min(v[6],Math.Sqrt(v[0]*v[0]+v[1]*v[1]));
            // Preserve estimated smoothed directional evidence, unless its
            // corresponding grip no longer has any physically supported energy.
            if(v[0]==0) v[4]=1;
            else if(v[1]==0) v[4]=-1;
        }
        // Do not let a predictor assert a timing cue absent from the signal.
        if(observed[^1]<=.4 || predicted[^2]!=observed[^2])
            output[^2]=output[^1]=0;
        else output[^1]=Math.Min(predicted[^1],observed[^1]);
    }

    private static void AdjacentBudget(ReadOnlySpan<double> predicted, ReadOnlySpan<double> observed,
        Span<double> levels, int begin, int end)
    {
        // Allocation in squared feature-amplitude units. First satisfy each
        // band locally, then share only unused observed energy from direct
        // neighbors. Donors distribute proportionally to each supported
        // neighbor's remaining demand; recipients cap at their demand.
        Span<double> assigned=stackalloc double[Bands];
        Span<double> deficit=stackalloc double[Bands];
        Span<double> surplus=stackalloc double[Bands];
        Span<double> extra=stackalloc double[Bands];
        for(int side=0;side<2;side++)
        {
            assigned.Clear();deficit.Clear();surplus.Clear();extra.Clear();
            for(int i=begin;i<end;i++)
            {
                double p=predicted[i*Fields+side],m=observed[i*Fields+side];
                double want=p*p,have=m*m;
                assigned[i]=Math.Min(want,have);
                deficit[i]=m>1e-9?Math.Max(0,want-assigned[i]):0;
                surplus[i]=Math.Max(0,have-assigned[i]);
            }
            for(int i=begin;i<end;i++)
            {
                double l=i>begin?deficit[i-1]:0,r=i+1<end?deficit[i+1]:0;
                double total=l+r;
                if(total<=0||surplus[i]<=0)continue;
                double supply=Math.Min(surplus[i],total);
                if(l>0)extra[i-1]+=supply*l/total;
                if(r>0)extra[i+1]+=supply*r/total;
            }
            for(int i=begin;i<end;i++)
                levels[i*2+side]=Math.Min(predicted[i*Fields+side],Math.Sqrt(assigned[i]+Math.Min(deficit[i],extra[i])));
        }
    }
}

internal sealed partial class Router
{
    internal void ObserveTactile(ReadOnlySpan<short> input, Span<double> evidence)
    {
        RequireEvidenceGraph();
        if(evidence.Length!=TactileEvidence.Length) throw new ArgumentException("Invalid evidence length");
        Analyze(input);
        for(int i=0;i<4;i++) Export(bands[i],Features[i],evidence.Slice(i*7,7));
        for(int i=0;i<14;i++) Export(fineBands[i],FineFeatures[i],evidence.Slice((i+4)*7,7));
        evidence[^2]=Timing.Samples;evidence[^1]=Timing.Confidence;
    }
    private static void Export(Band b, Feature f, Span<double> v)
    {
        v[0]=b.Left;v[1]=b.Right;v[2]=b.LeftFlux;v[3]=b.RightFlux;v[4]=f.Pan;v[5]=f.Correlation;v[6]=f.Flux;
    }
    private void RequireEvidenceGraph()
    {
        if(pipeline!=null || fineBands.Length!=14 || !graph.StereoFallback)
            throw new InvalidOperationException("Evidence requires opt-in fine V2 without mask");
    }
    internal SpatialEvent RunTactile(long frame, ReadOnlySpan<double> evidence, Span<short> output,
        ReadOnlySpan<Emitter> events, long now)
    {
        RequireEvidenceGraph();
        if(!TactileEvidence.Valid(evidence))throw new ArgumentException("Invalid tactile evidence");
        for(int i=0;i<4;i++)Features[i]=bands[i].ImportEvidence(evidence.Slice(i*7,7),i>=2);
        for(int i=0;i<14;i++)FineFeatures[i]=fineBands[i].ImportEvidence(evidence.Slice((i+4)*7,7),i>=6);
        Timing=graph.Timing?new((int)evidence[^2],evidence[^1]):default;
        return Synthesize(frame,output,events,now);
    }
}
