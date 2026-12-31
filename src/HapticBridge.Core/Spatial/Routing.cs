namespace HapticBridge.Core.Spatial;

public enum SourceBand { Low, Body, Presence, Air, Event }
public enum Sound { Any, Impact, Engine, Ambient, Bright, Dig, Dialogue, Music, Unknown, Ui }
public enum Phase { Start, Update, Stop }
public enum Projection { Stereo, Mono, Swap }
public sealed record Route(SourceBand Source, Sound Match, int Voice, double Minimum = .3,
    double AttackMs = 1, double ReleaseMs = 16, string? EventId = null, double Threshold = .008, int? SignatureCode = null, bool Suppress = false, string? EventProvenance = null,
    [property:System.Text.Json.Serialization.JsonIgnore(Condition=System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)] string? IntentionalUiEvidence = null)
{
    [System.Text.Json.Serialization.JsonIgnore]
    internal bool IntentionalUiCue=>IntentionalUiEvidence!=null;
}
public sealed record ProgramGraph(Route[] Routes, Projection Device = Projection.Stereo,
    bool StereoFallback = true, bool SeparateAmbient = true, bool Timing = true, bool SuppressTonalMix = true, bool FineSteering = false,
    bool HighDetail = false, bool PreferAuthorizedEffects = false)
{
    public static ProgramGraph Universal => new([
        new(SourceBand.Low,Sound.Impact,0), new(SourceBand.Low,Sound.Engine,1),
        new(SourceBand.Body,Sound.Impact,0,.45,1,9), new(SourceBand.Event,Sound.Dig,0,.5,1,22,"dig"),
        new(SourceBand.Event,Sound.Impact,0,.5,1,22,"cue")], FineSteering: true, HighDetail: true);

    public void Check(int voices)
    {
        if (!Enum.IsDefined(Device) || Routes is not { Length: >= 1 and <= 16 }) throw new InvalidDataException("Invalid projection or route count");
        if(Routes.Distinct().Count()!=Routes.Length)throw new InvalidDataException("Duplicate identical routes");
        foreach (var r in Routes)
            if (r is null || !Enum.IsDefined(r.Source) || !Enum.IsDefined(r.Match) ||
                r.Voice < 0 || r.Voice >= voices || r.Minimum is not (>= 0 and <= 1) ||
                r.AttackMs is not (>= .25 and <= 50) || r.ReleaseMs is not (>= 1 and <= 250) ||
                r.Threshold is not (>= .001 and <= 1) ||
                (r.Suppress && r.SignatureCode == null && !(r.Source==SourceBand.Event && r.EventId!=null)) ||
                (r.SignatureCode is int code && (r.Source == SourceBand.Event || code < 0 || code / 1000 != (int)r.Source ||
                    code % 1000 >= 900 || code % 100 >= 50)) ||
                (r.EventId != null && (r.Source != SourceBand.Event || !ValidId(r.EventId))) ||
                (r.EventProvenance != null && (r.Source != SourceBand.Event ||
                    r.EventProvenance is not ("HB_DIG_V1" or "Minetest.devtest.cue-v2" or
                    "AuthorizedFeed.Generic" or "AuthorizedFeed.FmodStudio" or "AuthorizedFeed.Wwise" or "AuthorizedFeed.OpenAL" or "AuthorizedFeed.FmodEx"))) ||
                (r.IntentionalUiCue && (r.Source!=SourceBand.Event||r.Match!=Sound.Ui||r.EventId==null||r.Suppress||!IntentionalUi.IsAuthorized(r.EventProvenance)||
                    r.IntentionalUiEvidence is not {Length:64}||!r.IntentionalUiEvidence.All(char.IsAsciiHexDigitUpper))) ||
                (r.Source != SourceBand.Event && r.Match is Sound.Dig or Sound.Music or Sound.Dialogue or Sound.Unknown or Sound.Ui))
                throw new InvalidDataException("Invalid source, classification, voice index, threshold or envelope");
    }
    internal static bool ValidId(string id)
    {
        if(id is not {Length:>0 and <=64})return false;
        // Called in the event renderer. Avoid the LINQ/string enumerator's
        // managed allocation on each live metadata update.
        foreach(char c in id)if(!char.IsAsciiLetterOrDigit(c)&&c is not ('_' or '-' or '.'))return false;
        return true;
    }
}

