using System.Buffers.Binary;
using System.IO.Pipes;
using System.Text.Json;

namespace HapticBridge.Core.Spatial;

// Host-only coordination for a future, explicitly installed runtime client.
// It neither launches a game nor enables an adapter. The Windows pipe and
// installed Mono client must be qualified together before product activation.
public sealed record RuntimeLaunchProcess(int Pid,long CreationFileTimeUtc,string ExecutablePath,string Architecture);
public sealed record RuntimeLaunchReply(int Version,string RequestNonce,string FeedToken,string? SessionNonce,
    int Pid,long CreationFileTimeUtc,string Policy);

public sealed class RuntimeNextLaunchSession : IAsyncDisposable
{
    private readonly CancellationTokenSource stop;
    private readonly Action<RuntimeNextLaunchSession> release;
    private readonly TaskCompletionSource finished=new(TaskCreationOptions.RunContinuationsAsynchronously);
    private int closing;
    private readonly object controlSync=new();
    private NamedPipeServerStream? control;
    internal CancellationToken Lifetime {get;}
    public Game Game { get; }
    public RuntimeSourceIdentity Identity { get; }
    public RuntimeLaunchProcess Process { get; }
    public AuthorizedEventFeed Feed { get; }
    public string LogPath { get; }
    public RuntimeLaunchReply Reply { get; }
    public Task Follow { get; }
    internal RuntimeNextLaunchSession(Game game,RuntimeSourceIdentity identity,RuntimeLaunchProcess process,
        AuthorizedEventFeed feed,string logPath,RuntimeLaunchReply reply,CancellationTokenSource stop,Task follow,
        Action<RuntimeNextLaunchSession> release)
    {
        Game=game;Identity=identity;Process=process;Feed=feed;LogPath=logPath;Reply=reply;
        this.stop=stop;Lifetime=stop.Token;Follow=follow;this.release=release;
    }
    internal bool AttachControl(NamedPipeServerStream pipe)
    {
        lock(controlSync)
        {
            if(Volatile.Read(ref closing)!=0||control!=null)return false;
            control=pipe;return true;
        }
    }
    // A future client must keep its control connection open and stop all
    // acquisition on EOF. Do not accept any post-grant commands. Client
    // disappearance revokes the reader even if journal health persists.
    internal void MonitorControl(NamedPipeServerStream pipe)
    {
        _=Task.Run(async ()=>{
            Task<int> read;
            try{read=pipe.ReadAsync(new byte[1],Lifetime).AsTask();}
            catch(Exception error)when(error is IOException or OperationCanceledException or ObjectDisposedException)
            {read=Task.FromResult(0);}
            await Task.WhenAny(read,Follow).ConfigureAwait(false);
            try{await DisposeAsync().ConfigureAwait(false);}
            catch(Exception error)when(error is IOException or InvalidDataException or InvalidOperationException or UnauthorizedAccessException){}
            try{await read.ConfigureAwait(false);}
            catch(Exception error)when(error is IOException or OperationCanceledException or ObjectDisposedException){}
        });
    }
    public async ValueTask DisposeAsync()
    {
        if(Interlocked.Exchange(ref closing,1)!=0){await finished.Task.ConfigureAwait(false);return;}
        try
        {
            Feed.RevokeRuntimeAuthorization();
            stop.Cancel();
            lock(controlSync){control?.Dispose();control=null;}
            try{await Follow.ConfigureAwait(false);}catch(OperationCanceledException){}
        }
        finally
        {
            stop.Dispose();
            release(this);
            finished.TrySetResult();
        }
    }
}

