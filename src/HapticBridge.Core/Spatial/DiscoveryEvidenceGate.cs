using System.Text.Json;
using System.Text.RegularExpressions;
using System.Text.Json.Serialization;

namespace HapticBridge.Core.Spatial;

// Evidence availability only; never derive a semantic category from a string,
// spectrum, position, or sample envelope. Unknown is valid when these clues
// are ambiguous. Existing authored categories bypass discovered classification.
internal static class DiscoveryEvidenceGate
{
    private const RegexOptions Text=RegexOptions.IgnoreCase|RegexOptions.CultureInvariant;
    private static readonly Regex NumberedRecord=new(
        @"\A[\p{L}\p{N}_.-]{1,80}(?:\s+(?:index|id|record|slot)\s*[:=]?\s*\d+){1,4}\z",Text);
    private static readonly Regex NumericIdentity=new(
        @"\A(?:\d+(?:\.[a-z0-9]{2,5})?|(?:0x)?[0-9a-f]{8,}(?:\.[a-z0-9]{2,5})?|(?:event|clip|sound|source|buffer|record|index|id)[._ -]?\d+(?:\.[a-z0-9]{2,5})?)\z",Text);
    private static readonly HashSet<string> GenericWords=new(StringComparer.OrdinalIgnoreCase)
    {
        "unknown","generic","default","audio","audioclip","audiosource","gameobject","clip","source","event","sound",
        "buffer","record","index","id","slot","object","fixture","runtime","measured","observed","context","metadata",
        "transport","fingerprint","pcm","streaming","static","master","root","main","sfx","effect","effects","output","bus","group","channel","track","voice",
        "foo","bar","test","placeholder","unnamed","unassigned","none","temporary","temp"
    };

    internal static bool IdentityOnlyName(string? value)
    {
        if(string.IsNullOrWhiteSpace(value))return true;
        string label=value.Trim();
        if(Guid.TryParse(label,out _)||NumberedRecord.IsMatch(label)||NumericIdentity.IsMatch(label))return true;
        var tokens=Regex.Matches(label,@"[\p{L}]+").Select(m=>m.Value).ToArray();
        return tokens.Length==0||tokens.All(GenericWords.Contains);
    }

    internal static bool OwnerOrTransportHint(string? value)
        =>value==null||value.StartsWith("Unity audio object ",StringComparison.OrdinalIgnoreCase)||
            value.Equals("OpenAL static buffer PCM fingerprint",StringComparison.OrdinalIgnoreCase)||
            value.Equals("OpenAL streaming PCM fingerprint unresolved",StringComparison.OrdinalIgnoreCase);

    private static string Leaf(string value)=>value.Trim().TrimEnd('/').Split('/')[^1].Trim();
    private static bool RoleBearingBus(string? value)
        =>!IdentityOnlyName(value)&&!IdentityOnlyName(Leaf(value!))&&
            Leaf(value!).ToUpperInvariant() is not ("BUS:" or "MASTER" or "DEFAULT" or "ROOT" or "MAIN" or "AUDIO" or "OUTPUT" or "SFX" or "EFFECTS");

    internal static bool HasPositiveSpectrum(EffectHistory h)
        =>h.Points.Any(p=>double.IsFinite(p.Level)&&p.Level>0&&EventSpectrum.Valid(p.Spectrum));

    internal static bool HasMeasuredLifecycle(EffectHistory[] histories)
    {
        bool typed=histories.Any(x=>x.Context!=null);
        var measured=histories.Where(h=>h.Complete&&HasPositiveSpectrum(h)&&(!typed||h.Context?.Relations!=null)).ToArray();
        return measured.Any(h=>h.Points.Length>=2)||Instances(measured)>=2;
    }

    internal static int Instances(IEnumerable<EffectHistory> group)=>group.Where(h=>h.SessionId!=Guid.Empty)
        .Select(h=>(h.SessionId,h.Generation,h.Instance)).Distinct().Count();

    internal static string? Binding(EffectHistory[] group)
    {
        var h=group.FirstOrDefault(x=>x.Context?.Relations!=null);
        return h?.Context?.Binding(h.Discovery);
    }

    // Null means unavailable, not a contradiction. Different explicit
    // advisory contexts cannot be merged as positive role corroboration for
    // a single stable source; they can indicate a genuinely shared identity.
    internal static bool HasMetadataConflict(IEnumerable<EffectHistory> histories)
    {
        var group=histories.ToArray();
        var typed=group.Where(h=>h.Context!=null).ToArray();
        return typed.Any(h=>h.Context!.Relations==null||
                h.Context.Relations.MixerBus is {} bus&&h.Discovery?.Bus is {} reported&&!bus.Equals(reported,StringComparison.OrdinalIgnoreCase))||
            typed.Select(h=>h.Context!.Binding(h.Discovery)).Distinct().Skip(1).Any()||
            typed.GroupBy(h=>(h.SessionId,h.Instance)).Any(g=>g.Count()>1)||
            group.Any(h=>h.MetadataConflict)||Different(h=>h.Discovery?.Name)||
            Different(h=>h.Discovery?.Bus)||Different(h=>h.Discovery?.SourceHint);
        bool Different(Func<EffectHistory,string?> selector)
            =>group.Select(selector).OfType<string>().Distinct(StringComparer.OrdinalIgnoreCase).Skip(1).Any();
    }