// Optional coordinates share the adapter's declared units. Pan is listener-relative rightward projection.
public readonly record struct Emitter(string Id, long Instance, Phase Phase, long Milliseconds,
    Sound Category, double? Pan, double Confidence, double Level, string Provenance,
    System.Numerics.Vector3? Position = null, System.Numerics.Vector3? Listener = null, string? Units = null, int Version = 1,
    double? ListenerYawRadians = null, double? ListenerPitchRadians = null, long Generation = 0, double[]? Spectrum = null, EventDiscoveryMetadata? Discovery=null)
{
    // Host-only. Never deserialize receipt authority from snapshots.
    internal ContextReceipt? Attribution {get;init;}
    internal bool Coalesced {get;init;}
}

public readonly record struct Feature(double Energy, double Pan, double Direct, double Correlation, double Flux, Sound Class);

internal sealed class Band(double hz, double q = 1)
{
    // Constant-Q biquad pair. Estimate covariance on a smoothed 5 ms hop, retain signed correlation.
    private readonly double alpha = Math.Sin(Math.Tau * hz / 48000) / (2 * q);
    private readonly double beta = 2 * Math.Cos(Math.Tau * hz / 48000);
    private double l1, l2, r1, r2, ll, rr, lr, mean;
    public double Left { get; private set; }
    public double Right { get; private set; }
    public double LeftFlux { get; private set; }
    public double RightFlux { get; private set; }
    private double leftMean, rightMean;

    private static double Flux(double energy, ref double average)
    {
        double rise = Math.Max(0, energy - average);
        average += (energy > average ? .6 : .08) * (energy - average);
        return rise;
    }

    private double Step(double x, ref double a, ref double b)
    {
        double y = (alpha * x + a) / (1 + alpha);
        a = beta * y + b;
        b = -alpha * x - (1 - alpha) * y;
        return y;
    }
    public double InstantCorrelation { get; private set; }
    internal void Reset()
    {
        Left = Right = LeftFlux = RightFlux = InstantCorrelation = 0;
        l1 = l2 = r1 = r2 = ll = rr = lr = mean = leftMean = rightMean = 0;
    }

    internal Feature Attenuate(Feature f, double l, double r)
    {
        // An unresolved field, coherent single source or opposite phase
        // cannot justify independent steering based on a model prediction.
        if (Math.Abs(f.Correlation) > .9 || f.Direct < .32)
            l = r = Math.Max(l, r);
        if (l == 1 && r == 1) return f;
        Left *= l; Right *= r;
        LeftFlux *= l; RightFlux *= r;
        double e = Math.Sqrt(Left*Left + Right*Right);
        double a = (1-f.Pan)*l*l, b = (1+f.Pan)*r*r;
        double pan = a+b > 0 ? (b-a)/(a+b) : 0;
        double direct = Math.Sqrt(pan*pan + (1-pan*pan)*Math.Pow(Math.Max(0, f.Correlation), 2));
        return f with { Energy=e, Flux=f.Energy > 0 ? f.Flux*e/f.Energy : 0, Pan=pan, Direct=direct };
    }

    internal Feature ImportEvidence(ReadOnlySpan<double> v, bool high)
    {
        Left=v[0]; Right=v[1]; LeftFlux=v[2]; RightFlux=v[3];
        double pan=v[4], corr=v[5], flux=v[6];
        double direct=Math.Sqrt(pan*pan+(1-pan*pan)*Math.Pow(Math.Max(0,corr),2));
        var kind=direct<.32?Sound.Ambient:flux>.012?Sound.Impact:high?Sound.Bright:Sound.Engine;
        return new(Math.Sqrt(Left*Left+Right*Right),pan,direct,corr,flux,kind);
    }

