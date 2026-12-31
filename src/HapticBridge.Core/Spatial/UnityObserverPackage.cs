using System.IO.Compression;
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace HapticBridge.Core.Spatial;

public enum UnityObserverInstallState { Absent, InstalledCandidate, Interrupted, ConflictOrModified }
public sealed record UnityObserverPackageResult(string EngineVersion,string Architecture,string ArchiveSha256,string PluginSha256,
    UnityObserverInstallState State);

// Local, explicitly authorized, prebuilt Generic Mono package installation.
// Integrity and metadata checks are NOT a publisher signature, runtime trust,
// gameplay qualification, installation permission, or permission to execute a
// loader. The caller must separately establish authorization and provenance.
public static class UnityObserverPackage
{
    public const string PluginRelative="BepInEx/plugins/HapticBridge.Mono.dll";
    public const string ReceiptName="hapticbridge.runtime-mono.package.json";
    const string LegacyReceipt="hapticbridge.runtime-mono.install.json";
    const string ReceiptStage=".hapticbridge.runtime-mono.package.pending";
    const string PluginEntry="HapticBridge.Mono.dll",ManifestEntry="manifest.json";
    const int MaxArchive=4*1024*1024,MaxPlugin=2*1024*1024,MaxManifest=4096;
    static readonly object Gate=new();
    sealed record Package(int Version,string Adapter,string EngineVersion,string Architecture,string PluginSha256);
    sealed record Receipt(int Version,string GameId,string Nonce,string EngineVersion,string Architecture,
        string ArchiveSha256,string PluginSha256,string DescriptorSha256,string LoaderFingerprint);
    sealed record Parsed(Package Manifest,byte[] Plugin,string ArchiveHash);
    static readonly JsonSerializerOptions StrictJson=new(){PropertyNameCaseInsensitive=false,UnmappedMemberHandling=System.Text.Json.Serialization.JsonUnmappedMemberHandling.Disallow};

    public static UnityObserverPackageResult Install(Game game,string archive,string expectedArchiveSha256)
    {
        lock(Gate)
        {
            game.RequireCurrentBuild();
            string root=Root(game);
            var package=ReadPackage(archive,expectedArchiveSha256);
            var probe=RuntimeAdapterDiscovery.InspectNative(game);
            if(!probe.Dependencies.Any(d=>d.Middleware=="Unity")||
                probe.UnityLayout is not {Backend:"Mono",CandidateVersion:true,LoaderFilesPresent:true} layout ||
                package.Manifest.EngineVersion!="Unity Mono "+layout.Version ||
                package.Manifest.Architecture!=probe.Architecture)
                throw new InvalidDataException("The prebuilt adapter does not match this registered Unity Mono executable.");
            string[] loader=CheckLoader(root,probe.Architecture);
            string plugin=PathAt(root,PluginRelative),descriptor=PathAt(root,AuthorizedGameDescriptor.FileName);
            string receiptPath=PathAt(root,ReceiptName),receiptStage=PathAt(root,ReceiptStage);
            foreach(var path in new[]{plugin,descriptor,receiptPath,receiptStage,PathAt(root,LegacyReceipt)})EnsureAbsent(path);
            // Do not create a new loader or loader directory. The already
            // authorized installation must provide a plain plugin directory.
            Files.PlainDirectory(Path.GetDirectoryName(plugin)!);
            var manifest=new AuthorizedGameDescriptor(1,EventAdapter.Generic,false,[],package.Manifest.EngineVersion,
                "Unity AudioSource",AdapterAssets:[PluginRelative,"BepInEx/core/BepInEx.dll","BepInEx/core/0Harmony.dll",..loader],
                IntegrationKind:"ReusableRuntime");
            byte[] descriptorBytes=JsonSerializer.SerializeToUtf8Bytes(manifest,SpatialProfile.Options);
            var receipt=new Receipt(1,game.Id,Guid.NewGuid().ToString("N"),package.Manifest.EngineVersion,package.Manifest.Architecture,
                package.ArchiveHash,Hash(package.Plugin),Hash(descriptorBytes),LoaderFingerprint(root,loader));
            byte[] journal=JsonSerializer.SerializeToUtf8Bytes(receipt,StrictJson);
            if(journal.Length>MaxManifest)throw new InvalidDataException("Game identity too large.");
            string stagedPlugin=Stage(root,receipt,true),stagedDescriptor=Stage(root,receipt,false);
            foreach(var path in new[]{stagedPlugin,stagedDescriptor})EnsureAbsent(path);
            // No runtime-owned file is published until a durable complete
            // removal/recovery record exists. A partial receipt staging file
            // is inert and blocked until explicit recovery.
            WriteNew(root,receiptStage,journal);
            Publish(root,receiptStage,receiptPath,Hash(journal));
            using var lease=OpenReceipt(root,receiptPath,exclusive:true);
            if(!ReadReceipt(lease,game).Equals(receipt))throw new IOException("Installation receipt changed.");
            try{
                WriteNew(root,stagedPlugin,package.Plugin);
                WriteNew(root,stagedDescriptor,descriptorBytes);
                // Plugin first, descriptor last: an incomplete installation
                // is never declared usable by the application.
                Publish(root,stagedPlugin,plugin,receipt.PluginSha256);
                Publish(root,stagedDescriptor,descriptor,receipt.DescriptorSha256);
            }
            catch
            {
                try{Rollback(root,receipt,lease);}catch{ /* preserve receipt and evidence; explicit recovery required */ }
                throw;
            }
            return new(receipt.EngineVersion,receipt.Architecture,receipt.ArchiveSha256,receipt.PluginSha256,UnityObserverInstallState.InstalledCandidate);
        }
    }