    internal sealed record RoleClue(string Kind,string Value);
    // Distinct attributable fields, not two variations of the same label.
    // Same-kind repeats don't provide independent provenance, and generic
    // owner labels are never promoted merely because a source is spatial.
    internal static RoleClue[] Context(IEnumerable<EffectHistory> histories,Func<EffectHistory,string?> referenceAsset)
    {
        var clues=new List<RoleClue>();
        void Add(string kind,string? text,bool specific)
        {
            if(!specific||text==null)return;
            var value=text.Trim();
            if(!clues.Any(c=>c.Kind==kind&&c.Value.Equals(value,StringComparison.OrdinalIgnoreCase)))clues.Add(new(kind,value));
        }
        foreach(var h in histories)
        {
            var d=h.Discovery;
            if(h.Context?.Relations is {} r)
            {
                Add("direct-descriptor",r.Member,!IdentityOnlyName(r.Member));
                Add("direct-mixer-bus",r.MixerBus,RoleBearingBus(r.MixerBus));
            }
            Add("reported-name",d?.Name,!IdentityOnlyName(d?.Name));
            Add("reported-bus",d?.Bus,RoleBearingBus(d?.Bus));
            Add("reported-source-context",d?.SourceHint,!OwnerOrTransportHint(d?.SourceHint)&&!IdentityOnlyName(d?.SourceHint));
            var asset=referenceAsset(h);
            Add("content-matched-asset",asset,!IdentityOnlyName(asset));
        }
        return clues.ToArray();
    }
    private static string ContextToken(string value)
    {
        string leaf=Leaf(value);
        int dot=leaf.LastIndexOf('.');
        if(dot>0&&leaf[(dot+1)..].ToUpperInvariant() is "WAV" or "OGG" or "MP3" or "FLAC" or "AIFF" or "AAC" or "OPUS" or "WEM")
            leaf=leaf[..dot];
        return string.Concat(leaf.Where(char.IsLetterOrDigit)).ToUpperInvariant();
    }
    internal static bool HasCorroboratingContext(IEnumerable<EffectHistory> histories,Func<EffectHistory,string?> referenceAsset)
    {
        var group=histories.ToArray();
        if(HasMetadataConflict(group))return false;
        if(group.Any(h=>h.Context!=null))
        {
            // Do not fuse unrelated instances or grant a category from caller,
            // owner, two labels, or two copies of a single SDK field.
            static bool Specific(string? s)=>!IdentityOnlyName(s)&&
                !Enum.GetNames<Sound>().Any(k=>string.Concat(ContextToken(s!).Where(char.IsLetter))==k.ToUpperInvariant());
            return group.Any(h=>h.Complete&&HasPositiveSpectrum(h)&&
                h.Context?.Relations is {Link:RuntimeLink.DescriptorArgument or RuntimeLink.SourceDescriptor,
                    DescriptorType:not null,Member:{} member} r&&Specific(member)&&
                new[]{r.MixerBus,referenceAsset(h)}.Any(v=>RoleBearingBus(v)&&Specific(v)&&ContextToken(v!)!=ContextToken(member)));
        }
        var clues=Context(group,referenceAsset);
        // Multiple actual fields are a minimum opportunity for corroboration,
        // not proof of consistency or category truth. A single exact matched
        // asset still identifies a source, not its full semantic role. An
        // actual typed authored category is already authoritative elsewhere,
        // and a future typed relation may carry its own provenance.
        return clues.Any(a=>clues.Any(b=>a.Kind!=b.Kind&&ContextToken(a.Value)!=ContextToken(b.Value)));
    }