    public Feature Analyze(ReadOnlySpan<short> data, bool high)
    {
        double l = 0, r = 0, c = 0;
        for (int i = 0; i < data.Length; i += 2)
        {
            double x = Step(data[i] / 32768d, ref l1, ref l2), y = Step(data[i + 1] / 32768d, ref r1, ref r2);
            l += x * x; r += y * y; c += x * y;
        }
        InstantCorrelation = Math.Clamp(c / Math.Sqrt(l*r + 1e-18), -1, 1);
        Left = Math.Sqrt(l / 480);
        Right = Math.Sqrt(r / 480);
        LeftFlux = Flux(Left, ref leftMean);
        RightFlux = Flux(Right, ref rightMean);
        ll = .6 * ll + .4 * l; rr = .6 * rr + .4 * r; lr = .6 * lr + .4 * c;
        double e = Math.Sqrt((l + r) / 480), flux = Flux(e, ref mean);
        double pan = (rr - ll) / (ll + rr + 1e-12);
        double corr = Math.Clamp(lr / Math.Sqrt(ll * rr + 1e-18), -1, 1);
        // Normalized eigenvalue spread with anti-phase centre veto.
        double direct = Math.Sqrt(pan * pan + (1 - pan * pan) * Math.Pow(Math.Max(0, corr), 2));
        var kind = direct < .32 ? Sound.Ambient : flux > .012 ? Sound.Impact : high ? Sound.Bright : Sound.Engine;
        return new(e, pan, direct, corr, flux, kind);
    }
}

internal sealed partial class Router
{
    private readonly Band[] bands = [new(82), new(310), new(1300), new(4800)];
    public Feature[] Features { get; } = new Feature[4];
    // Fixed, narrow analysis bank. Covers 20 Hz to the last practical audible
    // band without adding a real-time model or allocating per PCM block.
    private static readonly double[] Centers = [32, 70, 145, 220, 340, 540, 820, 1300, 2100, 3400, 5500, 9000, 14500, 19000];
    private static readonly int[] Offsets = [0, 3, 6, 9, 14];
    private readonly Band[] fineBands;
    public Feature[] FineFeatures { get; }
    public static ReadOnlySpan<double> FineCenters => Centers;
    public Interchannel Timing { get; private set; }
    private int tonalBlocks, leftTonal, rightTonal;

    private static int UpdateGate(int count, double low, double body, double presence) =>
        body > .008 && presence > .008 && low < presence * 3 ? Math.Min(32, count + 1) : Math.Max(0, count - 3);
    private double limiterGain = 1;
    private readonly Emitter?[] active = new Emitter?[32];
    private readonly SpatialProfile profile;
    private readonly Dictionary<(string Provenance,string Id),EventClassification> discoveredClasses;
    private readonly ProgramGraph graph;
    private readonly double[] phase, left, right, targetL, targetR;
    private readonly EventSpectrumRenderer eventSpectrum;
    private readonly ContextLease?[] uiRouteLeases;
    private readonly double[] coverL = new double[Enum.GetValues<Sound>().Length], coverR = new double[Enum.GetValues<Sound>().Length];
    private readonly Route[] routes;
    private readonly SpectralDetail? detail;

    public Router(SpatialProfile settings, ITactileMask? mask)
    {
        profile = settings;
        discoveredClasses=(settings.Classifications??[]).Where(c=>c.Certain).ToDictionary(c=>(c.Provenance,c.Id));
        if (mask != null && settings.Graph!.FineSteering && settings.Graph.StereoFallback) pipeline = new(mask);
        graph = settings.Graph!;
        routes = [.. graph.Routes];
        fineBands = graph.FineSteering ? Centers.Select(hz => new Band(hz, 2.4)).ToArray() : [];
        FineFeatures = new Feature[fineBands.Length];
        if (graph.HighDetail && graph.FineSteering && graph.StereoFallback)
            detail = new SpectralDetail(profile);
        phase = new double[routes.Length]; left = new double[routes.Length]; right = new double[routes.Length];
        targetL = new double[routes.Length]; targetR = new double[routes.Length];
        eventSpectrum = new(routes.Length);
        uiRouteLeases=new ContextLease?[routes.Length];
    }
    private void Analyze(ReadOnlySpan<short> data)
    {
        for (int i = 0; i < 4; i++) Features[i] = bands[i].Analyze(data, i >= 2);
        for (int i = 0; i < fineBands.Length; i++) FineFeatures[i] = fineBands[i].Analyze(data, i >= 6);
        // Delay estimation is useful only for coherent two-channel audio; pure
        // mono/one-sided or silent blocks cannot provide meaningful evidence.
        Timing = graph.Timing ? Interchannel.Estimate(data) : default;
    }

