using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using HapticBridge.Core.Spatial;

internal sealed record ResearchCollectedHistory(Guid CaptureId,Guid SessionId,long Instance,long Generation,string Id,string Provenance,string HistorySha256);
internal sealed record ResearchRootMarker(int Version,string GameId,string Build,string AdapterFingerprint);
internal sealed record ResearchCollectorProof(int Version,string GameId,string Build,string AdapterFingerprint,string FeedSha256,ResearchCollectedHistory[] Histories,int Received=0);
internal static class ResearchCollectorReceipt
{
    internal static void RequirePrivateDirectory(string root)
    {
        Files.PlainDirectory(root);
        if(!OperatingSystem.IsLinux()||(File.GetUnixFileMode(root)&(UnixFileMode.GroupRead|UnixFileMode.GroupWrite|UnixFileMode.GroupExecute|
            UnixFileMode.OtherRead|UnixFileMode.OtherWrite|UnixFileMode.OtherExecute))!=0)throw new IOException("Explicit private Linux research directory required");
    }
    internal static byte[] ReadPrivate(string path,int maximum)
    {
        if(!OperatingSystem.IsLinux())throw new PlatformNotSupportedException("Linux research only");
        path=Path.GetFullPath(path);var parent=Path.GetDirectoryName(path)!;RequirePrivateDirectory(parent);
        if((File.GetUnixFileMode(path)&(UnixFileMode.GroupRead|UnixFileMode.GroupWrite|UnixFileMode.GroupExecute|
            UnixFileMode.OtherRead|UnixFileMode.OtherWrite|UnixFileMode.OtherExecute))!=0)throw new IOException("Private research file required");
        using var f=Files.OpenScopedRead(parent,path);if(f.Length<=0||f.Length>maximum)throw new InvalidDataException("Private research file bound");
        byte[] b=new byte[(int)f.Length];f.ReadExactly(b);if(f.ReadByte()!=-1)throw new IOException("Private research file changed");return b;
    }
    internal static void WritePrivate(string path,byte[] data)=>WritePrivateChecked(path,data,()=>{});
    // Check both sides of CreateNew+durable write. If expiry/revocation
    // occurred during the write, unlink only this call's new file.
    internal static void WritePrivateChecked(string path,byte[] data,Action verify)
    {
        if(!OperatingSystem.IsLinux())throw new PlatformNotSupportedException("Linux research only");
        RequirePrivateDirectory(Path.GetDirectoryName(Path.GetFullPath(path))!);
        bool created=false,accepted=false;
        try
        {
            verify();
            using(var f=new FileStream(path,new FileStreamOptions{Mode=FileMode.CreateNew,Access=FileAccess.Write,UnixCreateMode=UnixFileMode.UserRead|UnixFileMode.UserWrite}))
            {created=true;f.Write(data);f.Flush(true);}
            verify();accepted=true;
        }
        finally{if(created&&!accepted)File.Delete(path);}
    }
    internal static void CreateResearchRootMarker(string root,Game game,RuntimeSourceIdentity runtime,Action? verify=null)
    {
        RequirePrivateDirectory(root);
        WritePrivateChecked(Path.Combine(root,"liquid-research-root.json"),JsonSerializer.SerializeToUtf8Bytes(new ResearchRootMarker(1,game.Id,game.Build,runtime.AdapterFingerprint)),verify??(()=>{}));
    }
    internal static void RequireResearchRootMarker(string root,Game game,RuntimeSourceIdentity runtime)
    {
        var marker=JsonSerializer.Deserialize<ResearchRootMarker>(ReadPrivate(Path.Combine(root,"liquid-research-root.json"),4096));
        if(marker!=new ResearchRootMarker(1,game.Id,game.Build,runtime.AdapterFingerprint))throw new InvalidDataException("Not the independently established private research profile root");
    }
    internal static string Hash(byte[] b)=>Convert.ToHexString(SHA256.HashData(b));
    internal static string HistoryHash(EffectHistory h)=>Hash(JsonSerializer.SerializeToUtf8Bytes(h,SpatialProfile.Options));
    internal static void VerifyCompleteFeed(byte[] feedBytes,int received)
    {
        string wire=new UTF8Encoding(false,true).GetString(feedBytes);
        if(!wire.EndsWith('\n'))throw new InvalidDataException("Incomplete ordinary feed");
        var rows=wire.Split('\n');if(rows[0]!="{\"HapticBridgeEpoch\":1}"||rows.Length-2!=received||received<=0)
            throw new InvalidDataException("Collector did not consume the exact complete ordinary feed");
        long sequence=0;
        foreach(var line in rows.Skip(1).SkipLast(1))
            if(!AuthorizedEventFeed.TryDecodePacket(line,EventAdapter.OpenAL,0,out var decoded,out var seq)||seq!=++sequence||decoded.Category!=Sound.Unknown)
                throw new InvalidDataException("Invalid ordinary source packet");
    }
    internal static async Task Create(Game game,RuntimeSourceIdentity runtime,string feed,string profileRoot,string output,int received,OpenAL123ResearchScope? legacy=null)
    {
        game.RequireCurrentBuild();RequirePrivateDirectory(profileRoot);legacy?.RequireCurrent(game,runtime,feed);legacy?.RequireCollectorPath(output);
        var feedBytes=ReadPrivate(feed,32*1024*1024);string feedHash=Hash(feedBytes);
        VerifyCompleteFeed(feedBytes,received);
        await using var cache=legacy==null?new Observations(Path.Combine(profileRoot,"cache"),game,runtime:runtime):new Observations(Path.Combine(profileRoot,"cache"),game,runtime,legacy);
        var histories=cache.ReadHistories(128).Where(h=>h.Category==Sound.Unknown&&h.Complete&&DiscoveryEvidenceGate.HasPositiveSpectrum(h)&&
            !h.MetadataConflict&&h.RuntimeAdapterFingerprint==runtime.AdapterFingerprint)
            .Select(h=>new ResearchCollectedHistory(h.CaptureId,h.SessionId,h.Instance,h.Generation,h.Id,h.Provenance,HistoryHash(h))).ToArray();
        if(histories.Length==0||histories.Select(h=>h.CaptureId).Distinct().Count()!=histories.Length||
            feedHash!=Hash(ReadPrivate(feed,32*1024*1024)))throw new InvalidDataException("Empty or changed actual collector receipt");
        var bytes=JsonSerializer.SerializeToUtf8Bytes(new ResearchCollectorProof(1,game.Id,game.Build,runtime.AdapterFingerprint,feedHash,histories,received));
        if(legacy==null)WritePrivate(output,bytes);
        else WritePrivateChecked(output,bytes,()=>legacy.RequireCurrent(game,runtime,feed));
        // This receipt asserts only the actual collector session and exact
        // ordinary feed hash; the independent capture finalizer must attest
        // normal game exit, raw source mapping and durable complete inventory.
    }
}