public sealed class RuntimeNextLaunchArm : IAsyncDisposable
{
    public const string PipeName="HapticBridge.RuntimeNextLaunch.v1";
    public const string HandoffDirectory="runtime-handoff-v1";
    public const string FeedDirectory="feeds";
    private sealed record Pending(Game Game,RuntimeSourceIdentity Identity,EngineFeedPolicy Policy,SpatialProfile? Profile,
        long Expires,long EarliestCreation,CancellationTokenSource Stop,CancellationToken Cancellation);
    private readonly object sync=new();
    private readonly string root;
    private readonly Func<Game,RuntimeSourceIdentity?> verifyRuntime;
    private readonly Func<Game,int,RuntimeLaunchProcess?> verifyProcess;
    private readonly Func<long> monotonic,utcFileTime;
    private Pending? pending,verifying;
    private RuntimeNextLaunchSession? active;
    private bool closed;
    private int accepting;

    // In production the root is HapticBridge's own local-data directory.
    // An injected resolver is available only to portable tests; no client
    // path/declared identity is ever accepted by the production resolver.
    public RuntimeNextLaunchArm(string spatialRoot) : this(spatialRoot,PackagedIdentity,
        WindowsRuntimeLaunchProcess.Resolve,()=>Environment.TickCount64,()=>DateTime.UtcNow.ToFileTimeUtc()) {}
    internal RuntimeNextLaunchArm(string spatialRoot,Func<Game,RuntimeSourceIdentity?> verifyRuntime,
        Func<Game,int,RuntimeLaunchProcess?> verifyProcess,Func<long> monotonic,Func<long> utcFileTime)
    {
        if(!Path.IsPathFullyQualified(spatialRoot)||new Uri(Path.GetFullPath(spatialRoot)).IsUnc)
            throw new InvalidDataException("Runtime handoff requires a local app-owned directory.");
        root=Files.EnsureDirectory(spatialRoot);
        this.verifyRuntime=verifyRuntime;this.verifyProcess=verifyProcess;
        this.monotonic=monotonic;this.utcFileTime=utcFileTime;
    }
    private static RuntimeSourceIdentity? PackagedIdentity(Game game)
    {
        if(!OperatingSystem.IsWindows()||!UnityObserverPackageCatalog.ApprovedNextLaunchInstalled(game))return null;
        game.RequireCurrentBuild();
        return RuntimeSourceIdentity.TryDeclaredUnity(game,AuthorizedGameDescriptor.Read(game),allowNextLaunchCandidate:true);
    }

    // Only an explicit UI action may call this method. No saved configuration
    // or on-disk ticket can independently create an in-memory authorization.
    public void Arm(Game game,RuntimeSourceIdentity identity,EngineFeedPolicy policy,SpatialProfile? profile=null,
        int lifetimeMilliseconds=60_000)
    {
        if(lifetimeMilliseconds is <1000 or >60_000||policy is not (EngineFeedPolicy.ObserveOnly or EngineFeedPolicy.PartialIsolated)||
            game.Id.StartsWith("local-",StringComparison.Ordinal)==false||game.ExecutablePath==null||game.Folder==null||
            !identity.Matches(game)||identity.Adapter!=EventAdapter.Generic||identity.Architecture!="Windows x64")
            throw new InvalidDataException("An exact registered Windows Unity Mono package is required.");
        if(policy==EngineFeedPolicy.PartialIsolated&&!identity.HasPlayableProfile(game,profile))
            throw new InvalidDataException("Partial rendering requires a compatible validated playable profile.");
        var actual=verifyRuntime(game);
        if(actual!=identity)throw new InvalidDataException("Installed runtime identity changed or is not approved.");
        using(var image=Files.OpenScopedRead(game.Folder,game.ExecutablePath,FileShare.ReadWrite|FileShare.Delete)){}
        lock(sync)
        {
            ObjectDisposedException.ThrowIf(closed,this);
            if(active!=null||pending is {} prior&&prior.Expires>=monotonic())
                throw new InvalidOperationException("A runtime launch authorization or session already exists.");
            if(pending is {} expired){expired.Stop.Cancel();expired.Stop.Dispose();}
            var stop=new CancellationTokenSource();
            pending=new(game,identity,policy,profile,monotonic()+lifetimeMilliseconds,utcFileTime(),stop,stop.Token);
        }
    }

