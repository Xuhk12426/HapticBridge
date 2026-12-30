// Isolated install/corruption fixtures, not a live game or Windows runtime qualification.
// Provide an authorized local player layout and a locally compiled package.
using System.IO.Compression;
using System.Security.Cryptography;
using System.Text.Json;
using HapticBridge.Core.Spatial;

static class Program
{
    static string Hash(byte[] bytes)=>Convert.ToHexString(SHA256.HashData(bytes));
    static void Check(bool ok,string what){if(!ok)throw new Exception(what);}
    static void Reject(Action action,string what)
    {
        try{action();}
        catch(Exception e)when(e is IOException or InvalidDataException or UnauthorizedAccessException or JsonException or BadImageFormatException or ArgumentException){return;}
        throw new Exception("Accepted invalid "+what);
    }
    static string Plugin(string root)=>Path.Combine(root,UnityObserverPackage.PluginRelative);
    static string Descriptor(string root)=>Path.Combine(root,AuthorizedGameDescriptor.FileName);
    static string Receipt(string root)=>Path.Combine(root,UnityObserverPackage.ReceiptName);
    static void Clean(string root)=>Check(!File.Exists(Plugin(root))&&!File.Exists(Descriptor(root))&&!File.Exists(Receipt(root)),"Left public partial files");
    static void Copy(string source,string root,string relative)
    {
        string dst=Path.Combine(root,relative);Directory.CreateDirectory(Path.GetDirectoryName(dst)!);
        File.Copy(Path.Combine(source,relative),dst);
    }
    static string CreateZip(string where,byte[] plugin,string engine,string arch,string? extra=null,bool symlink=false)
    {
        string path=Path.Combine(where,Guid.NewGuid().ToString("N")+".zip");
        using var zip=new ZipArchive(File.Create(path),ZipArchiveMode.Create);
        var manifest=new{Version=1,Adapter="Generic",EngineVersion=engine,Architecture=arch,PluginSha256=Hash(plugin)};
        using(var m=zip.CreateEntry("manifest.json").Open())JsonSerializer.Serialize(m,manifest);
        var entry=zip.CreateEntry("HapticBridge.Mono.dll");
        if(symlink)entry.ExternalAttributes=unchecked((int)(0xA1FFu<<16));
        using(var p=entry.Open())p.Write(plugin);
        if(extra!=null)using(var e=zip.CreateEntry(extra).Open())e.WriteByte(1);
        return path;
    }
    static int Main(string[] args)
    {
        if(args.Length is not (2 or 3)){Console.Error.WriteLine("Usage: <authorized existing Unity Mono player executable> <prebuilt zip> [wrong-platform zip]");return 2;}
        string source=Path.GetDirectoryName(Path.GetFullPath(args[0]))!,exe=Path.GetFileName(args[0]);
        string data=Path.GetFileNameWithoutExtension(exe)+"_Data";
        string package=Path.GetFullPath(args[1]),digest=Hash(File.ReadAllBytes(package));
        string root=Path.Combine(Path.GetTempPath(),"hb-unity-package-tests-"+Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(root);
        try{
            foreach(string relative in new[]{exe,data+"/globalgamemanagers",data+"/MonoBleedingEdge/x86_64/libmonobdwgc-2.0.so",
                data+"/Managed/UnityEngine.AudioModule.dll","BepInEx/core/BepInEx.dll","BepInEx/core/0Harmony.dll",
                "BepInEx/core/BepInEx.Preloader.dll","libdoorstop.so","run_bepinex.sh"})Copy(source,root,relative);
            Directory.CreateDirectory(Path.Combine(root,"BepInEx/plugins"));
            if(OperatingSystem.IsLinux())File.SetUnixFileMode(Path.Combine(root,exe),UnixFileMode.UserRead|UnixFileMode.UserWrite|UnixFileMode.UserExecute);
            Game Scan()=>Game.Manual(Path.Combine(root,exe));
            Game game=Scan();
            var probe=RuntimeAdapterDiscovery.Inspect(game);
            string engine="Unity Mono "+probe.UnityLayout!.Version;
            Check(probe.Architecture=="ELF x64"&&probe.UnityLayout.CandidateVersion,"Actual stock layout not recognized");
            byte[] plugin;using(var zip=ZipFile.OpenRead(package))using(var stream=zip.GetEntry("HapticBridge.Mono.dll")!.Open())using(var memory=new MemoryStream()){stream.CopyTo(memory);plugin=memory.ToArray();}
            void InstallZip(string zip)=>UnityObserverPackage.Install(Scan(),zip,Hash(File.ReadAllBytes(zip)));
            Reject(()=>UnityObserverPackage.Install(game,package,new string('0',64)),"archive digest");Clean(root);
            if(args.Length==3)
            {
                string wrong=Path.GetFullPath(args[2]);
                Reject(()=>InstallZip(wrong),"actual platform mismatch");Clean(root);
            }
            Reject(()=>InstallZip(CreateZip(root,plugin,engine,"ELF x64","../escape.dll")),"traversal");Clean(root);
            Reject(()=>InstallZip(CreateZip(root,plugin,engine,"ELF x64","Manifest.json")),"duplicate case");Clean(root);
            Reject(()=>InstallZip(CreateZip(root,plugin,engine,"ELF x64","manifest.json")),"duplicate exact");Clean(root);
            Reject(()=>InstallZip(CreateZip(root,plugin,engine,"ELF x64",symlink:true)),"archive symlink");Clean(root);
            Reject(()=>InstallZip(CreateZip(root,plugin,engine,"Windows x64")),"wrong architecture");Clean(root);
            string other=engine.EndsWith("2019.4.40f1")?"Unity Mono 2022.3.5f1":"Unity Mono 2019.4.40f1";
            Reject(()=>InstallZip(CreateZip(root,plugin,other,"ELF x64")),"wrong engine");Clean(root);
            Reject(()=>InstallZip(CreateZip(root,File.ReadAllBytes(Path.Combine(root,"BepInEx/core/BepInEx.dll")),engine,"ELF x64")),"wrong managed metadata");Clean(root);
            File.WriteAllText(Descriptor(root),"foreign");Reject(()=>InstallZip(package),"descriptor conflict");
            Check(File.ReadAllText(Descriptor(root))=="foreign","Overwrote foreign descriptor");File.Delete(Descriptor(root));
            string otherPlugin=Path.Combine(root,"BepInEx/plugins/Other.dll");File.WriteAllText(otherPlugin,"foreign");
            File.CreateSymbolicLink(Plugin(root),otherPlugin);
            Reject(()=>InstallZip(package),"symlink conflict");Check(File.ReadAllText(otherPlugin)=="foreign","Changed link target");File.Delete(Plugin(root));
            byte[] loader=File.ReadAllBytes(Path.Combine(root,"run_bepinex.sh"));
            File.AppendAllText(Path.Combine(root,"run_bepinex.sh"),"\n# changed\n");
            Reject(()=>InstallZip(package),"wrong loader");Clean(root);File.WriteAllBytes(Path.Combine(root,"run_bepinex.sh"),loader);
            Check(UnityObserverPackage.InspectState(Scan())==UnityObserverInstallState.Absent,"Absent state");
            var installed=UnityObserverPackage.Install(Scan(),package,digest);
            Check(installed.State==UnityObserverInstallState.InstalledCandidate,"Installed result");
            Check(UnityObserverPackage.InspectState(Scan())==UnityObserverInstallState.InstalledCandidate,"Installed state");
            Check(UnityObserverPackage.VerifyInstalledCandidate(Scan()),"Installed verification");
            Check(UnityObserverPackage.VerifyInstalledCandidate(Scan(),digest,Hash(plugin)),"Approved digest verification");
            Check(!UnityObserverPackage.VerifyInstalledCandidate(Scan(),digest,new string('0',64)),"Forged plugin digest accepted");
            Check(!UnityObserverPackage.VerifyInstalledCandidate(Scan(),new string('0',64),Hash(plugin)),"Forged package digest accepted");
            var desc=AuthorizedGameDescriptor.Read(Scan());
            Check(desc is {CompleteEffects:false,Adapter:EventAdapter.Generic,IntegrationKind:"ReusableRuntime",Effects.Length:0},"Descriptor scope");
            File.AppendAllText(Path.Combine(root,"run_bepinex.sh"),"\n# changed\n");
            Check(!UnityObserverPackage.VerifyInstalledCandidate(Scan()),"Modified loader trusted");
            File.WriteAllBytes(Path.Combine(root,"run_bepinex.sh"),loader);
            Check(UnityObserverPackage.VerifyInstalledCandidate(Scan()),"Restored loader not verified");
            Reject(()=>InstallZip(package),"existing installation conflict");
            File.AppendAllText(Plugin(root),"changed");
            Check(UnityObserverPackage.InspectState(Scan())==UnityObserverInstallState.ConflictOrModified,"Modified plugin state");
            Reject(()=>UnityObserverPackage.Remove(Scan()),"modified plugin removal");
            Check(File.Exists(Plugin(root))&&File.Exists(Descriptor(root))&&File.Exists(Receipt(root)),"Removed modified plugin or related receipt");
            File.WriteAllBytes(Plugin(root),plugin);
            UnityObserverPackage.Remove(Scan());Clean(root);
            Check(File.ReadAllText(otherPlugin)=="foreign","Removed unrelated plugin");
            InstallZip(package);
            File.Delete(Descriptor(root)); // Simulates publication interrupted after plugin rename.
            Check(UnityObserverPackage.InspectState(Scan())==UnityObserverInstallState.Interrupted,"Interrupted publication state");
            UnityObserverPackage.Remove(Scan());Clean(root);
            InstallZip(package);
            using(var journal=JsonDocument.Parse(File.ReadAllBytes(Receipt(root))))
            {
                string nonce=journal.RootElement.GetProperty("Nonce").GetString()!;
                File.Delete(Plugin(root));File.Delete(Descriptor(root));
                string partial=Path.Combine(root,"BepInEx/plugins/.hapticbridge-mono."+nonce+".pending");
                File.WriteAllText(partial,"partial");
                UnityObserverPackage.Remove(Scan());Clean(root);Check(!File.Exists(partial),"Partial stage not recovered");
            }
            InstallZip(package);
            File.Delete(Plugin(root));File.Delete(Descriptor(root));
            string stagedReceipt=Path.Combine(root,".hapticbridge.runtime-mono.package.pending");
            File.Move(Receipt(root),stagedReceipt);
            Check(UnityObserverPackage.InspectState(Scan())==UnityObserverInstallState.Interrupted,"Prepublication journal state");
            UnityObserverPackage.Remove(Scan());Clean(root);Check(!File.Exists(stagedReceipt),"Staged journal not recovered");
            Console.WriteLine("PASS: actual stock Mono layout and plugin candidate; hash, archive names, linked entries, unsupported ABI, wrong PE identity, conflicts, loader changes, modified removal, interrupted stage/publication recovery");
            return 0;
        }finally{Directory.Delete(root,true);}
    }
}
