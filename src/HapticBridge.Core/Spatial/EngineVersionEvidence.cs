using System.Buffers.Binary;
using System.Reflection.PortableExecutable;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace HapticBridge.Core.Spatial;

public sealed record EngineVersionHint(string Component,string Version,string Evidence);
// Read version metadata only. These are installation hints, never proof of
// a loaded module, ABI compatibility, a working exporter or game support.
public static class EngineVersionEvidence
{
    private static string? Family(string file)
    {
        string name=Path.GetFileName(file).ToLowerInvariant();
        if(name.StartsWith("fmodex")||name.StartsWith("fmodevent")||name.StartsWith("libfmodex")||name.StartsWith("libfmodevent"))return "FMOD legacy";
        if(name.StartsWith("fmodstudio")||name.StartsWith("libfmodstudio"))return "FMOD Studio";
        if(name.StartsWith("fmod")||name.StartsWith("libfmod"))return "FMOD Core";
        if(name.StartsWith("aksoundengine")||name.StartsWith("libaksoundengine")||name.StartsWith("akunitysoundengine")||name.StartsWith("libakunitysoundengine"))return "Wwise SoundEngine";
        if(name.StartsWith("wwise")||name.StartsWith("akwwise"))return "Wwise component";
        if(name.StartsWith("openal32")||name.StartsWith("libopenal")||name.StartsWith("soft_oal"))return "OpenAL library";
        if(name is "unityplayer.dll" or "unityplayer.dylib" or "unityplayer.so" or "libunity.so")return "Unity player";
        if(name.StartsWith("ue4editor-core")||name.StartsWith("unrealeditor-core")||name is "ue4game.exe" or "unrealgame.exe")return "Unreal engine";
        if(Regex.IsMatch(name,@"\Axaudio2_[789]\.dll\z"))return "XAudio2";
        return null;
    }

    public static EngineVersionHint[] Inspect(Game game,IEnumerable<string> discovered)
    {
        if(game.Folder is not { } root)return [];
        var result=new List<EngineVersionHint>(16);
        if(WwiseGeneratedMetadata.Inspect(game)?.GeneratorVersion is {} generator)
            result.Add(new("Wwise SoundBank generator",generator,"Generated ProjectInfo.json (not loaded runtime)"));
        if(RuntimeAdapterDiscovery.InspectNative(game).UnityLayout is {} unity)result.Add(new("Unity "+unity.Backend,unity.Version,unity.Evidence));
        foreach(var path in discovered.Where(p=>Family(p)!=null).Take(32))
        {
            string family=Family(path)!;string name=Path.GetFileName(path);
            try
            {
                using var stream=Files.OpenScopedRead(root,path,FileShare.ReadWrite|FileShare.Delete);
                string? version=null;
                if(name.EndsWith(".dll",StringComparison.OrdinalIgnoreCase)||name.EndsWith(".exe",StringComparison.OrdinalIgnoreCase))
                {
                    version=ReadPeVersion(stream);
                    if(version!=null)result.Add(new(family,version,"PE file version (not loaded runtime)"));
                    else if(family=="XAudio2")result.Add(new(family,"2."+name[8],"DLL name (API generation only)"));
                }
                else
                {
                    var suffix=Regex.Match(name,@"\.so\.([0-9]{1,4}(?:\.[0-9]{1,4}){1,3})\z",RegexOptions.CultureInvariant);
                    if(suffix.Success)result.Add(new(family,suffix.Groups[1].Value,"library suffix (not loaded runtime)"));
                }
            }
            catch(Exception e)when(e is IOException or UnauthorizedAccessException or InvalidDataException or BadImageFormatException or ArgumentOutOfRangeException){}
            if(result.Count>=15)break;
        }
        // Some packaged UE games include their exact engine build descriptor.
        // Read only the known metadata file inside the game installation.
        const string build="Engine/Build/Build.version";
        try
        {
            string path=Path.Combine(root,build);
            if(File.Exists(path))
            {
                using var stream=Files.OpenScopedRead(root,path);
                if(stream.Length is >=2 and <=16384)
                {
                    byte[] bytes=new byte[(int)stream.Length];stream.ReadExactly(bytes);
                    using var doc=JsonDocument.Parse(bytes);var json=doc.RootElement;
                    int v(string key)=>json.TryGetProperty(key,out var x)&&x.TryGetInt32(out var n)&&n is >=0 and <=10000?n:-1;
                    int a=v("MajorVersion"),b=v("MinorVersion"),c=v("PatchVersion");
                    if(a>0&&b>=0&&c>=0)result.Add(new("Unreal engine",$"{a}.{b}.{c}","Engine Build.version declaration"));
                }
            }
        }
        catch(Exception e)when(e is IOException or InvalidDataException or UnauthorizedAccessException or JsonException or InvalidOperationException){}
        return result.Distinct().ToArray();
    }