    public static UnityObserverInstallState InspectState(Game game)
    {
        lock(Gate)
        {
            try{
                string root=Root(game),path=PathAt(root,ReceiptName);
                if(!Present(path)){
                    if(Present(PathAt(root,ReceiptStage)))return UnityObserverInstallState.Interrupted;
                    return new[]{PluginRelative,AuthorizedGameDescriptor.FileName,LegacyReceipt}.Any(x=>Present(PathAt(root,x)))
                        ?UnityObserverInstallState.ConflictOrModified:UnityObserverInstallState.Absent;
                }
                using var file=OpenReceipt(root,path,exclusive:false);
                var r=ReadReceipt(file,game);
                bool p=MatchesOrAbsent(root,PathAt(root,PluginRelative),r.PluginSha256,MaxPlugin);
                bool d=MatchesOrAbsent(root,PathAt(root,AuthorizedGameDescriptor.FileName),r.DescriptorSha256,MaxManifest);
                return p&&d?UnityObserverInstallState.InstalledCandidate:UnityObserverInstallState.Interrupted;
            }catch(Exception e)when(e is IOException or InvalidDataException or UnauthorizedAccessException or JsonException or BadImageFormatException or ArgumentException)
            {return UnityObserverInstallState.ConflictOrModified;}
        }
    }

    // Revalidate the installed candidate and actual loader identity without
    // launching code. A locally generated receipt is integrity evidence,
    // not proof of publisher authenticity or an activated game runtime.
    // The caller may bind verification to an independently approved package
    // and plugin digest stored outside the untrusted game directory. Both
    // are needed: a forged local receipt can claim an approved archive hash.
    public static bool VerifyInstalledCandidate(Game game,string? expectedArchiveSha256=null,string? expectedPluginSha256=null)
        =>(expectedArchiveSha256==null&&expectedPluginSha256==null||
            Hex(expectedArchiveSha256,64)&&Hex(expectedPluginSha256,64))&&
            VerifyInstalledCandidateCore(game,expectedArchiveSha256,expectedPluginSha256);