    internal static bool Token(string? value)=>value is {Length:32}&&value.All(c=>c is >= '0' and <= '9' or >= 'a' and <= 'f');
    internal bool InstalledIdentityMatches(Game game,RuntimeSourceIdentity identity)
    {
        try{return verifyRuntime(game)==identity;}
        catch(Exception error)when(error is IOException or UnauthorizedAccessException or InvalidDataException or ArgumentException or InvalidOperationException or System.ComponentModel.Win32Exception){return false;}
    }
    private static bool SameProcess(RuntimeLaunchProcess? information,Pending expected,int kernelPid)
    {
        return information is { Pid:>0,CreationFileTimeUtc:>0 }&&information.Pid==kernelPid&&
            information.CreationFileTimeUtc>=expected.EarliestCreation&&information.Architecture==expected.Identity.Architecture&&
            string.Equals(information.ExecutablePath,expected.Game.ExecutablePath,StringComparison.OrdinalIgnoreCase);
    }
    private bool Unexpired(Pending value)=>monotonic()<=value.Expires;
    private string FeedPath(string token)
    {
        if(!Token(token))throw new InvalidDataException("Invalid feed token.");
        var directory=Files.EnsureDirectory(Path.Combine(root,HandoffDirectory,FeedDirectory));
        return Path.Combine(directory,token+".jsonl");
    }

    // The PID comes from GetNamedPipeClientProcessId, never from JSON. Reserve
    // only an attempt during expensive checks; a wrong candidate cannot
    // consume an otherwise-valid arm. Once granted, it is never reissued.
    internal RuntimeNextLaunchSession? TryClaim(int kernelPid,string requestNonce,CancellationToken cancellation=default)
        => TryClaim(kernelPid,requestNonce,null,cancellation);
    private RuntimeNextLaunchSession? TryClaim(int kernelPid,string requestNonce,Pending? expected,CancellationToken cancellation)
    {
        if(kernelPid<=0||!Token(requestNonce)||cancellation.IsCancellationRequested)return null;
        Pending? selected;
        lock(sync)
        {
            if(closed||active!=null||pending==null||!Unexpired(pending)||verifying!=null||
                expected!=null&&!ReferenceEquals(expected,pending))return null;
            selected=pending;verifying=selected;
        }
        try
        {
            var first=verifyProcess(selected.Game,kernelPid);
            if(!SameProcess(first,selected,kernelPid)||verifyRuntime(selected.Game)!=selected.Identity||
                selected.Policy==EngineFeedPolicy.PartialIsolated&&!selected.Identity.HasPlayableProfile(selected.Game,selected.Profile))return null;
            // Check again after reading the exact package/build. PID reuse,
            // image replacement/exits or competing instances fail closed.
            var second=verifyProcess(selected.Game,kernelPid);
            if(second!=first||!SameProcess(second,selected,kernelPid))return null;
            lock(sync)
            {
                if(closed||cancellation.IsCancellationRequested||!ReferenceEquals(selected,pending)||!Unexpired(selected)||active!=null)return null;
                pending=null; // consume before any file/follow setup; don't revive on failure
                selected.Stop.Dispose();
                string token=Guid.NewGuid().ToString("N");
                string? nonce=selected.Policy==EngineFeedPolicy.PartialIsolated?Guid.NewGuid().ToString("N"):null;
                string path=FeedPath(token);
                var feed=AuthorizedEventFeed.ForRuntime(selected.Game,selected.Identity,Guid.ParseExact(token,"N"),selected.Policy,nonce,selected.Profile);
                var stop=new CancellationTokenSource();
                try
                {
                    var follow=feed.FollowNew(path,stop.Token);
                    var reply=new RuntimeLaunchReply(1,requestNonce,token,nonce,kernelPid,second!.CreationFileTimeUtc,selected.Policy.ToString());
                    return active=new(selected.Game,selected.Identity,second,feed,path,reply,stop,follow,Release);
                }
                catch{stop.Dispose();throw;}
            }
        }
        catch(Exception error) when(error is IOException or UnauthorizedAccessException or InvalidDataException or
            ArgumentException or InvalidOperationException or System.ComponentModel.Win32Exception)
        {return null;}
        finally{lock(sync){if(ReferenceEquals(verifying,selected))verifying=null;}}
    }

