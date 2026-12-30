using System.Buffers.Binary;
using System.Reflection.PortableExecutable;
using System.Text;

namespace HapticBridge.Core.Spatial;

public sealed record RuntimeImport(string Middleware, string Library, string Evidence);
/// <summary>Read-only concrete dependency evidence. No game code executed and
/// no runtime or ABI claim from an import name. Later qualification evidence
/// must be attached independently, not inferred from these fields.</summary>
public sealed record RuntimeDiscovery(string Architecture, RuntimeImport[] Dependencies,
    bool RuntimeDetected=false, bool ApiAbiVerified=false, bool SourceMetadataAccessible=false,
    bool IndividualLiveSourcesAccessible=false, bool GameplayVerified=false,
    bool AutomaticExistingGameVerified=false, bool PhysicalHardwareVerified=false);

public static class RuntimeAdapterDiscovery
{
    public static RuntimeDiscovery Inspect(Game game)
    {
        if(game.Folder==null||game.ExecutablePath==null)return new("Unknown",[]);
        try {using var f=Files.OpenScopedRead(game.Folder,game.ExecutablePath,FileShare.ReadWrite|FileShare.Delete);return InspectBinary(f);}
        catch(Exception e) when(e is IOException or InvalidDataException or UnauthorizedAccessException or BadImageFormatException){return new("Unknown",[]);}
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
    static string? Family(string name)
    {
        string n=name.ToLowerInvariant();
        if(n is "openal32.dll" or "libopenal.so"||n.StartsWith("libopenal.so.",StringComparison.Ordinal))return "OpenAL";
        if(n.Contains("fmodex",StringComparison.Ordinal))return "FMOD Ex";
        if(n.StartsWith("fmodstudio",StringComparison.Ordinal)||n.StartsWith("libfmodstudio",StringComparison.Ordinal))return "FMOD Studio";
        if(n.StartsWith("fmod",StringComparison.Ordinal)||n.StartsWith("libfmod",StringComparison.Ordinal))return "FMOD Core (generation unverified)";
        if(n.Contains("aksoundengine",StringComparison.Ordinal)||n.Contains("wwise",StringComparison.Ordinal))return "Wwise";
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
    public bool Matches(Game game)=>GameBuild==game.Build&&Adapter==EventAdapter.OpenAL&&
        RuntimeVersion=="OpenAL Soft 1.25.2"&&Architecture=="ELF x64"&&
        AdapterFingerprint.Length==64&&AdapterFingerprint.All(char.IsAsciiHexDigitUpper);
    // Current Linux qualification route only, not a Windows package installer.
    // The caller has actually launched the exact pinned runtime; fingerprint
    // the package under the registered game's private root to invalidate it
    // across changes. An import alone is never sufficient for runtime support.
    internal static RuntimeSourceIdentity OpenALQualification(Game game,string library)
    {
        game.RequireCurrentBuild();var probe=RuntimeAdapterDiscovery.Inspect(game);
        if(!OperatingSystem.IsLinux()||probe.Architecture!="ELF x64"||!probe.Dependencies.Any(x=>x.Middleware=="OpenAL")||
            game.Folder==null||Path.GetFileName(library)!="libopenal.so.1.25.2")throw new InvalidDataException("Exact OpenAL runtime qualification inputs required.");
        using var f=Files.OpenScopedRead(game.Folder,library);if(f.Length is <1024 or >16_000_000)throw new InvalidDataException("Invalid runtime library length.");
        var fingerprint=Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(f));
        return new(EventAdapter.OpenAL,game.Build,"OpenAL Soft 1.25.2",probe.Architecture,fingerprint);
    }
}
internal sealed record ObservationSourceVersions(string? EngineVersion,string? MiddlewareVersion,string? RuntimeAdapterFingerprint);
