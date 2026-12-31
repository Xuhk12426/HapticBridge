using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using HapticBridge.Core.Spatial;

// Explicit independent host join: normal OpenAL capture finalizer output and
// actual HapticBridge discovery collector receipt must name the exact same
// persisted ordinary feed, then match each raw's unique local wire instance
// and retained lifecycle. No hand-written semantic labels or raw copies.
internal static class OpenALResearchGrantIssuer
{
    private static string Hash(byte[] b)=>ResearchCollectorReceipt.Hash(b);
    private static bool Hex(string? h)=>h is {Length:64}&&h.All(char.IsAsciiHexDigit);
    private static bool Exact(string? a,string? b)=>Hex(a)&&Hex(b)&&a!.Equals(b,StringComparison.OrdinalIgnoreCase);
    private static string Text(JsonElement j,string k)=>j.GetProperty(k).GetString()??throw new InvalidDataException("Missing host field");
    private static string HashGame(string file,string root)
    {
        using var f=Files.OpenScopedRead(root,file);return Convert.ToHexString(SHA256.HashData(f));
    }
    internal static ResearchCollectedHistory MatchCollector(ResearchCollectorProof collector,string id,long localInstance)
    {
        var matches=collector.Histories.Where(h=>h.Id==id&&h.Provenance=="AuthorizedFeed.OpenAL"&&h.Instance==localInstance).ToArray();
        if(matches.Length!=1||matches[0].CaptureId==Guid.Empty||matches[0].SessionId==Guid.Empty||!Hex(matches[0].HistorySha256))
            throw new InvalidDataException("Raw ordinary local instance lacks one exact retained complete collector history; do not guess session");
        return matches[0];
    }
    public static string Issue(Game game,RuntimeSourceIdentity runtime,string directory,string expectedIntegritySha,string expectedOriginalGrantSha,string collectorPath,string expectedCollectorSha,OpenAL123ResearchScope? legacy=null)
    {
        game.RequireCurrentBuild();ResearchCollectorReceipt.RequirePrivateDirectory(directory);
        if(legacy!=null)
        {
            if(Path.GetFullPath(directory)!=legacy.DirectoryPath)throw new InvalidDataException("Legacy research scope output mismatch");
            legacy.RequireCurrent(game,runtime,Path.Combine(directory,"ordinary-feed.jsonl"));legacy.RequireCollectorPath(collectorPath);
        }
        if(runtime.Adapter!=EventAdapter.OpenAL||legacy==null&&!runtime.Matches(game)||game.ExecutablePath==null||game.Folder==null||
            File.Exists(Path.Combine(directory,"revoke"))||File.Exists(Path.Combine(directory,"liquid-research-grant.json")))throw new InvalidDataException("Fresh active actual capture scope required");
        byte[] Read(string name,int max)=>ResearchCollectorReceipt.ReadPrivate(Path.Combine(directory,name),max);
        if(Encoding.ASCII.GetString(Read("private-capture-owned",128))!="HB private OpenAL research scope v1\n")throw new InvalidDataException("Not an actual owned OpenAL capture");
        byte[] sourceIntegrity=Read("capture-integrity.json",1024*1024),collectorBytes=ResearchCollectorReceipt.ReadPrivate(collectorPath,1024*1024);
        if(!Exact(Hash(sourceIntegrity),expectedIntegritySha)||!Exact(Hash(collectorBytes),expectedCollectorSha))
            throw new InvalidDataException("Independently verified capture/collector receipt hashes do not match");
        var collector=JsonSerializer.Deserialize<ResearchCollectorProof>(collectorBytes)??throw new InvalidDataException("Invalid actual collector receipt");
        if(legacy!=null&&legacy.SettledNormalExitCount()!=collector.Received)throw new InvalidDataException("Legacy issuer settled feed/collector count mismatch");
        using var src=JsonDocument.Parse(sourceIntegrity);var r=src.RootElement;
        long expiry=checked(r.GetProperty("retainUntil").GetInt64()*1000);
        long now=DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
        // Never extend original producer retention scope; cap derived grant
        // consumption to one hour and require the independent watcher.
        long grantExpiry=Math.Min(expiry,now+3600000);
        string originalGrant=Hash(Read("grant.txt",8192));
        if(!Exact(originalGrant,expectedOriginalGrantSha))throw new InvalidDataException("Original independently authorized grant SHA changed");
        using var exitDoc=JsonDocument.Parse(Read("exit-receipt.json",65536));var exit=exitDoc.RootElement;
        if(exit.GetProperty("exitCode").GetInt32()!=0||Text(exit,"session")!=Text(r,"session")||!Exact(Text(exit,"feedSha256"),Text(r,"ordinaryFeedSha256")))
            throw new InvalidDataException("Normal supervised actual exit proof missing or changed");
        string gameSha=HashGame(game.ExecutablePath,game.Folder),buildSha=game.Build.Split('+').Last();
        if(grantExpiry<=now||collector.Version!=1||collector.GameId!=game.Id||collector.Build!=game.Build||
            collector.AdapterFingerprint!=runtime.AdapterFingerprint||!Exact(collector.FeedSha256,Text(r,"ordinaryFeedSha256"))||
            !Exact(collector.FeedSha256,Hash(Read("ordinary-feed.jsonl",32*1024*1024)))||
            !Exact(Text(r,"mappingSha256"),Hash(Read("ordinary-mapping.json",4_000_000)))||
            !Exact(Text(r,"completionSha256"),Hash(Read("complete.json",65536)))||
            collector.Received<=0||collector.Histories is not {Length:>0 and <=128})
            throw new InvalidDataException("Actual ordinary feed and settled collector evidence do not match");
        string session=Text(r,"session");if(!Guid.TryParseExact(session,"N",out _))throw new InvalidDataException("Invalid actual raw launch scope");
        var entries=r.GetProperty("entries");if(entries.ValueKind!=JsonValueKind.Array||entries.GetArrayLength() is <1 or >8)throw new InvalidDataException("Actual capture inventory bound");
        var proofs=new List<ResearchCaptureProof>();var waves=new List<byte[]>();var seen=new HashSet<Guid>();
        foreach(var entry in entries.EnumerateArray())
        {
            var m=entry.GetProperty("metadata");string file=Text(entry,"file"),identity=Text(m,"identity");
            if(!Regex.IsMatch(file,@"\Awindow-0[0-7]\.f32le\z")||!Regex.IsMatch(identity,@"\A[0-9a-f]{16}\z")||
                Text(m,"session")!=session||!Exact(Text(m,"game"),gameSha)||!Exact(Text(m,"build"),buildSha)||!Exact(Text(m,"runtime"),runtime.AdapterFingerprint)||
                Text(m,"encoding")!="float32-le-interleaved"||m.GetProperty("observationDrop").GetBoolean()||
                !Exact(Text(entry,"metadataSha256"),Hash(Read(Path.ChangeExtension(file,"json"),4096))))
                throw new InvalidDataException("Actual raw source scope or metadata changed");
            long instance=entry.GetProperty("ordinaryLocalInstance").GetInt64();
            string id="openal.buffer."+identity;
            var h=MatchCollector(collector,id,instance);
            if(!seen.Add(h.CaptureId))throw new InvalidDataException("Duplicate actual collector capture join");
            byte[] raw=Read(file,48*1024*1024);
            if(!Exact(Hash(raw),Text(entry,"sha256")))throw new InvalidDataException("Actual original bytes changed after independent verification");
            string label=Guid.NewGuid().ToString("N");
            var proof=new ResearchCaptureProof(1,"actual-runtime",game.Id,game.Build,runtime.AdapterFingerprint,id,h.Provenance,h.CaptureId,h.SessionId,h.Instance,h.Generation,
                h.HistorySha256,expiry,"liquid-join.json","",file,Hash(raw),0,m.GetProperty("captureRate").GetInt32(),m.GetProperty("channels").GetInt32(),
                m.GetProperty("frames").GetInt32(),"f32le",label+".wav","","hb-semantic-sinc-v1",Text(entry,"windowKind"),
                m.GetProperty("sourceRate").GetInt32(),m.GetProperty("sourceLength").GetInt64(),m.GetProperty("startPosition").GetInt64(),
                session,m.GetProperty("instance").GetInt64(),Text(entry,"sourceSha256"));
            byte[] wave=ResearchSemanticWave.Convert(raw,proof);
            proofs.Add(proof with {WaveSha256=Hash(wave)});waves.Add(wave);
        }
        byte[] normalized=JsonSerializer.SerializeToUtf8Bytes(new{schema="HB-VERIFIED-CAPTURE-HISTORY-JOIN-1",game=game.Id,build=game.Build,fingerprint=runtime.AdapterFingerprint,
            sourceIntegritySha256=Hash(sourceIntegrity),collectorProofSha256=Hash(collectorBytes),entries=proofs.Select(p=>new{captureId=p.CaptureId,session=p.SessionId,
                instance=p.Instance,generation=p.Generation,id=p.Id,provenance=p.Provenance,historySha256=p.HistorySha256,completePositiveLifecycle=true,
                originalSha256=p.RawSha256,semanticSha256=p.WaveSha256,nativeOffset=p.NativeOffset,nativeRate=p.NativeRate,nativeChannels=p.NativeChannels,
                nativeFrames=p.NativeFrames,nativeEncoding=p.NativeEncoding,windowKind=p.WindowKind,sourceRate=p.SourceRate,sourceLength=p.SourceLength,
                startPosition=p.StartPosition,producerSession=p.ProducerSession,producerInstance=p.ProducerInstance,sourceSha256=p.SourceSha256})});
        var written=new List<string>();var permitted=new List<ResearchWave>();
        void Write(string name,byte[] data){ResearchCollectorReceipt.WritePrivate(Path.Combine(directory,name),data);written.Add(name);}
        try
        {
            Write("liquid-collector.json",collectorBytes);Write("liquid-join.json",normalized);
            for(int i=0;i<proofs.Count;i++)
            {
                var proof=proofs[i] with {HostReportSha256=Hash(normalized)};string proofName=Path.GetFileNameWithoutExtension(proof.WaveFile)+".proof.json";
                var proofBytes=JsonSerializer.SerializeToUtf8Bytes(proof);Write(proof.WaveFile,waves[i]);Write(proofName,proofBytes);
                permitted.Add(new(proof.Id,proof.Provenance,proof.CaptureId,proof.SessionId,proof.Instance,proof.Generation,proof.WaveFile,proof.WaveSha256,Hash(proofBytes),proofName));
            }
            void CheckOriginalGrant()
            {
                game.RequireCurrentBuild();legacy?.RequireCurrent(game,runtime,Path.Combine(directory,"ordinary-feed.jsonl"));
                if(grantExpiry<=DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()||File.Exists(Path.Combine(directory,"revoke"))||originalGrant!=Hash(Read("grant.txt",8192))||
                    Hash(sourceIntegrity)!=Hash(Read("capture-integrity.json",1024*1024)))throw new InvalidDataException("Original capture grant changed during semantic conversion publication");
            }
            var data=JsonSerializer.SerializeToUtf8Bytes(new ResearchAudioGrant(game.Id,game.Build,runtime.AdapterFingerprint,grantExpiry,permitted.ToArray(),originalGrant));
            ResearchCollectorReceipt.WritePrivateChecked(Path.Combine(directory,"liquid-research-grant.json"),data,CheckOriginalGrant);
            return Hash(data);
        }
        catch{foreach(string name in written)File.Delete(Path.Combine(directory,name));throw;}
    }
}
