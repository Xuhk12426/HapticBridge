using System.Runtime.InteropServices;
using System.Text.Json.Nodes;
using HapticBridge.Core.Spatial;

internal static class ManagedRuntimeDeclarationTests
{
    // Compiled actual declaration, NEVER executed. No library to invoke.
    [DllImport("soft_oal",EntryPoint="alGetError")]
    private static extern int DeclarationOnly();
    [DllImport("../wwise.dll",EntryPoint="RejectedPath")]
    private static extern int InvalidPathDeclaration();
    internal static void Run(string? pluginDirectory=null)
    {
        if(!OperatingSystem.IsLinux()&&!OperatingSystem.IsWindows())return;
        var temp=Directory.CreateTempSubdirectory("hb-managed-declarations-");
        try{
        string root=temp.FullName,baseDir=AppContext.BaseDirectory;
        const string stem="SpatialLab";string exe=Path.Combine(root,OperatingSystem.IsWindows()?stem+".exe":stem);
        void Copy(string name)=>File.Copy(Path.Combine(baseDir,name),Path.Combine(root,name));
        Copy(Path.GetFileName(exe));if(OperatingSystem.IsLinux())File.SetUnixFileMode(exe,UnixFileMode.UserRead|UnixFileMode.UserWrite|UnixFileMode.UserExecute);
        foreach(string name in new[]{stem+".dll",stem+".deps.json",stem+".runtimeconfig.json","HapticBridge.Core.dll"})Copy(name);
        string depsPath=Path.Combine(root,stem+".deps.json"),configPath=Path.Combine(root,stem+".runtimeconfig.json");
        string deps=File.ReadAllText(depsPath),config=File.ReadAllText(configPath);
        RuntimeDiscovery Inspect()=>RuntimeAdapterDiscovery.Inspect(Game.Manual(exe));
        RuntimeImport[] Managed(RuntimeDiscovery d)=>d.Dependencies.Where(x=>x.Evidence.StartsWith("Managed P/Invoke declaration",StringComparison.Ordinal)).ToArray();
        void Check(bool ok,string reason){if(!ok)throw new InvalidDataException(reason);}
        var actual=Inspect();var managed=Managed(actual);
        Check(managed.Any(x=>x.Middleware=="OpenAL"&&x.Library=="soft_oal"&&x.Evidence.Contains("SpatialLab.dll",StringComparison.Ordinal)),"Actual managed P/Invoke declaration not found");
        Check(!managed.Any(x=>x.Library.Contains("../",StringComparison.Ordinal)),"A P/Invoke path is not a bare declared library");
        Check(!actual.RuntimeDetected&&!actual.ApiAbiVerified&&!actual.SourceMetadataAccessible&&!actual.IndividualLiveSourcesAccessible&&!actual.GameplayVerified&&!actual.AutomaticExistingGameVerified&&!actual.PhysicalHardwareVerified,"Managed declaration falsely qualified runtime");
        using(var binary=File.OpenRead(exe))Check(RuntimeAdapterDiscovery.InspectBinary(binary).Dependencies.SequenceEqual(actual.Dependencies.Except(managed)),"Native declaration behavior changed");
        var nativeOnly=RuntimeAdapterDiscovery.InspectNative(Game.Manual(exe));
        Check(nativeOnly.Dependencies.SequenceEqual(actual.Dependencies.Except(managed))&&nativeOnly.UnityLayout==actual.UnityLayout,"Native-only qualification/version inspection widened or changed");
        // Unrelated local file is not scanned and cannot become an evidence source.
        File.Copy(Path.Combine(root,stem+".dll"),Path.Combine(root,"Decoy.dll"));
        Check(Managed(Inspect()).SequenceEqual(managed),"Unrelated sibling assembly changed hints");
        if(OperatingSystem.IsLinux()){
            string lib=Path.Combine(root,"libopenal.so.1.25.2");File.WriteAllBytes(lib,new byte[2048]);
            bool rejected=false;try{RuntimeSourceIdentity.OpenALQualification(Game.Manual(exe),lib);}catch(InvalidDataException){rejected=true;}
            Check(rejected,"Managed-only dependency with exact-name decoy acquired legacy native qualification");
        }
        void RejectManifest(string data,string label){File.WriteAllText(depsPath,data);Check(Managed(Inspect()).Length==0,label);File.WriteAllText(depsPath,deps);}
        RejectManifest("{\"runtimeTarget\":{},\"runtimeTarget\":{}}","Duplicate managed manifest accepted");
        Check(deps.Contains("\"SpatialLab.dll\""),"Actual manifest entry missing");
        RejectManifest(deps.Replace("\"SpatialLab.dll\"","\"../SpatialLab.dll\""),"Traversal asset accepted");
        RejectManifest(new string(' ',1_048_577),"Oversized manifest accepted");
        var wrongRid=JsonNode.Parse(deps)!.AsObject();var targetName=wrongRid["runtimeTarget"]!["name"]!.GetValue<string>();
        string otherRid=targetName.Split('/')[0]+"/linux-arm64";var targets=wrongRid["targets"]!.AsObject();var selected=targets[targetName]!.DeepClone();targets.Remove(targetName);targets[otherRid]=selected;wrongRid["runtimeTarget"]!["name"]=otherRid;
        RejectManifest(wrongRid.ToJsonString(),"Wrong architecture RID accepted");
        File.Delete(configPath);Check(Managed(Inspect()).Length==0,"Missing plausible apphost sidecar accepted");File.WriteAllText(configPath,config);
        if(OperatingSystem.IsLinux()){
            File.Delete(depsPath);File.CreateSymbolicLink(depsPath,Path.Combine(baseDir,stem+".deps.json"));Check(Managed(Inspect()).Length==0,"Linked manifest accepted");File.Delete(depsPath);File.WriteAllText(depsPath,deps);
        }
        if(pluginDirectory!=null){
            const string plugin="ManagedRuntimeDeclarationPluginFixture";
            string pluginDeps=Path.Combine(root,plugin+".deps.json"),pluginDll=Path.Combine(root,plugin+".dll");
            File.Copy(Path.Combine(pluginDirectory,plugin+".dll"),pluginDll);File.Copy(Path.Combine(pluginDirectory,plugin+".deps.json"),pluginDeps);
            // The two separately built portable targets and actual PE reference
            // both bind the same HapticBridge.Core authored project assembly.
            var extension=Managed(Inspect());
            Check(extension.Any(x=>x.Library=="fmodstudio"&&x.Evidence.Contains("co-located declared extension candidate "+plugin,StringComparison.Ordinal)),"Actual related managed extension declaration lost");
            string pluginOriginal=File.ReadAllText(pluginDeps);
            File.WriteAllText(Path.Combine(root,plugin+".runtimeconfig.json"),config);
            Check(!Managed(Inspect()).Any(x=>x.Library=="fmodstudio"),"An unrelated apphost sibling was treated as plugin");File.Delete(Path.Combine(root,plugin+".runtimeconfig.json"));
            var plug=JsonNode.Parse(pluginOriginal)!.AsObject();string target=plug["runtimeTarget"]!["name"]!.GetValue<string>();var plugTarget=plug["targets"]![target]!.AsObject();
            var own=plugTarget.First(x=>x.Key.StartsWith(plugin+"/",StringComparison.Ordinal)).Value!.AsObject();
            own["dependencies"]=new JsonObject();File.WriteAllText(pluginDeps,plug.ToJsonString());
            Check(!Managed(Inspect()).Any(x=>x.Library=="fmodstudio"),"Unrelated manifest without shared project declaration accepted");File.WriteAllText(pluginDeps,pluginOriginal);
            // The plugin manifest may contain an unrelated asset not referenced
            // by its actual PE. Its import evidence must not be attributed.
            var decoy=JsonNode.Parse(pluginOriginal)!.AsObject();var ownTarget=decoy["targets"]![target]!.AsObject();
            ownTarget["Unused/1.0.0"]=new JsonObject{["runtime"]=new JsonObject{["SpatialLab.dll"]=new JsonObject()}};
            decoy["libraries"]!["Unused/1.0.0"]=new JsonObject{["type"]="package"};File.WriteAllText(pluginDeps,decoy.ToJsonString());
            var decoyHints=Managed(Inspect());Check(decoyHints.Any(x=>x.Library=="fmodstudio")&&!decoyHints.Any(x=>x.Evidence.Contains("co-located declared extension candidate "+plugin+" / SpatialLab.dll",StringComparison.Ordinal)),"Unreferenced manifest assembly attributed to plugin");
            File.WriteAllText(pluginDeps,pluginOriginal);
            // Valid manifest cannot claim the relation if actual DLL is a
            // different PE identity with no matching project reference.
            File.Copy(Path.Combine(root,stem+".dll"),pluginDll,true);Check(!Managed(Inspect()).Any(x=>x.Library=="fmodstudio"),"Mismatched plugin PE accepted");
        }
        Console.WriteLine("PASS managed apphost declaration, native qualification isolation, bounded hostile metadata and actual related plugin evidence");
        }finally{temp.Delete(true);}
    }
}