    static bool VerifyInstalledCandidateCore(Game game,string? expectedArchive,string? expectedPlugin)
    {
        lock(Gate)
        {
            try{
                game.RequireCurrentBuild();
                string root=Root(game);
                using var f=OpenReceipt(root,PathAt(root,ReceiptName),exclusive:false);
                var r=ReadReceipt(f,game);
                if(expectedArchive!=null&&expectedPlugin!=null){
                    CheckHash(r.ArchiveSha256,expectedArchive);CheckHash(r.PluginSha256,expectedPlugin);
                }
                var probe=RuntimeAdapterDiscovery.InspectNative(game);
                if(!probe.Dependencies.Any(d=>d.Middleware=="Unity")||probe.UnityLayout is not
                    {Backend:"Mono",CandidateVersion:true,LoaderFilesPresent:true} layout||
                    "Unity Mono "+layout.Version!=r.EngineVersion||probe.Architecture!=r.Architecture)return false;
                var loader=CheckLoader(root,probe.Architecture);
                CheckHash(LoaderFingerprint(root,loader),r.LoaderFingerprint);
                if(!MatchesOrAbsent(root,PathAt(root,PluginRelative),r.PluginSha256,MaxPlugin)||
                    !MatchesOrAbsent(root,PathAt(root,AuthorizedGameDescriptor.FileName),r.DescriptorSha256,MaxManifest))return false;
                CheckPlugin(ReadScoped(root,PluginRelative,MaxPlugin));
                var manifest=AuthorizedGameDescriptor.Parse(ReadScoped(root,AuthorizedGameDescriptor.FileName,MaxManifest));
                string[] required=[PluginRelative,"BepInEx/core/BepInEx.dll","BepInEx/core/0Harmony.dll",..loader];
                return manifest is {Version:1,Adapter:EventAdapter.Generic,IntegrationKind:"ReusableRuntime",
                    CompleteEffects:false,Effects.Length:0,MiddlewareVersion:"Unity AudioSource",AdapterAssets:{},AudioAssets:null}
                    &&manifest.EngineVersion==r.EngineVersion&&
                    manifest.AdapterAssets.Order(StringComparer.Ordinal).SequenceEqual(required.Order(StringComparer.Ordinal));
            }catch(Exception e)when(e is IOException or InvalidDataException or UnauthorizedAccessException or JsonException
                or BadImageFormatException or ArgumentException or OverflowException or PlatformNotSupportedException)
            {return false;}
        }
    }

    // Explicit user-authorized remove or interrupted-install recovery. No
    // rescan is required before removal: installing the descriptor changes
    // the game's build fingerprint, but never its registered root or ID.
    public static void Remove(Game game)
    {
        lock(Gate)
        {
            string root=Root(game),path=PathAt(root,ReceiptName);
            if(!Present(path)){
                // A fully written pre-publication journal may have survived a
                // crash before rename. No plugin or descriptor is owned yet.
                string stage=PathAt(root,ReceiptStage);
                if(!Present(stage))throw new FileNotFoundException("No package installation receipt.");
                if(Present(PathAt(root,PluginRelative))||Present(PathAt(root,AuthorizedGameDescriptor.FileName)))
                    throw new IOException("Conflicting files; no trusted installation journal.");
                using var staged=OpenReceipt(root,stage,exclusive:true);
                ReadReceipt(staged,game);
                DeleteOpened(root,stage,staged);
                return;
            }
            using var receiptFile=OpenReceipt(root,path,exclusive:true);
            var receipt=ReadReceipt(receiptFile,game);
            Rollback(root,receipt,receiptFile);
        }
    }

