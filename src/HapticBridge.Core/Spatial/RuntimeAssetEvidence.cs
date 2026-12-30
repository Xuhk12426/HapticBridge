using System.Buffers.Binary;

namespace HapticBridge.Core.Spatial;

/// <summary>Offline, bounded content-reference lookup for the exact OpenAL
/// runtime adapter. A matching buffer fingerprint is an advisory asset name,
/// not an authored classification; no PCM is saved or sent to the model.</summary>
public static class RuntimeAssetEvidence
{
    public static IReadOnlyDictionary<string,string> FindOpenAlWavReferences(Game game,IEnumerable<string> sourceIds,CancellationToken stop=default)
    {
        var result=new Dictionary<string,string>(StringComparer.Ordinal);
        var ambiguous=new HashSet<string>(StringComparer.Ordinal);
        var requested=sourceIds.Where(s=>s.StartsWith("openal.buffer.",StringComparison.Ordinal)).Take(128).ToHashSet(StringComparer.Ordinal);
        if(game.Folder==null||requested.Count==0)return result;
        const long maximumBytes=64*1024*1024;
        long consumed=0;
        try{
            var root=Files.PlainDirectory(game.Folder);
            var options=new EnumerationOptions{RecurseSubdirectories=true,MaxRecursionDepth=4,AttributesToSkip=FileAttributes.ReparsePoint,IgnoreInaccessible=true};
            foreach(var path in Directory.EnumerateFiles(root,"*",options).Take(3000).Where(p=>Path.GetExtension(p).Equals(".wav",StringComparison.OrdinalIgnoreCase)).Take(128)){
                stop.ThrowIfCancellationRequested();
                try{
                    using var f=Files.OpenScopedRead(root,path);
                    if(f.Length is <44 or >8*1024*1024||f.Length>maximumBytes-consumed)continue;
                    consumed+=f.Length;
                    var bytes=new byte[(int)f.Length];f.ReadExactly(bytes);
                    var id=FingerprintWave(bytes);
                    if(id==null||!requested.Contains(id)||ambiguous.Contains(id))continue;
                    string name=Path.GetFileName(path);
                    if(!new EventDiscoveryMetadata(name,null,null,null).Check())continue;
                    if(result.TryGetValue(id,out var previous)&&!String.Equals(previous,name,StringComparison.OrdinalIgnoreCase)){
                        result.Remove(id);ambiguous.Add(id);
                    }else result[id]=name;
                }catch(Exception e) when(e is IOException or UnauthorizedAccessException or InvalidDataException){}
            }
        }catch(Exception e) when(e is IOException or UnauthorizedAccessException or InvalidDataException){}
        return result;
    }

    public static string? FingerprintWave(ReadOnlySpan<byte> wave)
    {
        if(wave.Length<44||!wave[..4].SequenceEqual("RIFF"u8)||!wave.Slice(8,4).SequenceEqual("WAVE"u8))return null;
        if(BinaryPrimitives.ReadUInt32LittleEndian(wave[4..])!=wave.Length-8)return null;
        int rate=0,channels=0,bits=0;
        ReadOnlySpan<byte> data=default;
        for(int p=12;p<=wave.Length-8;){
            var tag=wave.Slice(p,4);uint n=BinaryPrimitives.ReadUInt32LittleEndian(wave[(p+4)..]);p+=8;
            if(n>(uint)(wave.Length-p))return null;
            var chunk=wave.Slice(p,(int)n);
            if(tag.SequenceEqual("fmt "u8)){
                if(rate!=0||n<16||BinaryPrimitives.ReadUInt16LittleEndian(chunk)!=1)return null;
                channels=BinaryPrimitives.ReadUInt16LittleEndian(chunk[2..]);rate=BinaryPrimitives.ReadInt32LittleEndian(chunk[4..]);
                bits=BinaryPrimitives.ReadUInt16LittleEndian(chunk[14..]);
                if(channels is <1 or >2||rate is <8000 or >192000||bits is not(8 or 16)||
                    BinaryPrimitives.ReadUInt16LittleEndian(chunk[12..])!=channels*bits/8)return null;
            }else if(tag.SequenceEqual("data"u8)){
                if(!data.IsEmpty||n==0)return null;data=chunk;
            }
            long next=(long)p+n+(n&1);if(next>wave.Length)return null;p=(int)next;
        }
        if(rate==0||data.IsEmpty)return null;
        int width=bits/8*channels;if(data.Length%width!=0)return null;
        ulong h=14695981039346656037UL;
        void Add(byte b){h=unchecked((h^b)*1099511628211UL);}
        void Number(ulong n){for(int i=0;i<8;i++){Add((byte)n);n>>=8;}}
        Number((ulong)rate);Number((ulong)channels);Number((ulong)(data.Length/width));
        Number(bits==8?0UL:1UL);Number((ulong)data.Length);
        const int limit=65536;
        if(data.Length<=limit){foreach(byte b in data)Add(b);}
        else for(int i=0;i<limit;i++)Add(data[(int)((long)i*(data.Length-1)/(limit-1))]);
        return $"openal.buffer.{h:x16}";
    }
}
