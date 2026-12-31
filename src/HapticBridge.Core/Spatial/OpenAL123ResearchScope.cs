using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Globalization;

namespace HapticBridge.Core.Spatial;

// Isolated research build only: exact observed legacy game+library bytes and
// a verified private one-use host scope. This token cannot grant a production
// RuntimeSourceIdentity match or playback ownership. It may support only the
// explicitly scoped isolated offline native research profiler.
internal sealed class OpenAL123ResearchScope
{
    internal const string GameSha="130BB1BD6E66E6FFC6A1CB13C2ACFF635C56663F7727468F805AC16759CE147C";
    internal const string HistoricalBuggyLibrarySha="BC726D54B89BC2B85970F0371B5EBAD9D2FF7F3F7523631B8DE9714D0CFD28E9";
    // Exact corrected research-only binary after independent controlled ABI,
    // privacy, listening parity and reopen tests. Actual gameplay not qualified.
    internal const string LibrarySha="2B5BF22F16F9412CC936E7F0D1BB76051A256DBAE13229AA9B781C0B0587859D";
    // Apphost alone may be byte-identical across managed builds. The
    // release-specific audio/game assemblies used by the actual title are
    // pinned as additional research-only evidence; the host checks full
    // immutable game/content inventories separately.
    private static readonly (string File,string Sha)[] ManagedPins=[
        ("OpenRA.dll","46CFC683757BA6FD1963B407B3302A0F9417FB6B44BFE7BE1024008DEA49EDF7"),
        ("OpenRA.Game.dll","A5E387DAC3ABE182C78CF02615362FDA9D4E05429D3C76FEE1D38988BB027FD0"),
        ("OpenRA.Mods.Common.dll","75807E2E91F163632E562069AC98B5C15CAE4C7B6C893F0D43FE0D5BEE7D1B52"),
        ("OpenRA.Mods.Cnc.dll","A717E9F77518A7C716C27E9A10772B02E7F85E16C4560BFD5738BBB277191570"),
        ("OpenRA.Platforms.Default.dll","F096902D85F9006BC97400A311FAD0F3CB1C192A2CB4C433D88C3732EF298B9C")];
    private readonly Game registered;
    private readonly string library, grantSha, session;
    private readonly long captureUntil, retainUntil;
    internal string DirectoryPath { get; }
    internal string FeedPath=>Path.Combine(DirectoryPath,"ordinary-feed.jsonl");
    private string RunRoot=>Path.GetDirectoryName(DirectoryPath)!;
    internal void RequireCollectorPath(string receipt)
    {
        PlainPrivate(RunRoot);
        if(Path.GetFullPath(receipt)!=Path.Combine(RunRoot,"collector.json"))throw new InvalidDataException("Legacy collector receipt outside private run");
    }
    internal void RequireOutputPaths(string profileRoot,string report,string receipt)
    {
        RequireCollectorPath(receipt);PlainPrivate(profileRoot);
        if(Path.GetFullPath(profileRoot)!=Path.Combine(RunRoot,"profile")||Path.GetFullPath(report)!=Path.Combine(RunRoot,"decoder.json"))
            throw new InvalidDataException("Legacy collector output outside private run");
    }
    internal void RequireCachePath(string path)
    {
        var profileRoot=Path.Combine(RunRoot,"profile");PlainPrivate(profileRoot);
        if(Path.GetFullPath(path)!=Path.Combine(profileRoot,"cache"))throw new InvalidDataException("Legacy observation cache outside private run");
    }
    internal void RequireOfflineProfileRoot(string profileRoot,Game game,RuntimeSourceIdentity runtime)
    {
        RequireCurrent(game,runtime,FeedPath);PlainPrivate(profileRoot);
        if(runtime.AdapterFingerprint==HistoricalBuggyLibrarySha)throw new InvalidDataException("Historical legacy capture pin is not qualified for offline profiling");
        if(Path.GetFullPath(profileRoot)!=Path.Combine(RunRoot,"profile")||SettledNormalExitCount() is not >0)
            throw new InvalidDataException("Legacy offline profiling requires exact private root and settled normal exit");
        using var marker=JsonDocument.Parse(Read(profileRoot,"liquid-research-root.json",4096));var m=marker.RootElement;
        if(!m.EnumerateObject().Select(p=>p.Name).Order().SequenceEqual(new[]{"Version","GameId","Build","AdapterFingerprint"}.Order())||
            m.GetProperty("Version").GetInt32()!=1||Text(m,"GameId")!=game.Id||Text(m,"Build")!=game.Build||Text(m,"AdapterFingerprint")!=runtime.AdapterFingerprint)
            throw new InvalidDataException("Legacy offline research profile marker scope mismatch");
    }
    internal void RequireProfilerPaths(string profileRoot,string staging,string report,Game game,RuntimeSourceIdentity runtime)
    {
        RequireOfflineProfileRoot(profileRoot,game,runtime);PlainPrivate(staging);
        if(Path.GetFullPath(staging)!=Path.Combine(RunRoot,"model-staging")||Path.GetFullPath(report)!=Path.Combine(DirectoryPath,"liquid-profiler-result.json"))
            throw new InvalidDataException("Legacy offline profiler staging/report outside private run");
    }
    internal RuntimeSourceIdentity Runtime { get; }
    private OpenAL123ResearchScope(Game game,string library,string directory,string grantSha,Host host)
    {
        registered=game;this.library=library;DirectoryPath=directory;this.grantSha=grantSha;
        session=host.Session;captureUntil=host.CaptureUntil;retainUntil=host.RetainUntil;
        Runtime=new(EventAdapter.OpenAL,game.Build,"OpenAL Soft 1.23.1 (research-only)","ELF x64",LibrarySha);
    }
    private sealed record Host(string Session,long CaptureUntil,long RetainUntil);
    private static bool Hex(string? s,int n)=>s is not null&&s.Length==n&&s.All(char.IsAsciiHexDigit);
    private static string Hash(byte[] b)=>Convert.ToHexString(SHA256.HashData(b));
    private static string Text(JsonElement e,string key)=>e.GetProperty(key).GetString()??throw new InvalidDataException("Missing private scope field");
    private static long TimeNow()=>DateTimeOffset.UtcNow.ToUnixTimeSeconds();
    private static void PlainPrivate(string p)
    {
        Files.PlainDirectory(p);
        if(!OperatingSystem.IsLinux()||File.GetUnixFileMode(p)!=(UnixFileMode.UserRead|UnixFileMode.UserWrite|UnixFileMode.UserExecute))
            throw new IOException("Exact owner-private legacy research directory required");
    }
    private static byte[] Read(string dir,string leaf,int max)
    {
        if(!OperatingSystem.IsLinux())throw new PlatformNotSupportedException("Linux legacy research only");
        if(Path.GetFileName(leaf)!=leaf)throw new InvalidDataException("Invalid private scope leaf");
        var path=Path.Combine(dir,leaf);
        if(File.GetUnixFileMode(path)!=(UnixFileMode.UserRead|UnixFileMode.UserWrite))throw new IOException("Exact owner-private legacy research file required");
        using var f=Files.OpenScopedRead(dir,path);
        if(f.Length<=0||f.Length>max)throw new InvalidDataException("Private scope file bound");
        byte[] bytes=new byte[(int)f.Length];f.ReadExactly(bytes);if(f.ReadByte()!=-1)throw new InvalidDataException("Private scope file changed");return bytes;
    }
    private static void VerifyBinary(Game game,string library)
    {
        if(!OperatingSystem.IsLinux()||game.Folder==null||game.ExecutablePath==null||!game.Id.StartsWith("local-",StringComparison.Ordinal)||
            Path.GetFullPath(library)!=Path.Combine(game.Folder,"soft_oal.so"))throw new InvalidDataException("Exact private app-local library required");
        game.RequireCurrentBuild();
        using var exe=Files.OpenScopedRead(game.Folder,game.ExecutablePath);
        using var dll=Files.OpenScopedRead(game.Folder,library);
        if(RuntimeAdapterDiscovery.InspectBinary(exe).Architecture!="ELF x64"||RuntimeAdapterDiscovery.InspectBinary(dll).Architecture!="ELF x64")
            throw new InvalidDataException("Exact ELF x64 legacy scope required");
        exe.Position=0;dll.Position=0;
        if(Convert.ToHexString(SHA256.HashData(exe))!=GameSha||Convert.ToHexString(SHA256.HashData(dll))!=LibrarySha)
            throw new InvalidDataException("Legacy research ELF/runtime bytes changed");
        foreach(var pin in ManagedPins)
        {
            using var module=Files.OpenScopedRead(game.Folder,Path.Combine(game.Folder,pin.File));
            if(module.Length is <1024 or >32_000_000||Convert.ToHexString(SHA256.HashData(module))!=pin.Sha)
                throw new InvalidDataException("Legacy research managed release bytes changed");
        }
    }
    private static Host VerifyHost(Game game,string library,string dir,string expectedGrant)
    {
        PlainPrivate(dir);var runRoot=Path.GetDirectoryName(dir)??throw new InvalidDataException("Missing private run root");PlainPrivate(runRoot);
        if(game.Folder==null||game.ExecutablePath==null||!game.ExecutablePath.StartsWith(runRoot+Path.DirectorySeparatorChar,StringComparison.Ordinal)||
            File.Exists(Path.Combine(dir,"revoke"))||Directory.Exists(Path.Combine(dir,"revoke"))||new FileInfo(Path.Combine(dir,"revoke")).LinkTarget!=null||
            Encoding.ASCII.GetString(Read(dir,"private-capture-owned",128))!="HB private OpenAL research scope v1\n")
            throw new InvalidDataException("Legacy raw scope missing or revoked");
        byte[] grant=Read(dir,"grant.txt",4096);
        if(!Hex(expectedGrant,64)||!Hash(grant).Equals(expectedGrant,StringComparison.OrdinalIgnoreCase))throw new InvalidDataException("Legacy raw grant digest mismatch");
        using var doc=JsonDocument.Parse(Read(dir,"host-scope.json",4096));var h=doc.RootElement;
        var fields=h.EnumerateObject().Select(x=>x.Name).ToArray();
        string[] expectedFields=["mode","session","game","build","runtime","gamePath","gameDev","gameIno","runtimePath","runtimeDev","runtimeIno","sources","captureUntil","retainUntil"];
        if(!fields.Order().SequenceEqual(expectedFields.Order())||Text(h,"mode")!="raw"||Text(h,"gamePath")!=game.ExecutablePath||Text(h,"runtimePath")!=library||
            !Text(h,"game").Equals(GameSha,StringComparison.OrdinalIgnoreCase)||!Text(h,"runtime").Equals(LibrarySha,StringComparison.OrdinalIgnoreCase)||
            !Text(h,"build").Equals(game.Build.Split('+').Last(),StringComparison.OrdinalIgnoreCase))throw new InvalidDataException("Legacy raw host scope identity mismatch");
        // The host separately proves device/inode by actual runtime mapping.
        // Recheck the opened file inode here, not just a path string/hash.
        using(var e=Files.OpenScopedRead(game.Folder,game.ExecutablePath))
        using(var l=Files.OpenScopedRead(game.Folder,library))
        {
            if(!ulong.TryParse(Files.FileIdentity(e).Split(':').Last(),NumberStyles.None,CultureInfo.InvariantCulture,out var ei)||
                !ulong.TryParse(Files.FileIdentity(l).Split(':').Last(),NumberStyles.None,CultureInfo.InvariantCulture,out var li)||
                ei!=h.GetProperty("gameIno").GetUInt64()||li!=h.GetProperty("runtimeIno").GetUInt64())throw new InvalidDataException("Legacy raw host inode changed");
        }
        string session=Text(h,"session");long capture=h.GetProperty("captureUntil").GetInt64(),retention=h.GetProperty("retainUntil").GetInt64();
        long now=TimeNow();
        if(!Hex(session,32)||!Guid.TryParseExact(session,"N",out _)||capture>=retention||retention<=now||retention-now>86400||capture-now>1800)
            throw new InvalidDataException("Legacy raw scope expired/invalid");
        var sources=h.GetProperty("sources");var list=new List<string>();var ids=new HashSet<string>(StringComparer.Ordinal);
        if(sources.ValueKind!=JsonValueKind.Array||sources.GetArrayLength() is <1 or >4)throw new InvalidDataException("Legacy raw selection bound");
        foreach(var source in sources.EnumerateArray())
        {
            string id=Text(source,"identity"),sha=Text(source,"sha256");int rate=source.GetProperty("rate").GetInt32(),ch=source.GetProperty("channels").GetInt32(),fmt=source.GetProperty("format").GetInt32();
            long frames=source.GetProperty("frames").GetInt64(),bytes=source.GetProperty("bytes").GetInt64();
            if(!source.EnumerateObject().Select(p=>p.Name).Order().SequenceEqual(new[]{"identity","sha256","rate","channels","frames","format","bytes"}.Order())||
                !Hex(id,16)||id==new string('0',16)||!ids.Add(id)||!Hex(sha,64)||rate is <8000 or >192000||ch is <1 or >2||fmt is <0 or >2||frames<=0||frames>uint.MaxValue||
                bytes!=checked(frames*ch*(1<<fmt))||bytes>16*1024*1024)throw new InvalidDataException("Legacy raw source shape mismatch");
            list.Add(FormattableString.Invariant($"{id}:{sha}:{rate}:{ch}:{frames}:{fmt}:{bytes}"));
        }
        var canon=FormattableString.Invariant($"HB_OPENAL_PCM_V1 {session} {Text(h,"game")} {Text(h,"build")} {Text(h,"runtime")} {h.GetProperty("gameDev").GetUInt64()} {h.GetProperty("gameIno").GetUInt64()} {h.GetProperty("runtimeDev").GetUInt64()} {h.GetProperty("runtimeIno").GetUInt64()} {capture} {retention} {string.Join(',',list)}\n");
        if(!grant.AsSpan().SequenceEqual(Encoding.ASCII.GetBytes(canon)))throw new InvalidDataException("Legacy raw host/grant canonical mismatch");
        return new(session,capture,retention);
    }
    internal static OpenAL123ResearchScope Open(Game game,string library,string directory,string expectedGrantSha)
    {
        library=Path.GetFullPath(library);directory=Path.GetFullPath(directory);VerifyBinary(game,library);
        var host=VerifyHost(game,library,directory,expectedGrantSha);
        return new(game,library,directory,expectedGrantSha,host);
    }
    internal void RequireCurrent(Game game,RuntimeSourceIdentity runtime,string? feed=null)
    {
        if(game!=registered||runtime!=Runtime||runtime.Matches(game)||runtime.HasPlayableProfile(game,null)||
            feed!=null&&Path.GetFullPath(feed)!=FeedPath)throw new InvalidDataException("Legacy research-only token mismatch");
        VerifyBinary(game,library);var now=VerifyHost(game,library,DirectoryPath,grantSha);
        if(now!=new Host(session,captureUntil,retainUntil))throw new InvalidDataException("Legacy raw launch scope changed");
    }
    // Off-clock lightweight guard during actual collection: recheck private
    // canonical host/grant, revocation, retention and bound file inodes. Full
    // release content is rechecked at arm, settled exit and proof publication.
    internal void RequireLiveGrant()
    {
        var now=VerifyHost(registered,library,DirectoryPath,grantSha);
        if(now!=new Host(session,captureUntil,retainUntil))throw new InvalidDataException("Legacy raw launch scope changed");
    }
    internal void RequireBeforeLaunch(Game game,RuntimeSourceIdentity runtime,string feed)
    {
        RequireCurrent(game,runtime,feed);
        if(TimeNow()>=captureUntil||File.Exists(Path.Combine(DirectoryPath,"started"))||Directory.Exists(Path.Combine(DirectoryPath,"started"))||new FileInfo(Path.Combine(DirectoryPath,"started")).LinkTarget!=null)
            throw new InvalidDataException("Legacy observation collector must arm before fresh actual launch");
    }
    // The raw writer still enforces captureUntil independently. Only the
    // observation-only collector may drain the ordinary feed while the host
    // waits for its exact normal-exit receipt. Never extend retention or the
    // caller's bounded capture window, and reject a too-late arm.
    internal DateTimeOffset CollectorSettlementDeadline(int seconds)=>
        CollectorSettlementDeadline(captureUntil,retainUntil,seconds,DateTimeOffset.UtcNow);
    internal static DateTimeOffset CollectorSettlementDeadline(long captureUntil,long retainUntil,int seconds,DateTimeOffset now)
    {
        if(seconds is <1 or >300)throw new ArgumentOutOfRangeException(nameof(seconds));
        var capture=DateTimeOffset.FromUnixTimeSeconds(captureUntil);
        var retention=DateTimeOffset.FromUnixTimeSeconds(retainUntil);
        if(capture-now<TimeSpan.FromSeconds(1)||capture-now>TimeSpan.FromSeconds(seconds)||retention<=capture)
            throw new InvalidDataException("Legacy observation collector capture window does not permit fresh arm");
        var grace=capture.AddSeconds(60);
        return grace<retention?grace:retention;
    }
    // Early-stop only for this explicit research token after the independent
    // host supervisor issues actual normal-exit/feed bytes. Final collector
    // gate still verifies every packet and exact received count.
    internal int? SettledNormalExitCount(bool allowPublishing=false)
    {
        if(!File.Exists(Path.Combine(DirectoryPath,"exit-receipt.json")))return null;
        RequireCurrent(registered,Runtime,FeedPath);
        var exitFile=new FileInfo(Path.Combine(DirectoryPath,"exit-receipt.json"));
        // Host create-new then durable-write may be observed before publication.
        // Allow only a freshly growing/incomplete receipt during off-clock watch;
        // the terminal collector/issuer path always requires full exact proof.
        if(allowPublishing&&exitFile.Length==0&&DateTime.UtcNow-exitFile.LastWriteTimeUtc<TimeSpan.FromSeconds(2))return null;
        byte[] exitBytes;
        try{exitBytes=Read(DirectoryPath,"exit-receipt.json",4096);}
        catch(EndOfStreamException)when(allowPublishing&&DateTime.UtcNow-exitFile.LastWriteTimeUtc<TimeSpan.FromSeconds(2)){return null;}
        catch(InvalidDataException error)when(allowPublishing&&error.Message=="Private scope file changed"&&DateTime.UtcNow-exitFile.LastWriteTimeUtc<TimeSpan.FromSeconds(2)){return null;}
        if(exitBytes[^1]!=(byte)'\n'&&allowPublishing&&DateTime.UtcNow-exitFile.LastWriteTimeUtc<TimeSpan.FromSeconds(2))return null;
        if(exitBytes[^1]!=(byte)'\n')throw new InvalidDataException("Incomplete legacy normal exit receipt");
        if(!long.TryParse(Encoding.ASCII.GetString(Read(DirectoryPath,"started",32)),NumberStyles.Integer,CultureInfo.InvariantCulture,out long pid))
            throw new InvalidDataException("Legacy raw normal-exit proof mismatch");
        return VerifySettledReceipt(exitBytes,Read(DirectoryPath,"ordinary-feed.jsonl",8_000_000),session,pid,Directory.Exists($"/proc/{pid}"));
    }
    // Structural helper only; the actual method above first checks exact
    // binaries, grant, private directory and actual process identity.
    internal static int VerifySettledReceipt(byte[] exitBytes,byte[] data,string expectedSession,long pid,bool stillRunning)
    {
        if(exitBytes.Length==0||exitBytes[^1]!=(byte)'\n')throw new InvalidDataException("Incomplete legacy normal exit receipt");
        using var doc=JsonDocument.Parse(exitBytes);var e=doc.RootElement;
        if(Text(e,"session")!=expectedSession||e.GetProperty("exitCode").GetInt32()!=0||pid<=0||pid!=e.GetProperty("pid").GetInt64()||stillRunning)
            throw new InvalidDataException("Legacy raw normal-exit proof mismatch");
        if(data.Length==0||data[^1]!=(byte)'\n'||!Hash(data).Equals(Text(e,"feedSha256"),StringComparison.OrdinalIgnoreCase))throw new InvalidDataException("Legacy raw settled ordinary feed changed");
        int count=data.Count(b=>b==(byte)'\n')-1;
        if(count<=0)throw new InvalidDataException("Legacy raw settled ordinary feed missing");return count;
    }
}