    // Future application integration calls this on process-watcher changes
    // (and periodically while active) with its independently refreshed game,
    // package identity, current policy and actual selected player PID. It
    // must retire the session when false. A child/launcher PID is not enough.
    public bool IsCurrent(RuntimeNextLaunchSession session,Game game,RuntimeSourceIdentity identity,
        int selectedPid,EngineFeedPolicy policy,SpatialProfile? profile=null)
    {
        lock(sync)
            if(closed||!ReferenceEquals(active,session)||session.Lifetime.IsCancellationRequested||session.Follow.IsCompleted||
                session.Game!=game||session.Identity!=identity||session.Feed.Policy!=policy||session.Process.Pid!=selectedPid)return false;
        if(policy==EngineFeedPolicy.PartialIsolated&&!identity.HasPlayableProfile(game,profile))return false;
        try
        {
            var actual=verifyProcess(game,selectedPid);
            lock(sync)return ReferenceEquals(active,session)&&!closed&&!session.Lifetime.IsCancellationRequested&&
                !session.Follow.IsCompleted&&actual==session.Process;
        }
        catch(Exception error)when(error is IOException or UnauthorizedAccessException or InvalidDataException or
            ArgumentException or InvalidOperationException or System.ComponentModel.Win32Exception){return false;}
    }
    private void Release(RuntimeNextLaunchSession session)
    {lock(sync){if(ReferenceEquals(active,session))active=null;}}
    public async Task CancelAsync()
    {
        RuntimeNextLaunchSession? session;
        lock(sync)
        {
            if(pending is {} p){pending=null;p.Stop.Cancel();p.Stop.Dispose();}
            session=active;
        }
        if(session!=null)await session.DisposeAsync().ConfigureAwait(false);
    }
    public async ValueTask DisposeAsync()
    {
        lock(sync){closed=true;}
        await CancelAsync().ConfigureAwait(false);
    }