    internal sealed record SampleFacts(
        [property:JsonPropertyName("historyIndex")] int HistoryIndex,
        [property:JsonPropertyName("sampleCount")] int SampleCount,
        [property:JsonPropertyName("firstOffsetMs")] int FirstOffsetMs,
        [property:JsonPropertyName("lastOffsetMs")] int LastOffsetMs,
        [property:JsonPropertyName("peakOffsetMs")] int PeakOffsetMs,
        [property:JsonPropertyName("peakLevel")] double PeakLevel,
        [property:JsonPropertyName("sampleSpanMs")] int SampleSpanMs,
        [property:JsonPropertyName("maxSampleGapMs")] int MaxSampleGapMs,
        [property:JsonPropertyName("firstToPeak")] double? FirstToPeak,
        [property:JsonPropertyName("sampleMeanToPeak")] double? SampleMeanToPeak,
        [property:JsonPropertyName("complete")] bool Complete,
        [property:JsonPropertyName("durationMs")] int DurationMs,
        [property:JsonPropertyName("maxRise")] double? MaxRise,
        [property:JsonPropertyName("maxFall")] double? MaxFall,
        [property:JsonPropertyName("peakBandHz")] double? PeakBandHz,
        [property:JsonPropertyName("peakBandPower")] double? PeakBandPower,
        [property:JsonPropertyName("positionCount")] int PositionCount,
        [property:JsonPropertyName("downsampled")] bool Downsampled);
    private static SampleFacts Describe(int index,EffectHistory h)
    {
        var p=h.Points;
        var peak=p.OrderByDescending(x=>x.Level).First();
        int gap=0;
        for(int i=1;i<p.Length;i++)gap=Math.Max(gap,p[i].OffsetMs-p[i-1].OffsetMs);
        var deltas=p.Zip(p.Skip(1),(a,b)=>b.Level-a.Level).ToArray();
        int band=peak.Level>0&&EventSpectrum.Valid(peak.Spectrum)?Array.IndexOf(peak.Spectrum!,peak.Spectrum!.Max()):-1;
        return new(index,p.Length,p[0].OffsetMs,p[^1].OffsetMs,peak.OffsetMs,peak.Level,
            p[^1].OffsetMs-p[0].OffsetMs,gap,peak.Level>0?Math.Round(p[0].Level/peak.Level,6):null,
            peak.Level>0?Math.Round(p.Average(x=>x.Level)/peak.Level,6):null,h.Complete,h.DurationMs,
            deltas.Length==0?null:Math.Max(0,deltas.Max()),deltas.Length==0?null:Math.Max(0,-deltas.Min()),
            band<0?null:SpatialEngine.FineFrequencies[band],band<0?null:peak.Spectrum![band],
            p.Count(x=>x.RelativePosition!=null),h.Downsampled);
    }
    // Bounded, deterministic representatives from actual histories: prefer
    // complete, measured, well-sampled records. No invented waveform or
    // unmeasured tail. Tiny positive peak value is retained unrounded.
    internal static IEnumerable<EffectHistory> Representatives(EffectHistory[] histories)
        =>histories.Where(h=>h.Points.Length>0).OrderByDescending(h=>h.Complete)
            .ThenByDescending(h=>h.Context!=null).ThenByDescending(HasPositiveSpectrum).ThenByDescending(h=>h.Points.Length)
            .ThenBy(h=>h.CaptureId).Take(3);
    internal static SampleFacts[] Facts(EffectHistory[] histories)
        =>Representatives(histories).Select((h,i)=>Describe(i,h)).ToArray();
    internal static readonly string[] ClaimFields=["sampleCount","firstOffsetMs","lastOffsetMs","peakOffsetMs","peakLevel",
        "sampleSpanMs","maxSampleGapMs","firstToPeak","sampleMeanToPeak","durationMs","maxRise","maxFall","peakBandHz","peakBandPower","positionCount"];
    internal static bool MatchesClaim(EffectHistory[] histories,JsonElement claim,bool requireTyped=false)
    {
        if(claim.ValueKind!=JsonValueKind.Object||!claim.TryGetProperty("historyIndex",out var ix)||
            ix.ValueKind!=JsonValueKind.Number||!ix.TryGetInt32(out int index)||
            !claim.TryGetProperty("fact",out var kind)||kind.ValueKind!=JsonValueKind.String||
            !claim.TryGetProperty("value",out var value)||value.ValueKind!=JsonValueKind.Number||
            !value.TryGetDouble(out double actual)||!double.IsFinite(actual))return false;
        if(requireTyped&&!Representatives(histories).Where((_,i)=>i==index)
            .Any(h=>h.Context?.Relations!=null&&h.Complete&&HasPositiveSpectrum(h)))return false;
        var fact=Facts(histories).FirstOrDefault(f=>f.HistoryIndex==index);
        if(fact==null)return false;
        double? expected=kind.GetString() switch
        {
            "sampleCount"=>fact.SampleCount,"firstOffsetMs"=>fact.FirstOffsetMs,"lastOffsetMs"=>fact.LastOffsetMs,
            "peakOffsetMs"=>fact.PeakOffsetMs,"peakLevel"=>fact.PeakLevel,"sampleSpanMs"=>fact.SampleSpanMs,
            "maxSampleGapMs"=>fact.MaxSampleGapMs,"firstToPeak"=>fact.FirstToPeak,"sampleMeanToPeak"=>fact.SampleMeanToPeak,
            "durationMs"=>fact.DurationMs,"maxRise"=>fact.MaxRise,"maxFall"=>fact.MaxFall,
            "peakBandHz"=>fact.PeakBandHz,"peakBandPower"=>fact.PeakBandPower,"positionCount"=>fact.PositionCount,_=>null
        };
        // JSON round-trips the displayed sample fact exactly. In particular,
        // tiny measured positives are not treated as zero by an absolute epsilon.
        return expected.HasValue&&actual==expected.Value;
    }
}