    // Parse only the PE VERSION resource of the already scoped open stream.
    // No executing DLLs, searching process memory, reading arbitrary strings,
    // or opening the path a second time via FileVersionInfo. Bounds prevent
    // an untrusted malformed resource from causing huge reads or recursion.
    public static string? ReadPeVersion(Stream stream)
    {
        try
        {
            using var pe=new PEReader(stream,PEStreamOptions.LeaveOpen);
            var dir=pe.PEHeaders.PEHeader?.ResourceTableDirectory;
            if(dir is not {RelativeVirtualAddress:>0,Size:>=16})return null;
            byte[]? ReadRva(int rva,int count)
            {
                if(count<1||count>262144)return null;
                foreach(var section in pe.PEHeaders.SectionHeaders)
                {
                    long delta=(long)rva-section.VirtualAddress,offset=(long)section.PointerToRawData+delta;
                    if(delta<0||delta+count>section.SizeOfRawData||offset<0||offset+count>stream.Length)continue;
                    var data=new byte[count];stream.Position=offset;stream.ReadExactly(data);return data;
                }
                return null;
            }
            int size=Math.Min(dir.Value.Size,262144);
            if(ReadRva(dir.Value.RelativeVirtualAddress,size) is not { } table)return null;
            int Entry(int offset,int? id,bool directory)
            {
                if(offset<0||offset>table.Length-16)return -1;
                int count=BinaryPrimitives.ReadUInt16LittleEndian(table.AsSpan(offset+12))+BinaryPrimitives.ReadUInt16LittleEndian(table.AsSpan(offset+14));
                if(count>256||count>(table.Length-offset-16)/8)return -1;
                for(int n=0;n<count;n++)
                {
                    int at=offset+16+n*8;uint key=BinaryPrimitives.ReadUInt32LittleEndian(table.AsSpan(at));uint next=BinaryPrimitives.ReadUInt32LittleEndian(table.AsSpan(at+4));
                    if(id is int expected&&key!=(uint)expected)continue;
                    if(((next&0x80000000)!=0)!=directory)continue;
                    int index=(int)(next&0x7fffffff);if(index<=table.Length-16)return index;
                }
                return -1;
            }
            int type=Entry(0,16,true),name=Entry(type,null,true),data=Entry(name,null,false);
            if(data<0)return null;
            int rva=BinaryPrimitives.ReadInt32LittleEndian(table.AsSpan(data)),len=BinaryPrimitives.ReadInt32LittleEndian(table.AsSpan(data+4));
            if(rva<=0||len is <64 or >65536)return null;
            if(ReadRva(rva,len) is not { } content)return null;
            var bytes=content.AsSpan();
            int record=BinaryPrimitives.ReadUInt16LittleEndian(bytes),value=BinaryPrimitives.ReadUInt16LittleEndian(bytes[2..]);
            if(record>len||record<64||value<52||!bytes.Slice(6,32).SequenceEqual(Encoding.Unicode.GetBytes("VS_VERSION_INFO\0")))return null;
            const int start=40; // (6 + 32 UTF16 bytes) aligned to DWORD
            if(start+52>record||BinaryPrimitives.ReadUInt32LittleEndian(bytes[start..])!=0xFEEF04BD)return null;
            uint hi=BinaryPrimitives.ReadUInt32LittleEndian(bytes[(start+8)..]),lo=BinaryPrimitives.ReadUInt32LittleEndian(bytes[(start+12)..]);
            return $"{hi>>16}.{hi&65535}.{lo>>16}.{lo&65535}";
        }
        catch(Exception e)when(e is IOException or BadImageFormatException or InvalidOperationException or ArgumentOutOfRangeException or OverflowException){return null;}
    }
}
