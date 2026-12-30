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
    [property:System.Text.Json.Serialization.JsonIgnore(Condition=System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)] string? SourceName=null)
{
    internal bool Matches(Emitter e)=>Certain&&e.Id==Id&&e.Provenance==Provenance&&
        // SDKs can omit a name on later lifecycle packets. A name that is
        // explicitly different, however, is contrary evidence and cannot
        // silently inherit the old effect classification.
        (SourceName==null||e.Discovery?.Name==null||SourceName.Equals(e.Discovery.Name,StringComparison.OrdinalIgnoreCase));
    public bool Valid()=>ProgramGraph.ValidId(Id)&&new EventDiscoveryMetadata(SourceName,null,null,null).Check()&&
        Provenance is "AuthorizedFeed.Generic" or "AuthorizedFeed.FmodStudio" or "AuthorizedFeed.Wwise" or "AuthorizedFeed.OpenAL" or "AuthorizedFeed.FmodEx"&&
        Category is Sound.Impact or Sound.Engine or Sound.Bright or Sound.Dig or Sound.Ambient or Sound.Dialogue or Sound.Music or Sound.Ui or Sound.Unknown&&
        (!Certain?Category==Sound.Unknown:Category!=Sound.Unknown)&&
        Evidence is {Length:64}&&Evidence.All(c=>char.IsAsciiHexDigitUpper(c))&&Reason is {Length:>=12 and <=240}&&!Reason.Any(char.IsControl);
}