    private SpatialEvent Synthesize(long frame, Span<short> output, ReadOnlySpan<Emitter> events, long now)
    {
        // Sustained energy spread into the vocal range is ambiguous. Gate it after 60 ms.
        tonalBlocks = UpdateGate(tonalBlocks, Features[0].Energy, Features[1].Energy, Features[2].Energy);
        leftTonal = UpdateGate(leftTonal, bands[0].Left, bands[1].Left, bands[2].Left);
        rightTonal = UpdateGate(rightTonal, bands[0].Right, bands[1].Right, bands[2].Right);

        // Require opposite spectral evidence across the bank. A quiet onset
        // need not account for a fixed fraction of the louder band's power.
        bool hasLeft = false, hasRight = false;
        foreach (var bin in fineBands)
        {
            hasLeft |= bin.Left > .008 && bin.Left > 2 * bin.Right;
            hasRight |= bin.Right > .008 && bin.Right > 2 * bin.Left;
        }
        Array.Clear(coverL); Array.Clear(coverR);
        // A normal Stop may leave a bounded release tail. The authority for
        // that tail is still the live source lease, even after active removal.
        for(int i=0;i<uiRouteLeases.Length;i++)
            if(uiRouteLeases[i]?.Revoked==true)RevokeUiRoute(i);
        for (int i = 0; i < active.Length; i++)
            if(active[i] is { } old)
            {
                // Expiry/Stop retain the normal envelope release. Loss of
                // positive authority is different: stop this exact cue
                // immediately, including its previously accumulated envelope.
                if(old.Category==Sound.Ui&&!IntentionalUi.Allows(profile,old))RevokeUiSlot(i,old);
                else if(now-old.Milliseconds>100||now<old.Milliseconds||old.Attribution?.Lease.Revoked==true)active[i]=null;
            }
        foreach (var ev in events[..Math.Min(events.Length, 32)])
        {
            if (ev.Version != 1 || ev.Instance <= 0 || !Enum.IsDefined(ev.Phase) || !Enum.IsDefined(ev.Category) ||
                ev.Confidence is not (>= 0 and <= 1) || ev.Level is not (>= 0 and <= 1) ||
                (ev.Pan.HasValue && ev.Pan.Value is not (>= -1 and <= 1)) ||
                (ev.Spectrum != null && !EventSpectrum.Valid(ev.Spectrum)) ||
                ev.Milliseconds > now || ev.Milliseconds < now - 100 || !ProgramGraph.ValidId(ev.Id)) continue;
            // Only a validated, exact game/profile identity may promote a
            // discovered unknown source. Authored categories are not overridden.
            var resolved=ev.Category==Sound.Unknown&&discoveredClasses.TryGetValue((ev.Provenance,ev.Id),out var classification)&&classification.Matches(ev,profile)?ev with {Category=classification.Category}:ev;
            if(resolved.Category is Sound.Unknown or Sound.Music or Sound.Dialogue||
                resolved.Category==Sound.Ui&&!IntentionalUi.Allows(profile,resolved)||!HasRenderableEventRoute(resolved))
            {
                // Silent/unrouted/suppressed sources must never consume the
                // bounded physical voice slots. Keep explicitly mapped
                // ambient effects possible, but not unselected background.
                // A stale nuisance update must not erase a newer voice.
                for(int i=0;i<active.Length;i++)
                    if(active[i] is {} oldEvent&&oldEvent.Instance==ev.Instance&&oldEvent.Id==ev.Id&&
                        oldEvent.Provenance==ev.Provenance&&oldEvent.Generation==ev.Generation&&oldEvent.Milliseconds<=ev.Milliseconds)
                    {
                        if(oldEvent.Category==Sound.Ui)RevokeUiSlot(i,oldEvent);
                        else active[i]=null;
                    }
                continue;
            }
            int existing = -1, free = -1;
            for (int j = 0; j < active.Length; j++)
            {
                if (active[j] is not { } item) { if (free < 0) free = j; continue; }
                if (item.Provenance == resolved.Provenance && item.Generation != resolved.Generation)
                { if(item.Category==Sound.Ui)RevokeUiSlot(j,item);else active[j]=null; if (free < 0) free = j; continue; }
                if (item.Instance == ev.Instance && item.Provenance == ev.Provenance)
                { existing = j; break; }
            }
            if (existing >= 0)
            {
                var item = active[existing]!.Value;
                if (item.Milliseconds > ev.Milliseconds || item.Id != ev.Id) continue;
                if(item.Category==Sound.Ui&&resolved.Category!=Sound.Ui)RevokeUiSlot(existing,item);
                active[existing] = resolved.Phase == Phase.Stop ? null : resolved;
            }
            else if (resolved.Phase == Phase.Start)
            {
                // A burst of intentional interface feedback must not displace
                // physical activity. Physical inputs can reclaim the oldest UI
                // slot at capacity; interface inputs never evict physical ones.
                if(free<0&&resolved.Category!=Sound.Ui)
                {
                    long oldest=long.MaxValue;
                    for(int j=0;j<active.Length;j++)
                        if(active[j] is {Category:Sound.Ui} queued&&queued.Milliseconds<oldest)
                        {oldest=queued.Milliseconds;free=j;}
                }
                if(free>=0&&(resolved.Category!=Sound.Ui||resolved.Level>0))
                {
                    if(active[free] is {Category:Sound.Ui} displaced)RevokeUiSlot(free,displaced);
                    active[free]=resolved;
                }
            }
        }
        Array.Clear(targetL); Array.Clear(targetR);
        eventSpectrum.Begin();
        for (int j = 0; j < routes.Length; j++)
        {
            var route = routes[j];
            if (route.Source != SourceBand.Event || route.Suppress) continue;
            foreach (var entry in active)
                if (entry is { } e && (route.EventId == null || route.EventId == e.Id) &&
                    (route.EventProvenance == null || route.EventProvenance == e.Provenance) &&
                    EventMatches(route, e.Category))
                {
                    // Explicit ID configuration wins over a category fallback,
                    // even if the explicit route's confidence gate rejects it.
                    if (SuppressEvent(e) || route.EventId == null && HasSpecificEventRoute(e)) continue;
                    // The authorized cue identity establishes the physical
                    // event; confidence is positional. An isolated 2D/unknown
                    // location must remain a centered tactile cue, not be
                    // dropped by a directional threshold. Never invent pan.
                    bool authorizedUnpositioned=(e.Pan==null||e.Confidence<route.Minimum)&&
                        (e.Category is Sound.Impact or Sound.Engine or Sound.Bright or Sound.Dig||e.Category==Sound.Ui&&route.IntentionalUiCue)&&
                        (e.Provenance is "AuthorizedFeed.Generic" or "AuthorizedFeed.FmodStudio" or "AuthorizedFeed.Wwise" or "AuthorizedFeed.OpenAL" or "AuthorizedFeed.FmodEx");
                    double confidence=authorizedUnpositioned?Math.Max(route.Minimum,e.Confidence):e.Confidence;
                    if (Project(j, e.Level, authorizedUnpositioned?0:e.Pan??0, confidence, out double l, out double r))
                    {
                        if(route.IntentionalUiCue)uiRouteLeases[j]=e.Attribution?.Lease;
                        // Dig is a transient; other explicit categories are not guessed.
                        int category = (int)(e.Category == Sound.Dig ? Sound.Impact : e.Category);
                        coverL[category] += l;
                        coverR[category] += r;
                        // Direct engine-provided spectrum is primary evidence. The
                        // HighDetail switch controls only inferred stereo fallback detail.
                        if (e.Spectrum is { } spectrum) eventSpectrum.Add(j, l, r, spectrum);
                        else { targetL[j] += l; targetR[j] += r; }
                    }
                }
        }
        int strongest = Signature.Strongest(Features);
        int learned = -1;
        if (Features[strongest].Flux >= .012)
        {
            int code = Signature.Code(strongest, Features[strongest]);
            for (int j = 0; j < routes.Length; j++)
                if (routes[j].SignatureCode == code) { learned = j; break; }
        }
        if (graph.StereoFallback)
            for (int j = 0; j < routes.Length; j++)
            {
                var route = routes[j];
                if (route.Source == SourceBand.Event || route.Suppress || route.SignatureCode != null && j != learned) continue;
                if (learned >= 0 && (int)route.Source == strongest && j != learned) continue;
                int band = (int)route.Source;
                var f = Features[band];
                if (route.SignatureCode == null && learned < 0 && TrySplit(j, band, f, graph.SuppressTonalMix && tonalBlocks >= 12))
                    continue;
                // Preserve a resolved fine split. For unresolved mixtures,
                // reject balanced coherent or anti-phase evidence. Local RMS
                // squares sum to coarse power before route projection.
                if (hasLeft && hasRight && learned < 0 && band < 2 &&
                    route.Match is Sound.Impact or Sound.Engine &&
                    (Math.Abs(f.Correlation) < .7 || Math.Abs(f.Pan) > .6))
                {
                    var source = bands[band];
                    LocalTarget(j, source.Left, source.LeftFlux, -1, leftTonal);
                    LocalTarget(j, source.Right, source.RightFlux, 1, rightTonal);
                    continue;
                }
                if (graph.SuppressTonalMix && tonalBlocks >= 12 && f.Class != Sound.Impact) continue;
                if (route.Match == Sound.Any || route.Match == f.Class)
                {
                    double pan = f.Pan;
                    if (Timing.Confidence > .4 && Math.Abs(pan) < .3 && Timing.Samples != 0)
                        pan = Math.Clamp(pan + Timing.Samples / 32d * Timing.Confidence, -1, 1);
                    Target(j, f.Energy * (graph.SeparateAmbient ? f.Direct : 1), pan, f.Direct,
                        graph.FineSteering && f.Correlation>.7 && Math.Abs(f.Pan)<.99);
                }
            }
        // Metadata is often partial. Preserve unrelated stereo evidence and
        // subtract at most the rendered metadata budget from same-class,
        // same-side stereo targets. This is a conservative overlap estimate,
        // not source separation; a coincident same-class source is ambiguous.
        Span<double> totalL = stackalloc double[coverL.Length], totalR = stackalloc double[coverR.Length];
        totalL.Clear(); totalR.Clear();
        int Category(Route route) => (int)(route.Match == Sound.Any ? Features[(int)route.Source].Class : route.Match);
        for (int j = 0; j < routes.Length; j++)
        {
            if (routes[j].Source == SourceBand.Event) continue;
            int category = Category(routes[j]);
            totalL[category] += targetL[j]; totalR[category] += targetR[j];
        }
        for (int j = 0; j < routes.Length; j++)
        {
            if (routes[j].Source == SourceBand.Event) continue;
            int category = Category(routes[j]);
            if (totalL[category] > 0) targetL[j] *= Math.Max(0, 1 - coverL[category] / totalL[category]);
            if (totalR[category] > 0) targetR[j] *= Math.Max(0, 1 - coverR[category] / totalR[category]);
        }
        Span<double> mixed = stackalloc double[480];
        mixed.Clear();
        for (int j = 0; j < routes.Length; j++)
        {
            var route = routes[j];
            var hz = profile.Voices[route.Voice].CarrierHz;
            // An emitter changing direction is still active. Slew both channels together
            // instead of leaving a long release on the previously dominant side.
            bool steer = route.Source == SourceBand.Event && targetL[j] + targetR[j] > 0;
            for (int i = 0; i < 480; i += 2)
            {
                left[j] += (targetL[j] - left[j]) / (48 * (steer || targetL[j] > left[j] ? route.AttackMs : route.ReleaseMs));
                right[j] += (targetR[j] - right[j]) / (48 * (steer || targetR[j] > right[j] ? route.AttackMs : route.ReleaseMs));
                double wave = Math.Sin(phase[j]) * profile.Strength * 16000;
                phase[j] = (phase[j] + Math.Tau * hz / 48000) % Math.Tau;
                mixed[i] += wave * left[j];
                mixed[i + 1] += wave * right[j];
            }
        }
        eventSpectrum.Mix(routes, profile, mixed);
        if(detail!=null)
        {
            // Fine filters overlap at the Presence/Air boundary. An active
            // explicitly routed high cue (or metadata impact) owns that
            // side's transient budget before complementary detail is mixed.
            double representedL=coverL[(int)Sound.Impact],representedR=coverR[(int)Sound.Impact];
            for(int j=0;j<routes.Length;j++)
                if(routes[j].Source is SourceBand.Presence or SourceBand.Air)
                { representedL+=targetL[j];representedR+=targetR[j]; }
            detail.Mix(fineBands,FineFeatures,bands[0],bands[1],representedL,representedR,
                learned>=0 && routes[learned].Suppress ? routes[learned].Source : null,mixed);
        }
        // One common stereo gain for a complete 5ms block preserves the
        // channel ratio and waveform when emitters would otherwise clip.
        // Immediate attenuation, gradual release, never boost above unity.
        double ceiling = 16000 * profile.Strength, peak = 0;
        foreach (double sample in mixed) peak = Math.Max(peak, Math.Abs(sample));
        double allowed = peak > ceiling ? ceiling / peak : 1;
        limiterGain = Math.Min(allowed, limiterGain + .1);
        for (int i = 0; i < output.Length; i++)
            output[i] = (short)Math.Clamp(mixed[i] * limiterGain, -ceiling, ceiling);
        var low = Features[0];
        return new(frame, low.Energy < .001 ? Texture.Silence : low.Class == Sound.Impact ? Texture.Impact : Texture.Sustained,
            low.Pan, Math.Min(1, low.Energy * 40) * low.Direct, low.Energy, low.Flux, low.Correlation);
    }
    private void RevokeUiSlot(int slot,Emitter emitter)
    {
        active[slot]=null;
        for(int i=0;i<routes.Length;i++)
            if(IntentionalUi.IsRoute(routes[i],emitter.Id,emitter.Provenance))
                RevokeUiRoute(i);
    }
    private void RevokeUiRoute(int i)
    {
        // Reset only this exact UI route. Valid simultaneous physical
        // routes are not reset, and an ordinary Stop with a valid lease
        // still releases.
        left[i]=right[i]=targetL[i]=targetR[i]=0;
        uiRouteLeases[i]=null;
        eventSpectrum.RevokeRoute(i);
    }
    private static bool EventMatches(Route route, Sound category) =>
        category==Sound.Ui ? route.IntentionalUiCue&&route.Match==Sound.Ui :
        route.Match == category || route.Match == Sound.Any &&
        category is not (Sound.Dialogue or Sound.Music or Sound.Unknown or Sound.Ambient or Sound.Ui);
    private bool HasRenderableEventRoute(Emitter emitter)
    {
        if(SuppressEvent(emitter))return false;
        foreach(var route in routes)
            if(route.Source==SourceBand.Event&&!route.Suppress&&
                (route.EventId==null||route.EventId==emitter.Id)&&
                (route.EventProvenance==null||route.EventProvenance==emitter.Provenance)&&
                EventMatches(route,emitter.Category)&&
                (emitter.Category!=Sound.Ui||profile.Voices[route.Voice].Gain>0&&
                    (emitter.Level==0||emitter.Level>=route.Threshold)))return true;
        return false;
    }
    private bool SuppressEvent(Emitter emitter)
    {
        foreach(var route in routes)
            if(route.Source==SourceBand.Event && route.Suppress && route.EventId==emitter.Id &&
                (route.EventProvenance==null || route.EventProvenance==emitter.Provenance) &&
                (route.Match==Sound.Any || route.Match==emitter.Category))return true;
        return false;
    }
    private bool HasSpecificEventRoute(Emitter emitter)
    {
        foreach (var route in routes)
            if (route.Source == SourceBand.Event && route.EventId == emitter.Id &&
                (route.EventProvenance == null || route.EventProvenance == emitter.Provenance) && EventMatches(route, emitter.Category)) return true;
        return false;
    }