    static string Root(Game g)
    {
        if(g.Folder==null||g.ExecutablePath==null||g.Id.Length is <1 or >256||!Path.IsPathFullyQualified(g.Folder)||
            !Path.IsPathFullyQualified(g.ExecutablePath))throw new InvalidDataException("A registered local game executable is required.");
        string root=Files.PlainDirectory(g.Folder);
        using var executable=Files.OpenScopedRead(root,g.ExecutablePath,FileShare.ReadWrite|FileShare.Delete);
        return root;
    }
    static string PathAt(string root,string relative)=>Path.Combine(root,relative.Replace('/',Path.DirectorySeparatorChar));
    static string Stage(string root,Receipt r,bool plugin)=>plugin
        ?PathAt(root,"BepInEx/plugins/.hapticbridge-mono."+r.Nonce+".pending")
        :PathAt(root,".hapticbridge-mono."+r.Nonce+".pending");
    static bool Present(string path)
    {
        var f=new FileInfo(path);return f.LinkTarget!=null||f.Exists||Directory.Exists(path);
    }
    static void EnsureAbsent(string path)
    {
        if(Present(path))throw new IOException("Conflicting file or link: "+Path.GetFileName(path));
    }
    static string Hash(byte[] data)=>Convert.ToHexString(SHA256.HashData(data));
    static bool Hex(string? value,int length)=>value!=null&&value.Length==length&&value.All(char.IsAsciiHexDigit);
    static void CheckHash(string actual,string expected)
    {
        if(!string.Equals(actual,expected,StringComparison.OrdinalIgnoreCase))throw new InvalidDataException("Package/file SHA-256 mismatch.");
    }
    static byte[] Bounded(Stream stream,int maximum)
    {
        if(stream.Length is <1||stream.Length>maximum)throw new InvalidDataException("Invalid bounded file size.");
        byte[] bytes=new byte[(int)stream.Length];stream.ReadExactly(bytes);
        if(stream.ReadByte()!=-1)throw new InvalidDataException("File changed during reading.");
        return bytes;
    }
    static byte[] Entry(ZipArchiveEntry entry,int max)
    {
        if(entry.Length is <1||entry.Length>max||entry.CompressedLength is <1||entry.CompressedLength>MaxArchive||
            ((entry.ExternalAttributes>>16)&0xF000) is not (0 or 0x8000)||
            (entry.ExternalAttributes&((int)FileAttributes.Directory|(int)FileAttributes.ReparsePoint))!=0)
            throw new InvalidDataException("Invalid package entry.");
        using var stream=entry.Open();byte[] bytes=new byte[(int)entry.Length];stream.ReadExactly(bytes);
        if(stream.ReadByte()!=-1)throw new InvalidDataException("Package entry expanded beyond declared length.");
        return bytes;
    }
    static T Strict<T>(byte[] bytes,string[] names)
    {
        using var doc=JsonDocument.Parse(bytes,new JsonDocumentOptions{MaxDepth=4});
        if(doc.RootElement.ValueKind!=JsonValueKind.Object)throw new InvalidDataException("Invalid package metadata.");
        var fields=doc.RootElement.EnumerateObject().Select(x=>x.Name).ToArray();
        if(!fields.Order(StringComparer.Ordinal).SequenceEqual(names.Order(StringComparer.Ordinal)))
            throw new InvalidDataException("Unexpected or duplicate metadata fields.");
        return JsonSerializer.Deserialize<T>(bytes,StrictJson)??throw new InvalidDataException("Empty package metadata.");
    }
    static bool Candidate(string engine,string arch)=>engine is "Unity Mono 2019.4.40f1" or "Unity Mono 2022.3.5f1" &&
        arch is "ELF x64" or "Windows x64";
    static Parsed ReadPackage(string archive,string expected)
    {
        if(!Path.IsPathFullyQualified(archive)||!Hex(expected,64))throw new InvalidDataException("An explicit archive path and expected SHA-256 are required.");
        string full=Path.GetFullPath(archive);
        using var file=Files.OpenScopedRead(Path.GetDirectoryName(full)!,full);
        byte[] bytes=Bounded(file,MaxArchive);string hash=Hash(bytes);CheckHash(hash,expected);
        using var zip=new ZipArchive(new MemoryStream(bytes,writable:false),ZipArchiveMode.Read);
        if(zip.Entries.Count!=2||!zip.Entries.Select(e=>e.FullName).Order(StringComparer.Ordinal)
            .SequenceEqual(new[]{PluginEntry,ManifestEntry}.Order(StringComparer.Ordinal)))
            throw new InvalidDataException("Package must contain exactly manifest.json and HapticBridge.Mono.dll.");
        var m=Strict<Package>(Entry(zip.GetEntry(ManifestEntry)!,MaxManifest),
            ["Version","Adapter","EngineVersion","Architecture","PluginSha256"]);
        if(m.Version!=1||m.Adapter!="Generic"||!Candidate(m.EngineVersion,m.Architecture)||!Hex(m.PluginSha256,64))
            throw new InvalidDataException("Unsupported package target.");
        byte[] plugin=Entry(zip.GetEntry(PluginEntry)!,MaxPlugin);
        CheckHash(Hash(plugin),m.PluginSha256);CheckPlugin(plugin);
        return new(m,plugin,hash);
    }

