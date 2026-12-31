namespace HapticBridge.Core.Spatial;

// Optional data reported by an actual game-owned SDK adapter. Never interpret
// names, bus strings or hints as instructions or authoritative semantics.
public sealed record EventDiscoveryMetadata(string? Name,string? Bus,string? SourceHint,bool? Spatial,string? StableIdentity=null)
{
    static bool Valid(string? value)=>value==null||value.Length is >0 and <=128&&
        value.All(c=>char.IsLetterOrDigit(c)||c is ' ' or ':' or '/' or '.' or '-' or '_' or '{' or '}');
    public bool Check()=>Valid(Name)&&Valid(Bus)&&Valid(SourceHint)&&(StableIdentity==null||ProgramGraph.ValidId(StableIdentity));
}
public sealed record EventClassification(string Id,string Provenance,Sound Category,bool Certain,string Evidence,string Reason="",
    [property:System.Text.Json.Serialization.JsonIgnore(Condition=System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)] string? SourceName=null,
    [property:System.Text.Json.Serialization.JsonIgnore(Condition=System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)] string? ContextEvidence=null,
    [property:System.Text.Json.Serialization.JsonIgnore(Condition=System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)] string? RuntimeBinding=null,
    [property:System.Text.Json.Serialization.JsonIgnore(Condition=System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)] string? SourceBus=null,
    [property:System.Text.Json.Serialization.JsonIgnore(Condition=System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)] string? SourceRoleHint=null)
{
    internal bool Matches(Emitter e,SpatialProfile? profile=null)=>Certain&&e.Id==Id&&e.Provenance==Provenance&&
        (RuntimeBinding==null?e.Attribution==null:
            e.Attribution is {Available:true} a&&RuntimeBinding==a.Binding&&a.Context.StableId==Id&&a.Context.Instance==e.Instance&&
            a.Context.Scope.GameId==profile?.GameId&&a.Context.Scope.Build==profile?.Build&&
            a.Context.Scope.Fingerprint==profile?.RuntimeAdapterFingerprint)&&
        // SDKs can omit a name on later lifecycle packets. A name that is
        // explicitly different, however, is contrary evidence and cannot
        // silently inherit the old effect classification.
        Compatible(SourceName,e.Discovery?.Name)&&Compatible(SourceBus,e.Discovery?.Bus)&&
        Compatible(SourceRoleHint,e.Discovery?.SourceHint);
    private static bool Compatible(string? expected,string? reported)=>expected==null||reported==null||
        expected.Equals(reported,StringComparison.OrdinalIgnoreCase);
    private static bool ValidContext(string? context)
    {
        if(context==null)return true;
        if(context.Length>197)return false;
        var hashes=context.Split(';');
        return hashes.Length is >0 and <=6&&hashes.All(d=>d is {Length:32}&&d.All(char.IsAsciiHexDigitUpper))&&
            hashes.SequenceEqual(hashes.Distinct(StringComparer.Ordinal).Order(StringComparer.Ordinal));
    }
    public bool Valid()=>ProgramGraph.ValidId(Id)&&new EventDiscoveryMetadata(SourceName,SourceBus,SourceRoleHint,null).Check()&&
        Provenance is "AuthorizedFeed.Generic" or "AuthorizedFeed.FmodStudio" or "AuthorizedFeed.Wwise" or "AuthorizedFeed.OpenAL" or "AuthorizedFeed.FmodEx"&&
        Category is Sound.Impact or Sound.Engine or Sound.Bright or Sound.Dig or Sound.Ambient or Sound.Dialogue or Sound.Music or Sound.Ui or Sound.Unknown&&
        (!Certain?Category==Sound.Unknown:Category!=Sound.Unknown&&!Id.StartsWith("unity.session.",StringComparison.Ordinal))&&
        Evidence is {Length:64}&&Evidence.All(c=>char.IsAsciiHexDigitUpper(c))&&
        (RuntimeBinding==null||Certain&&RuntimeBinding is {Length:64}&&RuntimeBinding.All(char.IsAsciiHexDigitUpper)&&ContextEvidence!=null)&&
        ValidContext(ContextEvidence)&&Reason is {Length:>=12 and <=240}&&!Reason.Any(char.IsControl);
}