    // Only separate resolvable sub-band evidence; never infer two independent
    // sources from an exact same-frequency mixture. Split a bounded coarse-band
    // energy budget, not the sum of narrow-filter gains.
    private bool TrySplit(int routeIndex, int band, Feature coarse, bool suppressSustain)
    {
        if (fineBands.Length == 0 || coarse.Energy < routes[routeIndex].Threshold) return false;
        var route = routes[routeIndex];
        int first = Offsets[band], end = Offsets[band + 1];
        double total = 0, leftPower = 0, rightPower = 0;
        for (int k = first; k < end; k++)
        {
            var f = FineFeatures[k];
            if (f.Energy < coarse.Energy * .15 || f.Direct < .4) continue;
            double power = f.Energy * f.Energy;
            total += power;
            if (f.Pan < -.4) leftPower += power;
            if (f.Pan > .4) rightPower += power;
        }
        if (total <= 0 || leftPower < total * .12 || rightPower < total * .12) return false;
        double l2 = 0, r2 = 0;
        for (int k = first; k < end; k++)
        {
            var f = FineFeatures[k];
            if (f.Energy < coarse.Energy * .15 || f.Direct < .4 ||
                (suppressSustain && f.Class != Sound.Impact) ||
                (route.Match != Sound.Any && route.Match != f.Class)) continue;
            double share = f.Energy * f.Energy / total;
            if (Project(routeIndex, coarse.Energy * (graph.SeparateAmbient ? f.Direct : 1), f.Pan, f.Direct, out double l, out double r))
            {
                // Weight powers, then take the RMS-equivalent amplitude.
                // Linear amplitude weighting by power share squared the
                // intended ratio and disproportionately weakened quiet sources.
                l2 += l*l*share; r2 += r*r*share;
            }
        }
        targetL[routeIndex] += Math.Sqrt(l2); targetR[routeIndex] += Math.Sqrt(r2);
        return true;
    }

