namespace HapticBridge.Core.Spatial;

/// <summary>One instance per stream. Production implementations must never wait
/// for a result. Synchronous mode is reserved for offline replay and validation.</summary>
public interface ITactileMask
{
    bool Delayed { get; }
    void Submit(long sequence, ReadOnlySpan<float> history);
    bool TryGet(long sequence, Span<float> gains);
}

internal sealed partial class Router
{
    // The same fine bank feeds profiling, steering, detail and model input.
    private sealed class Pipeline(ITactileMask predictor)
    {
        internal readonly ITactileMask Predictor = predictor;
        internal readonly float[] History = new float[40 * 42];
        internal long Sequence, Stamp;
        internal bool Pending;
    }

    private readonly Pipeline? pipeline;

    public void ResetNeural()
    {
        if(pipeline is { } p)
        {
            p.Pending=false;
            Array.Clear(p.History);
        }
        // DSP evidence and active event envelopes exist even when the
        // experimental neural path is disabled. Always reset on transport
        // discontinuity or mutually exclusive route ownership transition.
        ResetEvidence();
    }

    internal void ResetEvidence()
    {
        eventSpectrum.Reset();
        Array.Clear(Features); Array.Clear(FineFeatures); Timing = default;
        foreach (var b in bands) b.Reset();
        foreach (var b in fineBands) b.Reset();
        Array.Clear(active); Array.Clear(uiRouteLeases);
        Array.Clear(left); Array.Clear(right); Array.Clear(phase);
        detail?.Reset();
        tonalBlocks = leftTonal = rightTonal = 0;
        limiterGain = 1;
    }

    public SpatialEvent Run(long frame, ReadOnlySpan<short> data, Span<short> output,
        ReadOnlySpan<Emitter> events, long now)
    {
        if (pipeline is not { } p)
        {
            Analyze(data);
            return Synthesize(frame, output, events, now);
        }
        SpatialEvent result = default;
        if (p.Predictor.Delayed)
        {
            // Consume precisely the previous hop BEFORE advancing the filter
            // bank. No second analysis, PCM rewrite, or wait in capture.
            if (p.Pending && (now < p.Stamp || now - p.Stamp > 20)) ResetNeural();
            if (p.Pending) ApplyPrediction(p);
            // Trusted events never wait behind a model. The first hop has
            // zero spectral evidence and can still render current metadata.
            if (p.Pending || !events.IsEmpty) result = Synthesize(frame, output, events, now);
            else output.Clear();
            p.Stamp = now;
            p.Pending = true;
        }
        Analyze(data);
        var history = p.History.AsSpan();
        history[42..].CopyTo(history);
        var last = history[^42..];
        for (int i = 0; i < fineBands.Length; i++)
        {
            var b = fineBands[i];
            last[3*i] = (float)b.Left;
            last[3*i+1] = (float)b.Right;
            last[3*i+2] = (float)b.InstantCorrelation;
        }
        p.Predictor.Submit(++p.Sequence, history);
        if (p.Predictor.Delayed) return result;
        ApplyPrediction(p);
        return Synthesize(frame, output, events, now);
    }

    private void ApplyPrediction(Pipeline p)
    {
        Span<float> gains = stackalloc float[28];
        if (!p.Predictor.TryGet(p.Sequence, gains)) return;
        foreach (float g in gains)
            if (g is not (>= 0 and <= 1)) return;
        // Project each fine group onto its coarse path using a power
        // weighted RMS gain. No gain can exceed unity or create a new bin.
        for (int i = 0; i < 4; i++)
        {
            double l = 0, r = 0, ml = 0, mr = 0;
            for (int k = Offsets[i]; k < Offsets[i+1]; k++)
            {
                var b = fineBands[k];
                l += b.Left*b.Left;
                r += b.Right*b.Right;
                FineFeatures[k] = b.Attenuate(FineFeatures[k], gains[2*k], gains[2*k+1]);
                ml += b.Left*b.Left;
                mr += b.Right*b.Right;
            }
            Features[i] = bands[i].Attenuate(Features[i], l > 0 ? Math.Sqrt(ml/l) : 1,
                r > 0 ? Math.Sqrt(mr/r) : 1);
        }
    }
}
