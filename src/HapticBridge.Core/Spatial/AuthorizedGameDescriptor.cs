using System.Text.Json;

namespace HapticBridge.Core.Spatial;

public sealed record DeclaredEffect(string Id,Sound Category);
// Optional manifest supplied by the developer's authorized exporter build.
// This is bounded declared capability, never code, a DLL hook, an assertion
// of permission or proof that the executable actually exports anything.
public sealed record AuthorizedGameDescriptor(int Version,EventAdapter Adapter,bool CompleteEffects,DeclaredEffect[] Effects, string EngineVersion, string MiddlewareVersion,string[]? AudioAssets=null,string[]? AdapterAssets=null, string? IntegrationKind=null)
{
    public const string FileName="hapticbridge.effects.json";
    [System.Text.Json.Serialization.JsonIgnore]
    public string? LogEnvironment => Adapter switch {EventAdapter.FmodStudio=>"HB_EVENT_FEED",EventAdapter.FmodEx=>"HB_FMODEX_EVENT_FEED",EventAdapter.OpenAL=>"HB_OPENAL_EVENT_FEED",EventAdapter.Wwise=>"HB_WWISE_EVENT_FEED",EventAdapter.Generic=>"HB_GENERIC_EVENT_FEED",_=>null};
    private static bool ValidAsset(string? value)=>value is {Length:>0 and <=160}&&!Path.IsPathRooted(value)&&
        value.Split('/').All(part=>part.Length>0&&part!="."&&part!=".."&&part.All(c=>char.IsLetterOrDigit(c)||c is ' ' or '.' or '-' or '_'));
    private static bool ValidVersion(string? v)=>v is {Length:>0 and <=80}&&v.All(c=>char.IsAsciiLetterOrDigit(c)||c is ' ' or '.' or '-' or '_' or '+');
    // Parsing the bounded descriptor is also used by build fingerprinting;
    // never resolve a declared path outside the selected installation root.
    internal static AuthorizedGameDescriptor? Parse(ReadOnlySpan<byte> bytes)
    {
        var data=JsonSerializer.Deserialize<AuthorizedGameDescriptor>(bytes,SpatialProfile.Options);
        if(data is not {Version:1,Effects:{Length:<=128}}||data.LogEnvironment==null||(data.IntegrationKind is not (null or "DeveloperExporter" or "ReusableRuntime"))||(data.IntegrationKind=="ReusableRuntime"&&data.CompleteEffects)||(data.CompleteEffects&&data.Effects.Length==0)||
            !ValidVersion(data.EngineVersion)||!ValidVersion(data.MiddlewareVersion)||
            data.Effects.Any(e=>e==null||!ProgramGraph.ValidId(e.Id)||e.Category is not (Sound.Impact or Sound.Engine or Sound.Bright or Sound.Dig)) ||
            data.Effects.Select(e=>e.Id).Distinct(StringComparer.Ordinal).Count()!=data.Effects.Length||
            (data.AudioAssets is {} assets&&(assets.Length>64||assets.Any(a=>!ValidAsset(a))||assets.Distinct(StringComparer.OrdinalIgnoreCase).Count()!=assets.Length))||
            (data.AdapterAssets is {} adapters&&(adapters.Length>64||adapters.Any(a=>!ValidAsset(a))||adapters.Distinct(StringComparer.OrdinalIgnoreCase).Count()!=adapters.Length))||
            ((data.AudioAssets?.Length??0)+(data.AdapterAssets?.Length??0)>64)) return null;
        return data;
    }
    public static AuthorizedGameDescriptor? Read(Game game)
    {
        if(game.Folder==null)return null;
        string path=Path.Combine(game.Folder,FileName);
        if(!File.Exists(path))return null;
        try
        {
            using var stream=Files.OpenScopedRead(game.Folder,path);
            if(stream.Length is <2 or >32768)return null;
            byte[] bytes=new byte[(int)stream.Length];stream.ReadExactly(bytes);
            if(stream.Length!=bytes.Length)return null;
            return Parse(bytes);
        }
        catch(Exception e) when(e is IOException or InvalidDataException or UnauthorizedAccessException or JsonException){return null;}
    }
}