    private void LocalTarget(int index, double energy, double flux, int side, int gate)
    {
        var route = routes[index];
        var kind = flux > .012 ? Sound.Impact : Sound.Engine;
        if (kind != Sound.Impact && graph.SuppressTonalMix && gate >= 12) return;
        if (route.Match == kind) Target(index, energy, side, 1);
    }

    private bool Project(int i, double level, double pan, double confidence, out double l, out double r,bool powerPan=false)
    {
        l = r = 0;
        var route = routes[i];
        if (confidence < route.Minimum || level < route.Threshold) return false;
        var v = profile.Voices[route.Voice];
        double g = Math.Min(1, level * 5) * v.Gain * .5;
        double d = pan * v.Width * confidence * (graph.Device == Projection.Mono ? 0 : graph.Device == Projection.Swap ? -1 : 1);
        if(powerPan)
        {
            // Coherent stereo covariance pan is a power imbalance, while
            // Project steers amplitudes. Convert the ratio exactly and
            // preserve the original total projected power. Metadata, hard
            // local evidence and unresolved/split mixtures keep their old
            // projection semantics; the shared ceiling still limits output.
            double amplitude=d/(1+Math.Sqrt(Math.Max(0,1-d*d)));
            g*=Math.Sqrt((1+d*d)/(1+amplitude*amplitude));
            d=amplitude;
        }
        l = g * (1 - d); r = g * (1 + d);
        return true;
    }

    private bool Target(int i, double level, double pan, double confidence,bool powerPan=false)
    {
        if (!Project(i, level, pan, confidence, out double l, out double r,powerPan)) return false;
        targetL[i] += l; targetR[i] += r;
        return true;
    }
}
