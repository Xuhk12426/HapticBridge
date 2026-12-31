using System.Reflection;
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;
using System.Text;
using System.Text.Json;

namespace HapticBridge.Core.Spatial;

// Read-only hints for ordinary .NET apphosts. No assembly load, resolving
// imports, executing code, scanning arbitrary siblings or qualification.
internal static class ManagedRuntimeDeclarations
{
    private const int ManifestLimit=1_048_576, AssemblyLimit=32_000_000;
    private const string EvidencePrefix="Managed P/Invoke declaration in apphost-declared assembly ";
    private static bool SafeLeaf(string name)=>name.Length is >0 and <=128 && name!="."&&name!=".."&&
        name.All(c=>char.IsAsciiLetterOrDigit(c)||c is '.' or '-' or '_' or ' ');
    private static JsonElement Object(JsonElement value,string name)=>value.ValueKind==JsonValueKind.Object&&value.TryGetProperty(name,out var child)&&child.ValueKind==JsonValueKind.Object
        ?child:throw new InvalidDataException("Invalid managed runtime object");
    private static string Text(JsonElement value,string name)=>value.ValueKind==JsonValueKind.Object&&value.TryGetProperty(name,out var child)&&child.ValueKind==JsonValueKind.String&&child.GetString() is {Length:>0 and <=512} s
        ?s:throw new InvalidDataException("Invalid managed runtime name");
    private static JsonDocument Parse(string root,string path,ref long manifestBytes)
    {
        using var stream=Files.OpenScopedRead(root,path);if(stream.Length is <2 or >ManifestLimit||(manifestBytes+=stream.Length)>8_388_608)throw new InvalidDataException("Managed manifest bound");
        byte[] bytes=new byte[(int)stream.Length];stream.ReadExactly(bytes);if(stream.ReadByte()!=-1)throw new IOException("Managed manifest changed");
        var parsed=JsonDocument.Parse(bytes,new JsonDocumentOptions{MaxDepth=12});
        try{int remaining=16384;Validate(parsed.RootElement,ref remaining);return parsed;}
        catch{parsed.Dispose();throw;}
    }
    private static void Validate(JsonElement e,ref int remaining)
    {
        if(--remaining<0)throw new InvalidDataException("Managed manifest node bound");
        if(e.ValueKind==JsonValueKind.Object)
        {
            var names=new HashSet<string>(StringComparer.Ordinal);
            foreach(var prop in e.EnumerateObject()){
                if(prop.Name.Length>512||!names.Add(prop.Name))throw new InvalidDataException("Ambiguous managed manifest property");
                Validate(prop.Value,ref remaining);
            }
        }
        else if(e.ValueKind==JsonValueKind.Array)foreach(var child in e.EnumerateArray())Validate(child,ref remaining);
        else if(e.ValueKind==JsonValueKind.String&&e.GetString()!.Length>4096)throw new InvalidDataException("Managed manifest value bound");
    }
    private static string? Family(string module,string architecture)
    {
        if(!SafeLeaf(module)||module.Contains(' '))return null;
        string lower=module.ToLowerInvariant();
        if(lower is "soft_oal" or "soft_oal.so" or "soft_oal.dll" or "openal32" or "openal" or "libopenal")
            return (!lower.EndsWith(".dll",StringComparison.Ordinal)||architecture.StartsWith("Windows",StringComparison.Ordinal))&&
                (!lower.EndsWith(".so",StringComparison.Ordinal)||architecture=="ELF x64")?"OpenAL":null;
        // A managed hint cannot satisfy native Unity package prerequisites.
        var family=RuntimeAdapterDiscovery.Family(module);return family=="Unity"?null:family;
    }
    private sealed record Manifest(string Target,Dictionary<string,string> Assemblies,Dictionary<string,string> Projects,
        Dictionary<string,string> EntryDependencies);
    private sealed record Facts(string Name,Version Version,(string Name,Version Version)[] References,(string Family,string Module)[] Imports);
    private static Manifest ReadManifest(string root,string path,string stem,StringComparer comparer,ref long manifestBytes)
    {
        using var deps=Parse(root,path,ref manifestBytes);
        var targetName=Text(Object(deps.RootElement,"runtimeTarget"),"name");
        var target=Object(Object(deps.RootElement,"targets"),targetName);var metadata=Object(deps.RootElement,"libraries");
        var assemblies=new Dictionary<string,string>(comparer);var projects=new Dictionary<string,string>(StringComparer.Ordinal);
        Dictionary<string,string>? entryDependencies=null;int libraries=0,assets=0;
        foreach(var library in target.EnumerateObject()){
            if(++libraries>256||library.Value.ValueKind!=JsonValueKind.Object)throw new InvalidDataException("Managed library bound");
            string type=Text(Object(metadata,library.Name),"type");
            // Explicitly exclude the self-contained framework runtime pack;
            // OpenRA declares 165 such files. They are not game/plugin assets.
            if(type=="runtimepack"&&targetName.Contains('/')&&library.Name.StartsWith("runtimepack.Microsoft.NETCore.App.Runtime."+targetName.Split('/').Last()+"/",StringComparison.Ordinal))continue;
            if(!library.Value.TryGetProperty("runtime",out var runtime))continue;
            if(runtime.ValueKind!=JsonValueKind.Object)throw new InvalidDataException("Invalid managed runtime assets");
            var projectAssets=new List<string>();
            foreach(var asset in runtime.EnumerateObject()){
                if(++assets>256)throw new InvalidDataException("Managed asset bound");
                var parts=asset.Name.Split('/');if(parts.Length>8||parts.Any(x=>!SafeLeaf(x)))throw new InvalidDataException("Invalid managed runtime asset path");
                string leaf=parts[^1];if(!leaf.EndsWith(".dll",StringComparison.OrdinalIgnoreCase))continue;
                if(assemblies.Count>=64||!assemblies.TryAdd(leaf,library.Name))throw new InvalidDataException("Ambiguous managed runtime asset");
                projectAssets.Add(leaf);
                if(comparer.Equals(leaf,stem+".dll")&&library.Name.StartsWith(stem+"/",StringComparison.Ordinal)&&type=="project"){
                    if(entryDependencies!=null)throw new InvalidDataException("Ambiguous managed entry");
                    entryDependencies=new(StringComparer.Ordinal);
                    if(library.Value.TryGetProperty("dependencies",out var depsObject)){
                        if(depsObject.ValueKind!=JsonValueKind.Object)throw new InvalidDataException("Invalid entry dependencies");
                        foreach(var dependency in depsObject.EnumerateObject())if(dependency.Value.ValueKind!=JsonValueKind.String||
                            dependency.Value.GetString() is not {Length:>0 and <=512} vers||!entryDependencies.TryAdd(dependency.Name,vers))throw new InvalidDataException("Invalid entry dependency");
                    }
                }
            }
            if(type=="project"&&projectAssets.Count==1)projects.Add(library.Name,projectAssets[0]);
        }
        if(entryDependencies==null)throw new InvalidDataException("Managed entry assembly not declared");
        return new(targetName,assemblies,projects,entryDependencies);
    }
    private static bool RecognizedTarget(string target,string architecture)
    {
        if(!target.Contains('/'))return true; // portable target, still static declaration only
        return target.Split('/').Last()==(architecture switch{"ELF x64"=>"linux-x64","Windows x64"=>"win-x64","Windows x86"=>"win-x86",_=>""});
    }
    internal static RuntimeImport[] Inspect(Game game,Stream executable,string architecture)
    {
        if(game.Folder==null||game.ExecutablePath==null||architecture is not("ELF x64" or "Windows x64" or "Windows x86"))return [];
        string root=game.Folder,exe=game.ExecutablePath,folder=Path.GetDirectoryName(exe)!;
        string stem=architecture.StartsWith("Windows",StringComparison.Ordinal)?Path.GetFileNameWithoutExtension(exe):Path.GetFileName(exe);
        var comparer=architecture.StartsWith("Windows",StringComparison.Ordinal)?StringComparer.OrdinalIgnoreCase:StringComparer.Ordinal;
        if(!SafeLeaf(stem)||!SafeLeaf(stem+".dll")||executable.Length is <128 or >4_194_304)return [];
        long manifestBytes=0,totalBytes=0;int totalMethods=0;
        var facts=new Dictionary<string,Facts?>(comparer);
        Facts? ReadAssembly(string leaf)
        {
            if(facts.TryGetValue(leaf,out var old))return old;
            if(facts.Count>=64)throw new InvalidDataException("Managed assembly count bound");
            string path=Path.Combine(folder,leaf);var file=new FileInfo(path);
            // Do not search a different directory for framework/package assets.
            if(!file.Exists&&file.LinkTarget==null){facts.Add(leaf,null);return null;}
            using var assembly=Files.OpenScopedRead(root,path);
            if(assembly.Length is <128 or >AssemblyLimit||(totalBytes+=assembly.Length)>128_000_000)throw new InvalidDataException("Managed assembly read bound");
            using var pe=new PEReader(assembly,PEStreamOptions.LeaveOpen);
            if(!pe.HasMetadata||pe.PEHeaders.CorHeader is not {} cor||cor.MetadataDirectory.Size is <1 or >4_194_304)throw new InvalidDataException("Managed assembly metadata bound");
            var metadata=pe.GetMetadataReader();if(!metadata.IsAssembly)throw new InvalidDataException("Managed asset is not an assembly");
            var definition=metadata.GetAssemblyDefinition();string name=metadata.GetString(definition.Name);
            if(!comparer.Equals(name+".dll",leaf))throw new InvalidDataException("Managed assembly identity mismatch");
            if(metadata.MethodDefinitions.Count>65536||(totalMethods+=metadata.MethodDefinitions.Count)>131072||metadata.AssemblyReferences.Count>256)
                throw new InvalidDataException("Managed method/reference bound");
            var references=metadata.AssemblyReferences.Select(h=>metadata.GetAssemblyReference(h)).Select(r=>(metadata.GetString(r.Name),r.Version)).ToArray();
            var imports=new HashSet<(string Family,string Module)>();
            foreach(var handle in metadata.MethodDefinitions){
                var method=metadata.GetMethodDefinition(handle);if((method.Attributes&MethodAttributes.PinvokeImpl)==0)continue;
                var import=method.GetImport();if(import.Module.IsNil)throw new InvalidDataException("Invalid managed import");
                var module=metadata.GetString(metadata.GetModuleReference(import.Module).Name);
                if(Family(module,architecture) is {} family&&imports.Add((family,module))&&imports.Count>32)throw new InvalidDataException("Managed import bound");
            }
            var result=new Facts(name,definition.Version,references,imports.OrderBy(x=>x.Module,StringComparer.Ordinal).ToArray());facts.Add(leaf,result);return result;
        }
        RuntimeImport[] Hints(Manifest manifest,string? extension)
        {
            var hints=new List<RuntimeImport>();
            IEnumerable<string> leaves=manifest.Assemblies.Keys.Order(StringComparer.Ordinal);
            if(extension!=null){
                // A co-located manifest may contain unused dependencies. A
                // plugin import is evidence only from its own assembly or a
                // declared, actual PE reference reachable from that assembly.
                var reachable=new HashSet<string>(comparer);var pending=new Queue<string>();pending.Enqueue(extension+".dll");
                while(pending.TryDequeue(out var leaf)){
                    if(!reachable.Add(leaf))continue;
                    if(ReadAssembly(leaf) is {} current)foreach(var reference in current.References){
                        string child=reference.Name+".dll";
                        if(SafeLeaf(child)&&manifest.Assemblies.ContainsKey(child)&&ReadAssembly(child) is {} linked&&linked.Version==reference.Version&&!reachable.Contains(child))pending.Enqueue(child);
                    }
                }
                leaves=reachable.Order(StringComparer.Ordinal);
            }
            foreach(string leaf in leaves)if(ReadAssembly(leaf) is {} assembly)
                foreach(var i in assembly.Imports){
                    string evidence=extension==null?EvidencePrefix+leaf+" (not loaded or ABI proof)":
                        "Managed P/Invoke declaration in co-located declared extension candidate "+extension+" / "+leaf+" (not active, loaded or ABI proof)";
                    hints.Add(new(i.Family,i.Module,evidence));if(hints.Count>32)throw new InvalidDataException("Managed import bound");
                }
            return hints.ToArray();
        }
        static bool IsExpected(Exception e)=>e is IOException or InvalidDataException or UnauthorizedAccessException or BadImageFormatException or JsonException or ArgumentException or InvalidOperationException or OverflowException;
        try{
            // A plausible published native apphost embeds its entry assembly;
            // sidecar names alone beside an arbitrary native binary are not evidence.
            executable.Position=0;byte[] apphost=new byte[(int)executable.Length];executable.ReadExactly(apphost);
            if(apphost.AsSpan().IndexOf(Encoding.UTF8.GetBytes(stem+".dll\0"))<0)return [];
            using var config=Parse(root,Path.Combine(folder,stem+".runtimeconfig.json"),ref manifestBytes);
            if(!Text(Object(config.RootElement,"runtimeOptions"),"tfm").StartsWith("net",StringComparison.Ordinal))return [];
            var manifest=ReadManifest(root,Path.Combine(folder,stem+".deps.json"),stem,comparer,ref manifestBytes);
            if(!RecognizedTarget(manifest.Target,architecture)||ReadAssembly(stem+".dll")==null)return [];
            var hints=new List<RuntimeImport>(Hints(manifest,null));
            // A legitimate separately-loaded plugin may not appear in apphost
            // deps (actual OpenRA). Inspect only bounded same-directory own
            // manifests with an exact shared authored project relationship
            // corroborated by PE AssemblyReference to that actual assembly.
            var candidates=Directory.EnumerateFiles(folder,"*.deps.json",SearchOption.TopDirectoryOnly).Take(17).ToArray();
            if(candidates.Length>16)return hints.ToArray();
            bool Present(string file){var f=new FileInfo(file);return f.Exists||f.LinkTarget!=null;}
            foreach(var candidate in candidates.Order(StringComparer.Ordinal)){
                string file=Path.GetFileName(candidate);if(!file.EndsWith(".deps.json",StringComparison.Ordinal))continue;
                string extension=file[..^10];if(!SafeLeaf(extension)||comparer.Equals(extension,stem)||manifest.Assemblies.ContainsKey(extension+".dll")||
                    Present(Path.Combine(folder,extension+".runtimeconfig.json"))||Present(Path.Combine(folder,extension))||Present(Path.Combine(folder,extension+".exe")))continue;
                try{
                    var plugin=ReadManifest(root,candidate,extension,comparer,ref manifestBytes);
                    if(plugin.Target!=manifest.Target||ReadAssembly(extension+".dll") is not {} own)continue;
                    bool related=plugin.EntryDependencies.Any(dependency=>manifest.Projects.TryGetValue(dependency.Key+"/"+dependency.Value,out var shared)&&
                        plugin.Projects.TryGetValue(dependency.Key+"/"+dependency.Value,out var declared)&&comparer.Equals(shared,declared)&&
                        ReadAssembly(shared) is {} observed&&own.References.Any(reference=>reference.Name==observed.Name&&reference.Version==observed.Version));
                    if(!related)continue;
                    var extensionHints=Hints(plugin,extension);if(hints.Count+extensionHints.Length>32)break;hints.AddRange(extensionHints);
                }catch(Exception e)when(IsExpected(e)){/* malformed/unrelated extension is not evidence */}
            }
            return hints.Distinct().ToArray();
        }catch(Exception e)when(IsExpected(e)){return [];}
    }
}
