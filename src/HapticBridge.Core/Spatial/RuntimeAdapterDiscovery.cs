using System.Buffers.Binary;
using System.Reflection.PortableExecutable;
using System.Text;

namespace HapticBridge.Core.Spatial;

public sealed record RuntimeImport(string Middleware, string Library, string Evidence);
public sealed record UnityRuntimeLayout(string Version,string Backend,bool LoaderFilesPresent,bool CandidateVersion,string Evidence);
/// <summary>Read-only concrete dependency evidence. No game code executed and
/// no runtime or ABI claim from an import name. Later qualification evidence
/// must be attached independently, not inferred from these fields.</summary>
public sealed record RuntimeDiscovery(string Architecture, RuntimeImport[] Dependencies,
    bool RuntimeDetected=false, bool ApiAbiVerified=false, bool SourceMetadataAccessible=false,
    bool IndividualLiveSourcesAccessible=false, bool GameplayVerified=false,
    bool AutomaticExistingGameVerified=false, bool PhysicalHardwareVerified=false,UnityRuntimeLayout? UnityLayout=null);

public static class RuntimeAdapterDiscovery
{
    public static RuntimeDiscovery Inspect(Game game)=>Inspect(game,true);
    // Existing native package/identity qualification and Unity-only version
    // lookups retain the original native declarations and avoid an extra
    // managed setup scan. Managed hints belong only to discovery inventory.
    internal static RuntimeDiscovery InspectNative(Game game)=>Inspect(game,false);
    private static RuntimeDiscovery Inspect(Game game,bool includeManaged)
    {
        if(game.Folder==null||game.ExecutablePath==null)return new("Unknown",[]);
        try {using var f=Files.OpenScopedRead(game.Folder,game.ExecutablePath,FileShare.ReadWrite|FileShare.Delete);
            var binary=InspectBinary(f);var managed=includeManaged?ManagedRuntimeDeclarations.Inspect(game,f,binary.Architecture):[];
            return binary with {Dependencies=binary.Dependencies.Concat(managed).Distinct().Take(32).ToArray(),UnityLayout=InspectUnityLayout(game,binary.Architecture)};}
        catch(Exception e) when(e is IOException or InvalidDataException or UnauthorizedAccessException or BadImageFormatException){return new("Unknown",[]);}
    }
    public static UnityRuntimeLayout? InspectUnityLayout(Game game,string architecture)
    {
        if(game.Folder==null||game.ExecutablePath==null||architecture is not("ELF x64" or "Windows x64" or "Windows x86"))return null;
        string root=game.Folder,stem=Path.GetFileNameWithoutExtension(game.ExecutablePath),data=Path.Combine(root,stem+"_Data");
        try{
            using var f=Files.OpenScopedRead(root,Path.Combine(data,"globalgamemanagers"));
            var h=Read(f,0,80);if(h==null)return null;
            int version=BinaryPrimitives.ReadInt32BigEndian(h.AsSpan(8,4));
            int offset=version switch{21=>20,22=>48,_=>-1};
            if(offset<0)return null;
            int end=Array.IndexOf(h,(byte)0,offset);if(end<=offset||end-offset>30)return null;
            var name=Encoding.ASCII.GetString(h,offset,end-offset);
            if(!System.Text.RegularExpressions.Regex.IsMatch(name,@"\A[0-9]{1,4}\.[0-9]{1,2}\.[0-9]{1,3}[abfp][0-9]{1,4}\z"))return null;
            bool Exists(params string[] parts)
            {
                string path=Path.Combine(parts);
                try{using var check=Files.OpenScopedRead(root,path);return check.Length>0;}
                catch(Exception e)when(e is IOException or UnauthorizedAccessException or InvalidDataException){return false;}
            }
            bool il2cpp=Exists(root,"GameAssembly.dll")||Exists(root,"GameAssembly.so")||Exists(data,"Native","GameAssembly.so")||
                Directory.Exists(Path.Combine(data,"il2cpp_data"));
            string platform=architecture=="Windows x86"?"x86":"x86_64",lib=architecture.StartsWith("Windows",StringComparison.Ordinal)?"mono-2.0-bdwgc.dll":"libmonobdwgc-2.0.so";
            bool mono=Exists(data,"MonoBleedingEdge",platform,lib)&&Exists(data,"Managed","UnityEngine.AudioModule.dll");
            string backend=il2cpp?(mono?"Mixed/unsupported":"IL2CPP"):mono?"Mono":"Unknown";
            bool loader=Exists(root,"BepInEx","core","BepInEx.dll")&&Exists(root,"BepInEx","core","0Harmony.dll");
            bool candidate=backend=="Mono"&&(architecture is "Windows x64" or "ELF x64")&&(name is "2019.4.40f1" or "2022.3.5f1");
            // CandidateVersion means only exact source-target layout. It is
            // explicitly not a successfully loaded/qualified game adapter.
            return new(name,backend,loader,candidate,"Serialized Unity globalgamemanagers + scoped runtime layout; not live verification");
        }catch(Exception e)when(e is IOException or UnauthorizedAccessException or InvalidDataException or ArgumentException){return null;}
    }
    public static RuntimeDiscovery InspectBinary(Stream f)
    {
        try{
            var header=Read(f,0,64);if(header==null)return new("Unknown",[]);
            if(header[0]==0x7f&&header[1]=='E'&&header[2]=='L'&&header[3]=='F')return Elf(f,header);
            if(header[0]=='M'&&header[1]=='Z')return Pe(f);
        }catch(Exception e) when(e is IOException or InvalidDataException or UnauthorizedAccessException or BadImageFormatException or OverflowException or ArgumentOutOfRangeException){}
        return new("Unknown",[]);
    }
    static byte[]? Read(Stream f,long offset,int count)
    {
        if(offset<0||count<1||count>262144||offset>f.Length-count)return null;
        var b=new byte[count];f.Position=offset;f.ReadExactly(b);return b;
    }
    static string? Name(byte[]? b)
    {
        if(b==null)return null;int n=Array.IndexOf(b,(byte)0);if(n is <1 or >128)return null;
        for(int i=0;i<n;i++)if(b[i] is <32 or >126||b[i] is (byte)'/' or (byte)'\\')return null;
        return Encoding.ASCII.GetString(b,0,n);
    }
    internal static string? Family(string name)
    {
        string n=name.ToLowerInvariant();
        if(n is "openal32.dll" or "libopenal.so"||n.StartsWith("libopenal.so.",StringComparison.Ordinal))return "OpenAL";
        if(n.Contains("fmodex",StringComparison.Ordinal))return "FMOD Ex";
        if(n.StartsWith("fmodstudio",StringComparison.Ordinal)||n.StartsWith("libfmodstudio",StringComparison.Ordinal))return "FMOD Studio";
        if(n.StartsWith("fmod",StringComparison.Ordinal)||n.StartsWith("libfmod",StringComparison.Ordinal))return "FMOD Core (generation unverified)";
        if(n.Contains("aksoundengine",StringComparison.Ordinal)||n.Contains("akunitysoundengine",StringComparison.Ordinal)||n.Contains("wwise",StringComparison.Ordinal))return "Wwise";
        if(n.StartsWith("xaudio2",StringComparison.Ordinal))return "XAudio2";
        if(n is "unityplayer.dll" or "unityplayer.so")return "Unity";
        return null;
    }
    static RuntimeDiscovery Result(string architecture,IEnumerable<(string name,string evidence)> names)=>new(architecture,names
        .Where(x=>Family(x.name)!=null).Select(x=>new RuntimeImport(Family(x.name)!,x.name,x.evidence)).Distinct().Take(32).ToArray());
    static RuntimeDiscovery Pe(Stream f)
    {
        f.Position=0;using var pe=new PEReader(f,PEStreamOptions.LeaveOpen);
        string arch=pe.PEHeaders.CoffHeader.Machine switch{Machine.Amd64=>"Windows x64",Machine.I386=>"Windows x86",Machine.Arm64=>"Windows ARM64",_=>"Windows architecture unknown"};
        byte[]? Rva(int address,int count,bool allowShort=false)
        {
            if(address<=0||count<1)return null;
            foreach(var s in pe.PEHeaders.SectionHeaders){long delta=(long)address-s.VirtualAddress;if(delta<0||delta>=s.SizeOfRawData)continue;
                int n=allowShort?(int)Math.Min(count,s.SizeOfRawData-delta):count;if(delta+n>s.SizeOfRawData)return null;
                return Read(f,s.PointerToRawData+delta,n);}
            return null;
        }
        List<(string,string)> names=[];var d=pe.PEHeaders.PEHeader?.ImportTableDirectory;
        if(d is {RelativeVirtualAddress:>0,Size:>=20})for(int i=0;i<Math.Min(256,d.Value.Size/20);i++){
            var row=Rva(checked(d.Value.RelativeVirtualAddress+i*20),20);if(row==null)break;
            if(row.All(x=>x==0))break;int p=BinaryPrimitives.ReadInt32LittleEndian(row.AsSpan(12));if(Name(Rva(p,129,true)) is {} n)names.Add((n,"PE import table (declared dependency)"));
        }
        var delayed=pe.PEHeaders.PEHeader?.DelayImportTableDirectory;
        if(delayed is {RelativeVirtualAddress:>0,Size:>=32})for(int i=0;i<Math.Min(128,delayed.Value.Size/32);i++){
            var row=Rva(checked(delayed.Value.RelativeVirtualAddress+i*32),32);if(row==null||row.All(x=>x==0))break;
            if((BinaryPrimitives.ReadInt32LittleEndian(row)&1)==0)continue; // legacy VA, not trustworthy to guess
            int p=BinaryPrimitives.ReadInt32LittleEndian(row.AsSpan(4));if(Name(Rva(p,129,true)) is {} n)names.Add((n,"PE delayed import table (not loaded proof)"));
        }
        return Result(arch,names);
    }
    static RuntimeDiscovery Elf(Stream f,byte[] h)
    {
        if(h[4]!=2||h[5]!=1)return new(h[4]==1?"ELF 32-bit (not analyzed)":"ELF architecture unknown",[]);
        ushort machine=BinaryPrimitives.ReadUInt16LittleEndian(h.AsSpan(18));string arch=machine switch{62=>"ELF x64",183=>"ELF ARM64",_=>"ELF64 architecture unknown"};
        long ph=checked((long)BinaryPrimitives.ReadUInt64LittleEndian(h.AsSpan(32)));int size=BinaryPrimitives.ReadUInt16LittleEndian(h.AsSpan(54)),count=BinaryPrimitives.ReadUInt16LittleEndian(h.AsSpan(56));
        if(size is <56 or >256||count is <1 or >128)return new(arch,[]);
        List<(ulong va,ulong length,long file)> loads=[];long dyn=0;ulong dynSize=0;
        for(int i=0;i<count;i++){
            var row=Read(f,checked(ph+(long)i*size),56);if(row==null)return new(arch,[]);
            uint kind=BinaryPrimitives.ReadUInt32LittleEndian(row);long file=checked((long)BinaryPrimitives.ReadUInt64LittleEndian(row.AsSpan(8)));ulong va=BinaryPrimitives.ReadUInt64LittleEndian(row.AsSpan(16)),len=BinaryPrimitives.ReadUInt64LittleEndian(row.AsSpan(32));
            if(file<0||len>(ulong)f.Length||file>f.Length-(long)len)continue;
            if(kind==1)loads.Add((va,len,file));else if(kind==2&&dyn==0){dyn=file;dynSize=len;}
        }
        if(dyn<=0||dynSize<16)return new(arch,[]);ulong table=0,slen=0;List<ulong> offsets=[];
        for(int i=0;i<(int)Math.Min(512ul,dynSize/16);i++){
            var row=Read(f,checked(dyn+i*16L),16);if(row==null)break;long tag=BinaryPrimitives.ReadInt64LittleEndian(row);ulong val=BinaryPrimitives.ReadUInt64LittleEndian(row.AsSpan(8));
            if(tag==0)break;if(tag==1&&offsets.Count<256)offsets.Add(val);else if(tag==5)table=val;else if(tag==10)slen=val;
        }
        if(table==0||slen==0)return new(arch,[]);List<(string,string)> names=[];
        foreach(ulong offset in offsets){if(offset>=slen||table>ulong.MaxValue-offset)continue;ulong v=table+offset;
            foreach(var l in loads){if(v<l.va||v-l.va>=l.length)continue;ulong delta=v-l.va;int n=(int)Math.Min(129ul,Math.Min(slen-offset,l.length-delta));
                if(Name(Read(f,checked(l.file+(long)delta),n)) is {} name)names.Add((name,"ELF DT_NEEDED (declared dependency)"));break;}
        }
        return Result(arch,names);
    }
}