    // Call only while explicitly armed, in a background host task. Windows
    // supplies the local client PID; only verified same-user clients receive a
    // grant. No client may choose a log path or ask the host to load anything.
    // This is coordination, not isolation from a hostile same-user process.
    public async Task<RuntimeNextLaunchSession?> AcceptAsync(CancellationToken cancellation=default)
    {
        if(!OperatingSystem.IsWindows())throw new PlatformNotSupportedException("Windows runtime handoff is not qualified elsewhere.");
        if(Interlocked.Exchange(ref accepting,1)!=0)throw new InvalidOperationException("A handoff listener is already active.");
        Pending? expected=null;
        try
        {
            lock(sync){expected=closed?null:pending;}
            if(expected==null)return null;
            while(!cancellation.IsCancellationRequested)
            {
                lock(sync)if(closed||!ReferenceEquals(expected,pending)||!Unexpired(expected))return null;
                NamedPipeServerStream? pipe=new(PipeName,PipeDirection.InOut,1,PipeTransmissionMode.Byte,
                    PipeOptions.Asynchronous|PipeOptions.CurrentUserOnly,4096,4096);
                try
                {
                    using var deadline=CancellationTokenSource.CreateLinkedTokenSource(cancellation,expected.Cancellation);
                    deadline.CancelAfter((int)Math.Clamp(expected.Expires-monotonic(),1,60_000));
                    try {await pipe.WaitForConnectionAsync(deadline.Token).ConfigureAwait(false);}
                    catch(OperationCanceledException){return null;}
                    if(!WindowsRuntimeLaunchProcess.TryClientPid(pipe,out int pid))continue;
                    deadline.CancelAfter((int)Math.Clamp(expected.Expires-monotonic(),1,1500));
                    string? nonce;
                    try{nonce=await RuntimeNextLaunchProtocol.ReadRequest(pipe,deadline.Token).ConfigureAwait(false);}
                    catch(Exception error) when(error is IOException or OperationCanceledException or InvalidDataException){continue;}
                    if(nonce==null)continue;
                    var grant=TryClaim(pid,nonce,expected,deadline.Token);
                    if(grant==null)continue;
                    try
                    {
                        if(!grant.AttachControl(pipe)){await grant.DisposeAsync().ConfigureAwait(false);return null;}
                        using var send=CancellationTokenSource.CreateLinkedTokenSource(deadline.Token,grant.Lifetime);
                        await RuntimeNextLaunchProtocol.WriteGrant(pipe,grant.Reply,send.Token).ConfigureAwait(false);
                        grant.MonitorControl(pipe);
                        pipe=null; // ownership transferred to the live session
                        return grant;
                    }
                    catch(Exception error) when(error is IOException or OperationCanceledException or ObjectDisposedException)
                    {await grant.DisposeAsync().ConfigureAwait(false);return null;}
                }
                finally{pipe?.Dispose();}
            }
            return null;
        }
        finally
        {
            lock(sync)
            {
                // A canceled/expired listener never leaves an arm behind.
                // Do not clear a different authorization made by the caller.
                if(expected!=null&&ReferenceEquals(pending,expected))
                {pending=null;expected.Stop.Cancel();expected.Stop.Dispose();}
            }
            Volatile.Write(ref accepting,0);
        }
    }
}

// Protocol is four-byte little-endian length + bounded UTF-8 JSON; no local
// paths, requested actions or client-supplied process details are accepted.
internal static class RuntimeNextLaunchProtocol
{
    private const int Maximum=1024;
    internal static async Task<string?> ReadRequest(Stream stream,CancellationToken stop)
    {
        byte[] header=new byte[4];
        await stream.ReadExactlyAsync(header,stop).ConfigureAwait(false);
        int size=BinaryPrimitives.ReadInt32LittleEndian(header);
        if(size is <2 or >Maximum)return null;
        byte[] data=new byte[size];
        await stream.ReadExactlyAsync(data,stop).ConfigureAwait(false);
        try
        {
            using var doc=JsonDocument.Parse(data,new JsonDocumentOptions{MaxDepth=4});
            if(doc.RootElement.ValueKind!=JsonValueKind.Object)return null;
            int fields=0;string? nonce=null;
            foreach(var prop in doc.RootElement.EnumerateObject())
            {
                int field;
                if(prop.Name=="Version"&&prop.Value.ValueKind==JsonValueKind.Number&&prop.Value.TryGetInt32(out int version)&&version==1)field=1;
                else if(prop.Name=="RequestNonce"&&prop.Value.ValueKind==JsonValueKind.String&&RuntimeNextLaunchArm.Token(nonce=prop.Value.GetString()))field=2;
                else return null;
                if((fields&field)!=0)return null;fields|=field;
            }
            return fields==3?nonce:null;
        }
        catch(JsonException){return null;}
    }
    internal static async Task WriteGrant(Stream stream,RuntimeLaunchReply reply,CancellationToken stop)
    {
        byte[] data=JsonSerializer.SerializeToUtf8Bytes(reply);
        if(data.Length>Maximum)throw new InvalidDataException("Unbounded handoff reply.");
        byte[] header=new byte[4];BinaryPrimitives.WriteInt32LittleEndian(header,data.Length);
        await stream.WriteAsync(header,stop).ConfigureAwait(false);
        await stream.WriteAsync(data,stop).ConfigureAwait(false);
        await stream.FlushAsync(stop).ConfigureAwait(false);
    }
}