    static string AssemblyName(MetadataReader reader,EntityHandle scope)
        =>scope.Kind==HandleKind.AssemblyReference?reader.GetString(reader.GetAssemblyReference((AssemblyReferenceHandle)scope).Name):"";
    static bool Type(MetadataReader reader,EntityHandle handle,string ns,string name,string assembly)
    {
        if(handle.Kind!=HandleKind.TypeReference)return false;
        var type=reader.GetTypeReference((TypeReferenceHandle)handle);
        return reader.GetString(type.Namespace)==ns&&reader.GetString(type.Name)==name&&AssemblyName(reader,type.ResolutionScope)==assembly;
    }
    static void CheckPlugin(byte[] bytes)
    {
        using var pe=new PEReader(new MemoryStream(bytes,writable:false));
        var cor=pe.PEHeaders.CorHeader;
        if(!pe.HasMetadata||cor==null||(cor.Flags&CorFlags.ILOnly)==0||(cor.Flags&(CorFlags.NativeEntryPoint|CorFlags.Requires32Bit))!=0||
            pe.PEHeaders.CoffHeader.Machine is not(Machine.I386 or Machine.Amd64))
            throw new InvalidDataException("Not a compatible managed-only x64/AnyCPU observer.");
        var m=pe.GetMetadataReader();
        if(!m.IsAssembly||m.GetString(m.GetAssemblyDefinition().Name)!="HapticBridge.Mono")
            throw new InvalidDataException("Unexpected plugin assembly identity.");
        var refs=m.AssemblyReferences.Select(x=>m.GetString(m.GetAssemblyReference(x).Name)).ToHashSet(StringComparer.Ordinal);
        if(!refs.Contains("BepInEx")||!refs.Contains("0Harmony")||!refs.Contains("UnityEngine.CoreModule")||
            !refs.Contains("UnityEngine.AudioModule"))throw new InvalidDataException("Unexpected observer assembly references.");
        int matching=0,pluginCount=0;
        foreach(var h in m.TypeDefinitions)
        {
            var type=m.GetTypeDefinition(h);
            foreach(var attrHandle in type.GetCustomAttributes())
            {
                var a=m.GetCustomAttribute(attrHandle);
                if(a.Constructor.Kind!=HandleKind.MemberReference)continue;
                var constructor=m.GetMemberReference((MemberReferenceHandle)a.Constructor);
                if(!Type(m,constructor.Parent,"BepInEx","BepInPlugin","BepInEx"))continue;
                pluginCount++;
                if(m.GetString(type.Namespace)!="HapticBridge.AuthorizedUnity"||m.GetString(type.Name)!="MonoObserver"||
                    !Type(m,type.BaseType,"BepInEx","BaseUnityPlugin","BepInEx"))continue;
                var blob=m.GetBlobReader(a.Value);
                if(blob.ReadUInt16()==1&&blob.ReadSerializedString()=="org.hapticbridge.mono.observer"&&
                    blob.ReadSerializedString()=="HapticBridge Mono observer"&&blob.ReadSerializedString()=="3.0.0"&&
                    blob.ReadUInt16()==0&&blob.RemainingBytes==0)matching++;
            }
        }
        if(matching!=1||pluginCount!=1)throw new InvalidDataException("Unexpected BepInEx plugin metadata.");
    }
    static byte[] ReadScoped(string root,string relative,int max)
    {
        using var file=Files.OpenScopedRead(root,PathAt(root,relative));return Bounded(file,max);
    }
    static void LoaderAssembly(string root,string leaf,string name)
    {
        using var pe=new PEReader(new MemoryStream(ReadScoped(root,"BepInEx/core/"+leaf,MaxPlugin),writable:false));
        if(!pe.HasMetadata||pe.PEHeaders.CorHeader==null)throw new InvalidDataException("Invalid managed loader.");
        var m=pe.GetMetadataReader();
        if(!m.IsAssembly||m.GetString(m.GetAssemblyDefinition().Name)!=name)throw new InvalidDataException("Unexpected loader assembly identity.");
        if(name=="BepInEx"&&m.GetAssemblyDefinition().Version.Major!=5)throw new InvalidDataException("Only BepInEx 5 Mono layout supported.");
    }
    static string[] CheckLoader(string root,string arch)
    {
        LoaderAssembly(root,"BepInEx.dll","BepInEx");LoaderAssembly(root,"0Harmony.dll","0Harmony");
        LoaderAssembly(root,"BepInEx.Preloader.dll","BepInEx.Preloader");
        if(arch=="ELF x64")
        {
            // Exact existing Linux loader/script from the two previously
            // qualified BepInEx private stock-player layouts. No arbitrary
            // loader script execution and no new loader download.
            CheckHash(Hash(ReadScoped(root,"run_bepinex.sh",65536)),"FCE0304A2A34BF0104F685A94DDD6F4236E98F360AE67498FD78A83217757A60");
            CheckHash(Hash(ReadScoped(root,"libdoorstop.so",MaxPlugin)),"42287F4B8A3A3607F5E7F026657D022DA69BC678385986BACE3D7C4979321EDF");
            return ["libdoorstop.so","run_bepinex.sh"];
        }
        // Windows layout is a structural candidate only, not a qualified
        // native loader. Reject ambiguous redirects or additional loaders.
        using(var pe=new PEReader(new MemoryStream(ReadScoped(root,"winhttp.dll",MaxPlugin),writable:false)))
            if(pe.PEHeaders.CoffHeader.Machine!=Machine.Amd64||pe.PEHeaders.CorHeader!=null)
                throw new InvalidDataException("Unsupported Windows loader architecture.");
        var entries=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        foreach(var raw in Encoding.UTF8.GetString(ReadScoped(root,"doorstop_config.ini",65536)).Split('\n'))
        {
            string line=raw.Trim().TrimStart('\uFEFF');
            if(line.Length==0||line.StartsWith('#')||line.StartsWith(';')||line.StartsWith('[')&&line.EndsWith(']'))continue;
            int split=line.IndexOf('=');if(split<1)throw new InvalidDataException("Invalid loader config.");
            string key=line[..split].Trim(),value=line[(split+1)..].Trim();
            if(!entries.TryAdd(key,value))throw new InvalidDataException("Ambiguous loader config.");
        }
        if(!entries.TryGetValue("enabled",out var enabled)||enabled!="true"||
            !entries.TryGetValue("target_assembly",out var target)||target.Replace('\\','/')!="BepInEx/core/BepInEx.Preloader.dll"||
            entries.Any(x=>(x.Key.Contains("override",StringComparison.OrdinalIgnoreCase)||x.Key.StartsWith("coreclr",StringComparison.OrdinalIgnoreCase)
                ||x.Key=="corlib_dir")&&x.Value.Length!=0)||
            entries.TryGetValue("ignore_disable_switch",out var ignore)&&ignore!="false"||
            entries.TryGetValue("debug_enabled",out var debugging)&&debugging!="false"||
            entries.TryGetValue("debug_suspend",out var suspended)&&suspended!="false")
            throw new InvalidDataException("Unsupported Windows loader configuration.");
        return ["winhttp.dll","doorstop_config.ini"];
    }