// Trusted launch/qualification code supplies this identity after checking the
// exact selected runtime library. The model cannot create or activate it.
public sealed record RuntimeSourceIdentity(EventAdapter Adapter,string GameBuild,string RuntimeVersion,
    string Architecture,string AdapterFingerprint,string? EngineVersion=null)
{
    public bool Matches(Game game)=>GameBuild==game.Build&&AdapterFingerprint is {Length:64}&&AdapterFingerprint.All(char.IsAsciiHexDigitUpper)&&
        (Adapter==EventAdapter.OpenAL&&RuntimeVersion=="OpenAL Soft 1.25.2"&&Architecture=="ELF x64"||
         Adapter==EventAdapter.Generic&&RuntimeVersion=="Unity AudioSource"&&(Architecture is "ELF x64" or "Windows x64")&&
         (EngineVersion is "Unity Mono 2019.4.40f1" or "Unity Mono 2022.3.5f1"));
    // An observation-only setup must not silence the universal fallback
    // before the saved exact profile has a genuinely renderable source.
    public bool HasPlayableProfile(Game game,SpatialProfile? profile)
    {
        if(!Matches(game)||profile is not {Route:ProfileRoute.Engine,Graph:{},Classifications:{}}||
            profile.GameId!=game.Id||profile.Build!=game.Build||profile.RuntimeAdapterFingerprint!=AdapterFingerprint)return false;
        try{profile.Validate();}catch(InvalidDataException){return false;}
        profile=profile.WithAuthorizedEventDefaults();
        string provenance=AuthorizedEventFeed.Provenance(Adapter);
        return profile.Classifications!.Any(c=>c.Certain&&c.Provenance==provenance&&c.Category!=Sound.Ui&&
            HasPlayableRoute(profile,c.Id,c.Provenance,c.Category));
    }
    // Same scope, precedence, mute, and threshold checks for prospective
    // profile ownership and for the actual measured source. The supplied
    // profile is validated with authorized defaults before either call.
    internal static bool HasPlayableRoute(SpatialProfile profile,string id,string provenance,Sound category,
        double? measuredLevel=null,double? measuredConfidence=null)
    {
        if(category is Sound.Unknown or Sound.Music or Sound.Dialogue or Sound.Any||
            category==Sound.Ui&&!IntentionalUi.HasRoute(profile,id,provenance))return false;
        if(measuredLevel is {} amplitude&&(!double.IsFinite(amplitude)||amplitude is <=0 or >1)||
            measuredConfidence is {} confidence&&(!double.IsFinite(confidence)||confidence is <0 or >1))return false;
        var routes=profile.Graph!.Routes;
        if(routes.Any(r=>r.Source==SourceBand.Event&&r.Suppress&&r.EventId==id&&
            (r.EventProvenance==null||r.EventProvenance==provenance)&&(r.Match==Sound.Any||r.Match==category)))return false;
        bool Match(Route r)=>r.Source==SourceBand.Event&&!r.Suppress&&
            (r.EventId==null||r.EventId==id)&&(r.EventProvenance==null||r.EventProvenance==provenance)&&
            (category==Sound.Ui?IntentionalUi.IsRoute(r,id,provenance):
                r.Match==category||r.Match==Sound.Any&&category!=Sound.Ambient);
        // An explicit ID route shadows category fallback even if muted.
        bool specific=routes.Any(r=>Match(r)&&r.EventId!=null);
        return routes.Any(r=>Match(r)&&(!specific||r.EventId!=null)&&profile.Voices[r.Voice].Gain>0&&
            r.Threshold<1&&(measuredLevel==null||measuredLevel>=r.Threshold)&&
            // Renderer treats authorized physical confidence as positional
            // and keeps measured unpositioned effects centered. Ambient
            // still requires its explicitly configured confidence gate.
            (category!=Sound.Ambient||measuredConfidence==null||measuredConfidence>=r.Minimum));
    }

    // Development-only source installer remains available as a scoped
    // observation candidate, but cannot grant packaged runtime ownership.
    private static bool LegacyReceiptMatches(Game game)
    {
        if(game.Folder==null)return false;
        try{
            using var f=Files.OpenScopedRead(game.Folder,Path.Combine(game.Folder,"hapticbridge.runtime-mono.install.json"));
            if(f.Length is <1 or >4096)return false;
            var receipt=System.Text.Json.JsonSerializer.Deserialize<Dictionary<string,string>>(f);
            if(receipt==null||receipt.Count!=2)return false;
            foreach(string relative in new[]{UnityObserverPackage.PluginRelative,AuthorizedGameDescriptor.FileName}){
                if(!receipt.TryGetValue(relative,out var value)||value==null||value.Length!=64)return false;
                using var entry=Files.OpenScopedRead(game.Folder,Path.Combine(game.Folder,relative));
                if(entry.Length is <1 or >16_000_000||
                    !Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(entry)).Equals(value,StringComparison.OrdinalIgnoreCase))return false;
            }
            return true;
        }catch(Exception e)when(e is IOException or UnauthorizedAccessException or InvalidDataException or System.Text.Json.JsonException or ArgumentException){return false;}
    }

    // This binds a selected, explicitly installed, exact runtime package to
    // its game build. It is not proof that the game actually loaded or
    // exported anything; unknown/partial feeds still cannot seize ownership.
    public static RuntimeSourceIdentity? TryDeclaredUnity(Game game,AuthorizedGameDescriptor? descriptor,bool allowNextLaunchCandidate=false)
    {
        if(descriptor is not {IntegrationKind:"ReusableRuntime",Adapter:EventAdapter.Generic,CompleteEffects:false,Effects.Length:0,
            MiddlewareVersion:"Unity AudioSource",AdapterAssets:{}}||game.Folder==null)return null;
        try{
            var probe=RuntimeAdapterDiscovery.InspectNative(game);
            if(!probe.Dependencies.Any(d=>d.Middleware=="Unity")||probe.UnityLayout is not {Backend:"Mono",CandidateVersion:true,LoaderFilesPresent:true} layout||
                descriptor.EngineVersion!="Unity Mono "+layout.Version)return null;
            var packageReceipt=new FileInfo(Path.Combine(game.Folder,UnityObserverPackage.ReceiptName));
            bool packaged=packageReceipt.Exists||packageReceipt.LinkTarget!=null;
            if(packaged?!(UnityObserverPackageCatalog.ApprovedInstalled(game)||allowNextLaunchCandidate&&UnityObserverPackageCatalog.ApprovedNextLaunchInstalled(game)):!LegacyReceiptMatches(game))return null;
            string[] loader=probe.Architecture=="Windows x64"?["winhttp.dll","doorstop_config.ini"]:["libdoorstop.so","run_bepinex.sh"];
            string[] required=["BepInEx/plugins/HapticBridge.Mono.dll","BepInEx/core/BepInEx.dll","BepInEx/core/0Harmony.dll",..loader];
            if(!required.Order(StringComparer.Ordinal).SequenceEqual(descriptor.AdapterAssets.Order(StringComparer.Ordinal)))return null;
            using var hash=System.Security.Cryptography.IncrementalHash.CreateHash(System.Security.Cryptography.HashAlgorithmName.SHA256);
            string[] fingerprintAssets=packaged?[..required,"BepInEx/core/BepInEx.Preloader.dll"]:required;
            foreach(string relative in fingerprintAssets.Order(StringComparer.Ordinal)){
                using var stream=Files.OpenScopedRead(game.Folder,Path.Combine(game.Folder,relative));
                if(stream.Length is <1 or >16_000_000)return null;
                hash.AppendData(Encoding.UTF8.GetBytes(relative));
                hash.AppendData(System.Security.Cryptography.SHA256.HashData(stream));
            }
            return new(EventAdapter.Generic,game.Build,"Unity AudioSource",probe.Architecture,Convert.ToHexString(hash.GetHashAndReset()),descriptor.EngineVersion);
        }catch(Exception e) when(e is IOException or UnauthorizedAccessException or InvalidDataException or ArgumentException){return null;}
    }
    // Current Linux qualification route only, not a Windows package installer.
    // The caller has actually launched the exact pinned runtime; fingerprint
    // the package under the registered game's private root to invalidate it
    // across changes. An import alone is never sufficient for runtime support.
    internal static RuntimeSourceIdentity OpenALQualification(Game game,string library)
    {
        game.RequireCurrentBuild();
        if(!OperatingSystem.IsLinux()||game.Folder==null||game.ExecutablePath==null||Path.GetFileName(library)!="libopenal.so.1.25.2")
            throw new InvalidDataException("Exact OpenAL runtime qualification inputs required.");
        // Preserve the existing native DT_NEEDED qualification boundary.
        // Managed P/Invoke declarations are static hints, never loaded proof.
        using var executable=Files.OpenScopedRead(game.Folder,game.ExecutablePath);
        var probe=RuntimeAdapterDiscovery.InspectBinary(executable);
        if(probe.Architecture!="ELF x64"||!probe.Dependencies.Any(x=>x.Middleware=="OpenAL"))
            throw new InvalidDataException("Exact native OpenAL runtime qualification inputs required.");
        using var f=Files.OpenScopedRead(game.Folder,library);if(f.Length is <1024 or >16_000_000)throw new InvalidDataException("Invalid runtime library length.");
        var fingerprint=Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(f));
        return new(EventAdapter.OpenAL,game.Build,"OpenAL Soft 1.25.2",probe.Architecture,fingerprint);
    }
}
internal sealed record ObservationSourceVersions(string? EngineVersion,string? MiddlewareVersion,string? RuntimeAdapterFingerprint);
