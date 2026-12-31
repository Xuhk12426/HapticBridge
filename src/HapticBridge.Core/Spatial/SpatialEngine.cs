using System.Text.Json;
using System.Text.Json.Serialization;

namespace HapticBridge.Core.Spatial;

public enum Texture { Silence, Impact, Sustained, MidHigh }
public readonly record struct SpatialEvent(long Frame, Texture Kind, double Pan, double Confidence,
    double Bass, double Onset, double Coherence);

public sealed record Voice(Texture Match, double Gain, double Width, double CarrierHz);
public sealed record SpatialProfile(int Version, double Strength, Voice[] Voices)
{
    public const int MaxProfileBytes=65536;
    public const int MaxClassifications=128;
    public ProgramGraph? Graph { get; init; }
    public string? Build {get;init;}
    public string? GameId {get;init;}
    [JsonIgnore(Condition=JsonIgnoreCondition.WhenWritingNull)]
    public ProfileRoute? Route {get;init;}
    [JsonIgnore(Condition=JsonIgnoreCondition.WhenWritingNull)]
    public string? RuntimeAdapterFingerprint {get;init;}
    [JsonIgnore(Condition=JsonIgnoreCondition.WhenWritingNull)]
    public EventClassification[]? Classifications {get;init;}
    [JsonIgnore(Condition=JsonIgnoreCondition.WhenWritingNull)]
    public int? EngineDefaultsRevision {get;init;}
    internal Emitter Classify(Emitter ev)
    {
        if(ev.Category!=Sound.Unknown||Classifications==null)return ev;
        foreach(var c in Classifications)
            if(c.Matches(ev,this))
                return ev with {Category=c.Category};
        return ev;
    }
    public static SpatialProfile Universal => Default with { Version=2, Graph=ProgramGraph.Universal };
    public static SpatialProfile Default => new(1, .35, [
        new(Texture.Impact, 1, 1, 125), new(Texture.Sustained, .35, .85, 68)]);
    public SpatialProfile WithAuthorizedEventDefaults()
    {
        if (Version != 2 || Graph == null) return this;
        var routes = Graph.Routes.ToList();
        foreach (var category in new[]{Sound.Impact, Sound.Engine, Sound.Bright, Sound.Dig})
        {
            int voice=category==Sound.Engine&&Voices.Length>1?1:0;
            var formerDefault=new Route(SourceBand.Event,category,voice,.5,1,22);
            var currentDefault=formerDefault with {Threshold=.002};
            // Migrate only byte-for-byte former generated category templates.
            // Any specific event route, custom voice/envelope/threshold or
            // already revised profile is retained; a user can intentionally
            // select the old threshold after migration.
            if(EngineDefaultsRevision.GetValueOrDefault()<2)
                for(int i=0;i<routes.Count;i++)
                    if(routes[i]==formerDefault)routes[i]=currentDefault;
            if(routes.Count<16&&!routes.Any(r=>r.Source==SourceBand.Event&&r.EventId==null&&r.Match==category))
                routes.Add(currentDefault);
        }
        return this with {Graph=Graph with {Routes=routes.ToArray()},EngineDefaultsRevision=2};
    }

    public static readonly JsonSerializerOptions Options = new()
    {
        AllowDuplicateProperties = false,
        UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow,
        RespectRequiredConstructorParameters = true,
        Converters = { new JsonStringEnumConverter(allowIntegerValues: false) }
    };

    public static SpatialProfile Parse(string json)
    {
        if (System.Text.Encoding.UTF8.GetByteCount(json) > MaxProfileBytes) throw new InvalidDataException("Oversized profile");
        var profile = JsonSerializer.Deserialize<SpatialProfile>(json, Options) ?? throw new InvalidDataException();
        profile.Validate();
        return profile;
    }

    public void Validate()
    {
        static bool Within(double x, double limit) => x >= 0 && x <= limit;
        if (Version is not (1 or 2) || (Version==2)!=(Graph!=null) || (EngineDefaultsRevision is int revision&&(Version!=2||revision is <1 or >2)) || !Within(Strength, 1) || Voices is not { Length: >= 1 and <= 8 } ||
            Voices.Any(v => v is null || !Enum.IsDefined(v.Match) || v.Match == Texture.Silence ||
                !Within(v.Gain, 1) || !Within(v.Width, 1) || !Within(v.CarrierHz, 220) || v.CarrierHz < 35))
            throw new InvalidDataException("Invalid spatial profile");
        if(RuntimeAdapterFingerprint!=null&&(Route!=ProfileRoute.Engine||RuntimeAdapterFingerprint.Length!=64||!RuntimeAdapterFingerprint.All(char.IsAsciiHexDigitUpper)))throw new InvalidDataException("Invalid runtime adapter identity");
        if (Build is {Length:>128} || GameId is {Length:>80} || Route is {} route && !Enum.IsDefined(route))throw new InvalidDataException("Invalid identity");
        Graph?.Check(Voices.Length);
        if(Classifications!=null&&(GameId==null||Build==null||Route!=ProfileRoute.Engine||Classifications.Length>MaxClassifications||
           Classifications.Any(c=>c==null||!c.Valid()||c.RuntimeBinding!=null&&RuntimeAdapterFingerprint==null)||
           Classifications.Select(c=>(c.Provenance,c.Id)).Distinct().Count()!=Classifications.Length))
            throw new InvalidDataException("Invalid bounded discovered-event classifications.");
        if(Graph!=null&&(Graph.Routes.Any(r=>r.IntentionalUiCue&&!IntentionalUi.HasValidatedSource(this,r))||
            Graph.Routes.Where(r=>r.IntentionalUiCue).GroupBy(r=>(r.EventId,r.EventProvenance)).Any(g=>g.Count()!=1)))
            throw new InvalidDataException("Intentional UI feedback requires a validated exact engine-source classification and route.");
    }
}