    static string LoaderFingerprint(string root,string[] loader)
    {
        string[] files=["BepInEx/core/BepInEx.dll","BepInEx/core/0Harmony.dll","BepInEx/core/BepInEx.Preloader.dll",..loader];
        using var hash=IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        foreach(var relative in files.Order(StringComparer.Ordinal)){
            hash.AppendData(Encoding.UTF8.GetBytes(relative));
            hash.AppendData(SHA256.HashData(ReadScoped(root,relative,MaxPlugin)));
        }
        return Convert.ToHexString(hash.GetHashAndReset());
    }

    static void WriteNew(string root,string path,byte[] bytes)
    {
        Files.PlainDirectory(root);Files.PlainDirectory(Path.GetDirectoryName(path)!);EnsureAbsent(path);
        using var file=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None);
        Files.VerifyOpenedPath(file,path);file.Write(bytes);file.Flush(true);Files.VerifyOpenedPath(file,path);
    }
    static void Publish(string root,string source,string target,string expected)
    {
        Files.PlainDirectory(root);Files.PlainDirectory(Path.GetDirectoryName(target)!);EnsureAbsent(target);
        using(var sourceFile=Files.OpenScopedRead(root,source,FileShare.Read|FileShare.Delete))
            CheckHash(Convert.ToHexString(SHA256.HashData(sourceFile)),expected);
        File.Move(source,target,false);
        using var verified=Files.OpenScopedRead(root,target);CheckHash(Convert.ToHexString(SHA256.HashData(verified)),expected);
    }
    static FileStream OpenReceipt(string root,string path,bool exclusive)
    {
        // FileShare.Delete permits removal while this verified receipt handle
        // is still open, without unlocking and deleting a new receipt.
        if(!exclusive)return Files.OpenScopedRead(root,path);
        using(var read=Files.OpenScopedRead(root,path)){}
        var file=new FileStream(path,FileMode.Open,FileAccess.ReadWrite,FileShare.Delete);
        try{Files.VerifyOpenedPath(file,path);if(OperatingSystem.IsWindows()||OperatingSystem.IsLinux())file.Lock(0,1);else throw new PlatformNotSupportedException("Package installation requires Windows or Linux.");return file;}
        catch{file.Dispose();throw;}
    }
    static Receipt ReadReceipt(FileStream f,Game game)
    {
        f.Position=0;
        var value=Strict<Receipt>(Bounded(f,MaxManifest),["Version","GameId","Nonce","EngineVersion","Architecture","ArchiveSha256","PluginSha256","DescriptorSha256","LoaderFingerprint"]);
        if(value.Version!=1||value.GameId!=game.Id||!Hex(value.Nonce,32)||!Candidate(value.EngineVersion,value.Architecture)||
            !Hex(value.ArchiveSha256,64)||!Hex(value.PluginSha256,64)||!Hex(value.DescriptorSha256,64)||!Hex(value.LoaderFingerprint,64))
            throw new InvalidDataException("Invalid installation receipt.");
        return value;
    }
    static bool MatchesOrAbsent(string root,string path,string expected,int max)
    {
        if(!Present(path))return false;
        using var file=Files.OpenScopedRead(root,path);
        if(file.Length is <1||file.Length>max)throw new InvalidDataException("Modified installed file.");
        CheckHash(Convert.ToHexString(SHA256.HashData(file)),expected);return true;
    }
    static void DeleteOpened(string root,string path,FileStream stream)
    {
        Files.PlainDirectory(root);Files.PlainDirectory(Path.GetDirectoryName(path)!);
        Files.VerifyOpenedPath(stream,path);File.Delete(path);
    }
    static void DeleteVerified(string root,string path,string digest,int max)
    {
        if(!Present(path))return;
        using var file=Files.OpenScopedRead(root,path,FileShare.Read|FileShare.Delete);
        if(file.Length is <1||file.Length>max)throw new InvalidDataException("Modified installed file.");
        CheckHash(Convert.ToHexString(SHA256.HashData(file)),digest);
        DeleteOpened(root,path,file);
    }
    static void DeleteStage(string root,string path,int max)
    {
        if(!Present(path))return;
        // A partial write may contain fewer bytes than its expected digest.
        // Only the unique nonce-scoped non-loadable stage names from the
        // complete validated receipt are eligible for interrupted cleanup.
        using var file=Files.OpenScopedRead(root,path,FileShare.Read|FileShare.Delete);
        if(file.Length>max)throw new InvalidDataException("Oversized staging file.");
        DeleteOpened(root,path,file);
    }
    static void Rollback(string root,Receipt receipt,FileStream receiptFile)
    {
        string plugin=PathAt(root,PluginRelative),descriptor=PathAt(root,AuthorizedGameDescriptor.FileName);
        // Validate both public files before changing either. Never remove
        // an unexpectedly modified file or an unrelated descriptor.
        if(MatchesOrAbsent(root,plugin,receipt.PluginSha256,MaxPlugin))
            CheckPlugin(ReadScoped(root,PluginRelative,MaxPlugin));
        if(MatchesOrAbsent(root,descriptor,receipt.DescriptorSha256,MaxManifest))
        {
            var d=AuthorizedGameDescriptor.Parse(ReadScoped(root,AuthorizedGameDescriptor.FileName,MaxManifest));
            if(d is not {Version:1,Adapter:EventAdapter.Generic,IntegrationKind:"ReusableRuntime",CompleteEffects:false,Effects.Length:0,MiddlewareVersion:"Unity AudioSource"}
                ||d.EngineVersion!=receipt.EngineVersion)throw new InvalidDataException("Receipt does not match a reusable Mono descriptor.");
        }
        DeleteStage(root,Stage(root,receipt,true),MaxPlugin);
        DeleteStage(root,Stage(root,receipt,false),MaxManifest);
        DeleteVerified(root,descriptor,receipt.DescriptorSha256,MaxManifest);
        DeleteVerified(root,plugin,receipt.PluginSha256,MaxPlugin);
        DeleteOpened(root,PathAt(root,ReceiptName),receiptFile);
    }
}
