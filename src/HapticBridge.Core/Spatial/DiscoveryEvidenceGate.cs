using System.Text.RegularExpressions;

namespace HapticBridge.Core.Spatial;

// Evidence admissibility only. This does not infer the actual category from
// a label, bus, owner, level, position or spectrum. Independent measured
// lifecycle and semantic review remain required at the profiler call sites.
internal static class DiscoveryEvidenceGate
{
    private const RegexOptions Text=RegexOptions.IgnoreCase|RegexOptions.CultureInvariant;
    // Engine-agnostic namespace followed by numeric record identifiers.
    // E.g. "AssetClip Index 12 ID 34" is a lookup key, not an authored role.
    // A descriptive name with a numeric suffix ("Footstep_01") is retained.
    private static readonly Regex NumberedRecord=new(
        @"\A[\p{L}\p{N}_.-]{1,80}(?:\s+(?:index|id|record|slot)\s*[:=]?\s*\d+){1,4}\z",Text);
    private static readonly Regex NumericIdentity=new(
        @"\A(?:\d+(?:\.[a-z0-9]{2,5})?|(?:0x)?[0-9a-f]{8,}(?:\.[a-z0-9]{2,5})?|(?:event|clip|sound|source|buffer|record|index|id)[._ -]?\d+(?:\.[a-z0-9]{2,5})?)\z",Text);
    private static readonly Regex DeniedSampledPeak=new(
        @"(?<!not )\b(?:no|without(?:\s+any)?|lack(?:s|ing|ed)(?:\s+any)?)\s+(?:sharp|abrupt|pronounced|distinct)\s+(?:sampled\s+)?(?:peaks?|spikes?)\b",Text);

    internal static bool IdentityOnlyName(string? value)
    {
        if(string.IsNullOrWhiteSpace(value))return true;
        string label=value.Trim();
        return Guid.TryParse(label,out _)||NumberedRecord.IsMatch(label)||NumericIdentity.IsMatch(label)||
            label.Equals("unknown",StringComparison.OrdinalIgnoreCase)||
            label.Equals("AudioClip",StringComparison.OrdinalIgnoreCase)||
            label.Equals("AudioSource",StringComparison.OrdinalIgnoreCase)||
            label.Equals("GameObject",StringComparison.OrdinalIgnoreCase)||
            label.Equals("clip",StringComparison.OrdinalIgnoreCase)||
            label.Equals("source",StringComparison.OrdinalIgnoreCase)||
            label.Equals("event",StringComparison.OrdinalIgnoreCase)||
            label.Equals("sound",StringComparison.OrdinalIgnoreCase);
    }

    internal static bool OwnerOrTransportHint(string? value)
        =>value==null||value.StartsWith("Unity audio object ",StringComparison.OrdinalIgnoreCase)||
            value.Equals("OpenAL static buffer PCM fingerprint",StringComparison.OrdinalIgnoreCase)||
            value.Equals("OpenAL streaming PCM fingerprint unresolved",StringComparison.OrdinalIgnoreCase);

    private static bool RoleBearingBus(string? value)
    {
        if(IdentityOnlyName(value))return false;
        string leaf=value!.Trim().TrimEnd('/').Split('/')[^1].ToUpperInvariant();
        return !IdentityOnlyName(leaf)&&leaf is not
            ("BUS:" or "MASTER" or "DEFAULT" or "ROOT" or "MAIN" or "AUDIO" or "OUTPUT" or "SFX" or "EFFECTS");
    }

    internal static bool HasPositiveRoleContext(IEnumerable<EffectHistory> histories,Func<EffectHistory,string?> referenceAsset)
        =>histories.Any(h=>!IdentityOnlyName(h.Discovery?.Name)||RoleBearingBus(h.Discovery?.Bus)||
            !IdentityOnlyName(referenceAsset(h))||
            !OwnerOrTransportHint(h.Discovery?.SourceHint)&&!IdentityOnlyName(h.Discovery?.SourceHint));

    internal static bool RequiresPositiveRole(Sound category)
        =>category is Sound.Ambient or Sound.Dialogue or Sound.Music or Sound.Ui;

    // A high relative interior sample with actual measured spectrum, bounded
    // by two neighboring samples, is a pronounced sampled peak. This is NOT
    // an acoustic attack detector or an Impact classifier: sample gaps do not
    // establish an exact waveform. It only contradicts the narrow, explicit
    // assertion that the observed record has no sharp/abrupt peaks.
    internal static bool HasPronouncedSampledPeak(IEnumerable<EffectHistory> histories)
    {
        foreach(var history in histories)
        {
            if(!history.Complete||history.Points.Length<3)continue;
            var points=history.Points;
            for(int i=1;i<points.Length-1;i++)
            {
                var before=points[i-1];var peak=points[i];var after=points[i+1];
                if(peak.OffsetMs-before.OffsetMs is <=0 or >100||after.OffsetMs-peak.OffsetMs is <=0 or >100)continue;
                if(peak.Spectrum!=null&&peak.Level>0&&peak.Level>=4*Math.Max(before.Level,after.Level))return true;
            }
        }
        return false;
    }

    internal static string? Rejection(Sound category,string reason,EffectHistory[] histories,Func<EffectHistory,string?> referenceAsset)
    {
        if(RequiresPositiveRole(category)&&!HasPositiveRoleContext(histories,referenceAsset))
            return "Certain Ambient, Dialogue, Music or Ui classification requires positive source-role evidence; an opaque record identity, transport/owner context, position or envelope alone does not establish that role. Retain Unknown/uncertain when the role is unresolved.";
        if(DeniedSampledPeak.IsMatch(reason)&&HasPronouncedSampledPeak(histories))
            return "The source rationale explicitly denies sharp or abrupt peaks, but the same source has a measured pronounced interior sample. Re-examine the sampled envelope; this does not establish the semantic category.";
        return null;
    }
}
