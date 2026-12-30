using System.Globalization;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace HapticBridge.Core.Spatial;

// Only textual, deliberately generated authoring metadata shipped with an
// installed game. These are advisory authoring clues: no proprietary bank
// parsing, no loaded runtime proof, and an event ID is not a voice/node ID.
public sealed record WwiseGeneratedEvent(uint Id,string Name);
public sealed record WwiseGeneratedInfo(string? GeneratorVersion,WwiseGeneratedEvent[] Events,bool EventsTruncated,bool Ambiguous,
    string Evidence="Generated authoring metadata; not live runtime, node or category proof");

public static class WwiseGeneratedMetadata
{
    internal const int ProjectLimit=65536,HeaderLimit=262144;
    private static readonly Regex Version=new(@"\A[0-9]{4}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,6}\z",RegexOptions.CultureInvariant|RegexOptions.NonBacktracking);
    private static readonly Regex EventsNamespace=new(@"\bnamespace\s+EVENTS\s*\{([^{}]*)\}",RegexOptions.CultureInvariant|RegexOptions.NonBacktracking);
    private static readonly Regex EventDeclaration=new(@"\bstatic\s+const\s+AkUniqueID\s+([A-Za-z_][A-Za-z0-9_]{0,95})\s*=\s*([0-9]{1,10})U\s*;",RegexOptions.CultureInvariant|RegexOptions.NonBacktracking);

    internal static IEnumerable<string> Directories(string root,string? exe)
    {
        yield return Path.Combine(root,"GeneratedSoundBanks");
        if(exe!=null)yield return Path.Combine(root,Path.GetFileNameWithoutExtension(exe)+"_Data","StreamingAssets","Audio","GeneratedSoundBanks");
    }
    // Deliberately ignore ProjectInfo CacheRoot and Paths, which may name
    // authoring machines, other installations or inaccessible directories.
    internal static string? ParseGenerator(ReadOnlySpan<byte> bytes)
    {
        if(bytes.Length is <2 or >ProjectLimit)return null;
        try{
            using var json=JsonDocument.Parse(bytes.ToArray(),new JsonDocumentOptions{MaxDepth=16});
            static JsonElement? Single(JsonElement element,string key)
            {
                if(element.ValueKind!=JsonValueKind.Object)return null;JsonElement? result=null;
                foreach(var property in element.EnumerateObject())if(property.Name==key)
                {if(result!=null)return null;result=property.Value;}
                return result;
            }
            var projectInfo=Single(json.RootElement,"ProjectInfo");
            var project=projectInfo is {} info?Single(info,"Project"):null;
            var generator=project is {} value?Single(value,"Generator"):null;
            string? version=generator is {ValueKind:JsonValueKind.String}?generator.Value.GetString():null;
            return version!=null&&Version.IsMatch(version)?version:null;
        }catch(JsonException){return null;}
    }
    internal static WwiseGeneratedEvent[] ParseEvents(ReadOnlySpan<byte> bytes,out bool truncated,out bool ambiguous)
    {
        truncated=false;ambiguous=false;
        if(bytes.Length is <1 or >HeaderLimit)return [];
        string text;
        try{text=new UTF8Encoding(false,true).GetString(bytes);}catch(DecoderFallbackException){return [];}
        text=Regex.Replace(text,@"/\*[^*]*\*+(?:[^/*][^*]*\*+)*/|//[^\r\n]*","",RegexOptions.CultureInvariant|RegexOptions.NonBacktracking);
        var namespaces=EventsNamespace.Matches(text);
        if(namespaces.Count!=1){ambiguous=namespaces.Count>1;return [];}
        var candidates=new Dictionary<uint,string>();var names=new Dictionary<string,uint>(StringComparer.Ordinal);
        foreach(Match match in EventDeclaration.Matches(namespaces[0].Groups[1].Value))
        {
            var name=match.Groups[1].Value;
            if(!uint.TryParse(match.Groups[2].Value,NumberStyles.None,CultureInfo.InvariantCulture,out uint id)||id==0)continue;
            if(candidates.TryGetValue(id,out string? prior)&&prior!=name||names.TryGetValue(name,out uint old)&&old!=id)
            {ambiguous=true;return [];}
            candidates[id]=name;names[name]=id;
            if(candidates.Count>256){truncated=true;break;}
        }
        if(candidates.Count>32)truncated=true;
        return candidates.OrderBy(x=>x.Key).Take(32).Select(x=>new WwiseGeneratedEvent(x.Key,x.Value)).ToArray();
    }
    public static WwiseGeneratedInfo? Inspect(Game game)
    {
        if(game.Folder==null)return null;
        var versions=new HashSet<string>(StringComparer.Ordinal);
        var all=new Dictionary<uint,string>();var names=new Dictionary<string,uint>(StringComparer.Ordinal);
        bool found=false,truncated=false,ambiguous=false;
        foreach(var directory in Directories(game.Folder,game.ExecutablePath).Distinct(StringComparer.Ordinal))
        {
            foreach(var leaf in new[]{"ProjectInfo.json","Wwise_IDs.h"})
            {
                string path=Path.Combine(directory,leaf);
                if(!File.Exists(path))continue;
                try{
                    using var f=Files.OpenScopedRead(game.Folder,path,FileShare.ReadWrite|FileShare.Delete);
                    int limit=leaf=="ProjectInfo.json"?ProjectLimit:HeaderLimit;
                    if(f.Length<1||f.Length>limit)continue;
                    byte[] bytes=new byte[(int)f.Length];f.ReadExactly(bytes);
                    if(f.ReadByte()!=-1)continue;
                    if(leaf=="ProjectInfo.json")
                    {
                        if(ParseGenerator(bytes) is {} version){versions.Add(version);found=true;}
                    }
                    else
                    {
                        var events=ParseEvents(bytes,out bool suffix,out bool conflicting);
                        truncated|=suffix;ambiguous|=conflicting;
                        foreach(var e in events){
                            found=true;
                            if(all.TryGetValue(e.Id,out string? prior)&&prior!=e.Name||
                                names.TryGetValue(e.Name,out uint old)&&old!=e.Id){ambiguous=true;continue;}
                            all[e.Id]=e.Name;names[e.Name]=e.Id;
                        }
                    }
                }catch(Exception e)when(e is IOException or UnauthorizedAccessException or InvalidDataException or ArgumentException){}
            }
        }
        if(!found&&!ambiguous)return null;
        if(versions.Count>1)ambiguous=true;
        return new(versions.Count==1?versions.Single():null,ambiguous?[]:all.OrderBy(x=>x.Key).Take(32).Select(x=>new WwiseGeneratedEvent(x.Key,x.Value)).ToArray(),
            truncated||all.Count>32,ambiguous);
    }
}