/// <summary>One stream per instance. 5 ms interleaved signed stereo at 48 kHz.</summary>
public sealed class SpatialEngine
{
    private readonly SpatialProfile profile;
    private readonly double[] phase, left, right;
    private double lowL, lowR, dcL, dcR, history;
    private long frame;
    private readonly Router? router;
    public Interchannel Timing => router?.Timing??default;
    public ReadOnlySpan<Feature> Features => router?.Features;
    public ReadOnlySpan<Feature> FineFeatures => router?.FineFeatures;
    public static ReadOnlySpan<double> FineFrequencies => Router.FineCenters;

    private int reset;
    public void Discontinuity() => Interlocked.Exchange(ref reset, 1);

    public SpatialEngine(SpatialProfile settings) : this(settings, null) { }

    public SpatialEngine(SpatialProfile settings, ITactileMask? mask)
    {
        settings.Validate();
        profile = settings with { Voices = [.. settings.Voices] };
        if(profile.Graph!=null)router=new(profile, mask);
        phase = new double[profile.Voices.Length];
        left = new double[phase.Length];
        right = new double[phase.Length];
    }

    public SpatialEvent Render(ReadOnlySpan<short> input, Span<short> output, ReadOnlySpan<Emitter> events = default, long? milliseconds = null)
    {
        if (input.Length != 480 || output.Length != 480) throw new ArgumentException("Expected 240 frames");
        if(router!=null)
        {
            if (Interlocked.Exchange(ref reset, 0) != 0) router.ResetNeural();
            var resultV2=router.Run(frame,input,output,events,milliseconds??frame/48);
            frame+=240;
            return resultV2;
        }
        if(Interlocked.Exchange(ref reset,0)!=0)
        {lowL=lowR=dcL=dcR=history=0;Array.Clear(phase);Array.Clear(left);Array.Clear(right);}
        double l = 0, r = 0, cross = 0, total = 0;
        for (int i = 0; i < 480; i += 2)
        {
            double a = input[i] / 32768d, b = input[i+1] / 32768d;
            // One-pole 24 Hz DC rejection and 180 Hz bass extraction.
            dcL += .00314 * (a - dcL);
            dcR += .00314 * (b - dcR);
            lowL += .02329 * (a - dcL - lowL);
            lowR += .02329 * (b - dcR - lowR);
            l += lowL * lowL;
            r += lowR * lowR;
            cross += lowL * lowR;
            total += a*a + b*b;
        }
        double bass = Math.Sqrt((l+r)/480);
        double onset = Math.Max(0, bass-history);
        history += (bass > history ? .65 : .08) * (bass-history);
        double coherence = Math.Clamp(cross / Math.Sqrt(l*r + 1e-18), -1, 1);
        double pan = (r-l)/(r+l+1e-12);
        double confidence = Math.Min(1, bass*40) * Math.Max(Math.Abs(pan), Math.Max(0, coherence));
        Texture kind = total < .001 ? Texture.Silence :
            l+r < .1*total ? Texture.MidHigh :
            onset > .012 ? Texture.Impact : Texture.Sustained;
        var result = new SpatialEvent(frame, kind, pan, confidence, bass, onset, coherence);
        Synthesize(kind, bass, pan, confidence, output);
        return result;
    }

    // Use separate instances for observation and tactile rendering; imported
    // evidence does not advance the waveform filter histories.
    public void ObserveTactile(ReadOnlySpan<short> input, Span<double> evidence)
    {
        if(input.Length!=480 || router==null)throw new ArgumentException("Expected fine V2 and 240 stereo frames");
        if (Interlocked.Exchange(ref reset,0)!=0) router.ResetEvidence();
        router.ObserveTactile(input,evidence);
    }

    public SpatialEvent RenderTactile(ReadOnlySpan<double> evidence, Span<short> output,
        ReadOnlySpan<Emitter> events=default, long? milliseconds=null)
    {
        if(output.Length!=480 || router==null)throw new ArgumentException("Expected fine V2 and 240 stereo frames");
        if (Interlocked.Exchange(ref reset,0)!=0) router.ResetEvidence();
        var result=router.RunTactile(frame,evidence,output,events,milliseconds??frame/48);
        frame+=240;return result;
    }

    public void RenderDig(string message, Span<short> output)
    {
        if (output.Length != 480) throw new ArgumentException("Expected 240 frames");
        Synthesize(Texture.Impact, .2, DigAdapter.Parse(message), 1, output);
    }

    private void Synthesize(Texture kind, double bass, double pan, double confidence, Span<short> output)
    {
        frame += 240;
        for (int i = 0; i < 480; i += 2)
        {
            double a = 0, b = 0;
            for (int j = 0; j < phase.Length; j++)
            {
                var v = profile.Voices[j];
                double gain = v.Match == kind ? Math.Min(1, bass*5) * v.Gain : 0;
                double direction = pan * confidence * v.Width;
                double speed = gain > 0 ? .025 : .0015;
                left[j] += speed * (gain * (1-direction)*.5 - left[j]);
                right[j] += speed * (gain * (1+direction)*.5 - right[j]);
                double wave = Math.Sin(phase[j]);
                phase[j] = (phase[j] + Math.Tau*v.CarrierHz/48000) % Math.Tau;
                a += left[j]*wave;
                b += right[j]*wave;
            }
            output[i] = Limit(a);
            output[i+1] = Limit(b);
        }
    }

    private short Limit(double x) => (short)(Math.Clamp(x,-1,1)*profile.Strength*16000);
}
