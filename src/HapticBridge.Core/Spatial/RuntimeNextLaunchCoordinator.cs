using System.Text.Json;
namespace HapticBridge.Core.Spatial;

// The host explicitly arms a candidate once. A pipe grant alone does not
// authorize renderer ownership: a fresh independent process scan must agree.
public sealed record RuntimeNextLaunchIntent(Game Game, RuntimeSourceIdentity Identity, EngineFeedPolicy Policy, SpatialProfile? Profile);
public sealed record RuntimeNextLaunchWatch(Game? Game,int? Pid,int ActiveGameCount,bool Ambiguous);
public enum RuntimeNextLaunchStatus { Idle, Armed, AwaitingSelection, Bound }
public sealed class RuntimeNextLaunchCoordinator : IAsyncDisposable
{
    private readonly RuntimeNextLaunchArm arm;
    private readonly Func<CancellationToken,Task<RuntimeNextLaunchSession?>> accept;
    private readonly Func<long> now;
    private readonly SemaphoreSlim gate=new(1);
    private readonly object signal=new();
    private CancellationTokenSource? stop;
    private RuntimeNextLaunchIntent? intent;
    private Task<RuntimeNextLaunchSession?>? listener;
    private RuntimeNextLaunchSession? bound;
    private long expires, selectionDeadline, nextVerification, epoch;
    private int closed;
    private RuntimeNextLaunchStatus status;
    public RuntimeNextLaunchStatus Status=>status;
    public RuntimeNextLaunchCoordinator(string spatialRoot) : this(new RuntimeNextLaunchArm(spatialRoot)) {}
    private RuntimeNextLaunchCoordinator(RuntimeNextLaunchArm arm):this(arm,arm.AcceptAsync,()=>Environment.TickCount64){}
    internal RuntimeNextLaunchCoordinator(RuntimeNextLaunchArm arm,Func<CancellationToken,Task<RuntimeNextLaunchSession?>> accept,Func<long> now)
    {this.arm=arm;this.accept=accept;this.now=now;}
    private static byte[] Fingerprint(SpatialProfile? p)=>JsonSerializer.SerializeToUtf8Bytes(p,SpatialProfile.Options);
    private static bool Same(RuntimeNextLaunchIntent? a,RuntimeNextLaunchIntent? b)=>a!=null&&b!=null&&a.Game==b.Game&&a.Identity==b.Identity&&
        a.Policy==b.Policy&&Fingerprint(a.Profile).AsSpan().SequenceEqual(Fingerprint(b.Profile));
    private static bool Idle(RuntimeNextLaunchWatch w)=>!w.Ambiguous&&w.ActiveGameCount==0&&w.Game==null&&w.Pid==null;

    public async Task ArmAsync(RuntimeNextLaunchIntent requested,RuntimeNextLaunchWatch watch,int milliseconds=30000)
    {
        long started=Interlocked.Read(ref epoch);
        await gate.WaitAsync().ConfigureAwait(false);
        bool initiated=false;
        try
        {
            ObjectDisposedException.ThrowIf(Volatile.Read(ref closed)!=0,this);
            if(!Idle(watch)||status!=RuntimeNextLaunchStatus.Idle)throw new InvalidOperationException("Close all games before explicitly arming the next launch.");
            var profileBytes=Fingerprint(requested.Profile);
            var frozen=requested with {Profile=JsonSerializer.Deserialize<SpatialProfile>(profileBytes,SpatialProfile.Options)};
            initiated=true;
            await Task.Run(()=>arm.Arm(frozen.Game,frozen.Identity,frozen.Policy,frozen.Profile,milliseconds)).ConfigureAwait(false);
            lock(signal)
            {
                if(started==Interlocked.Read(ref epoch)&&Volatile.Read(ref closed)==0)
                {
                    stop=new CancellationTokenSource();intent=frozen;expires=now()+milliseconds;
                    var token=stop.Token;listener=Task.Run(()=>accept(token));status=RuntimeNextLaunchStatus.Armed;
                    return;
                }
            }
            await arm.CancelAsync().ConfigureAwait(false);
            throw new OperationCanceledException("Runtime arm canceled during verification.");
        }
        catch{if(initiated)await Clear().ConfigureAwait(false);throw;}
        finally{gate.Release();}
    }

    public async Task<RuntimeNextLaunchSession?> ReconcileAsync(RuntimeNextLaunchWatch watch,RuntimeNextLaunchIntent? current)
    {
        await gate.WaitAsync().ConfigureAwait(false);
        try
        {
            if(intent==null)return null;
            if(Volatile.Read(ref closed)!=0||watch.Ambiguous||watch.ActiveGameCount>1||!Same(intent,current)||
                watch.Game!=null&&watch.Game!=intent.Game||stop?.IsCancellationRequested!=false)
            {await Clear().ConfigureAwait(false);return null;}
            if(bound!=null)
            {
                if(watch.ActiveGameCount!=1||watch.Pid!=bound.Process.Pid||watch.Game!=intent.Game||
                    !arm.IsCurrent(bound,intent.Game,intent.Identity,bound.Process.Pid,intent.Policy,intent.Profile)||
                    now()>=nextVerification&&!arm.InstalledIdentityMatches(intent.Game,intent.Identity))
                {await Clear().ConfigureAwait(false);return null;}
                if(now()>=nextVerification)nextVerification=now()+30000;
                return bound;
            }
            if(listener is not {IsCompleted:true})
            {
                if(now()>expires)await Clear().ConfigureAwait(false);
                return null;
            }
            RuntimeNextLaunchSession? grant;
            try{grant=await listener.ConfigureAwait(false);}
            catch(Exception error)when(error is IOException or OperationCanceledException or UnauthorizedAccessException or InvalidOperationException or PlatformNotSupportedException)
            {await Clear().ConfigureAwait(false);return null;}
            if(grant==null||grant.Lifetime.IsCancellationRequested||grant.Follow.IsCompleted){await Clear().ConfigureAwait(false);return null;}
            if(status!=RuntimeNextLaunchStatus.AwaitingSelection)
            {selectionDeadline=now()+2000;status=RuntimeNextLaunchStatus.AwaitingSelection;}
            if(watch.Game==null&&Idle(watch)&&now()<=selectionDeadline)return null;
            if(now()>selectionDeadline||watch.Game!=intent.Game||watch.ActiveGameCount!=1||watch.Pid!=grant.Process.Pid||
                !arm.IsCurrent(grant,intent.Game,intent.Identity,grant.Process.Pid,intent.Policy,intent.Profile))
            {await Clear().ConfigureAwait(false);return null;}
            lock(signal)
            {
                if(stop?.IsCancellationRequested==false)
                {bound=grant;status=RuntimeNextLaunchStatus.Bound;nextVerification=now()+30000;return bound;}
            }
            await Clear().ConfigureAwait(false);return null;
        }
        finally{gate.Release();}
    }

    public bool MatchesBoundIntent(RuntimeNextLaunchSession session,RuntimeNextLaunchIntent current)
    {
        lock(signal)return ReferenceEquals(bound,session)&&stop?.IsCancellationRequested==false&&Same(intent,current)&&!session.Lifetime.IsCancellationRequested&&!session.Follow.IsCompleted;
    }
    public async Task CancelAsync()
    {
        Interlocked.Increment(ref epoch);
        lock(signal){bound?.Feed.RevokeRuntimeAuthorization();stop?.Cancel();}
        await gate.WaitAsync().ConfigureAwait(false);
        try{await Clear().ConfigureAwait(false);}
        finally{gate.Release();}
    }
    private async Task Clear()
    {
        CancellationTokenSource? old;Task<RuntimeNextLaunchSession?>? pending;
        lock(signal)
        {
            bound?.Feed.RevokeRuntimeAuthorization();bound=null;
            old=stop;old?.Cancel();stop=null;intent=null;
            pending=listener;listener=null;status=RuntimeNextLaunchStatus.Idle;
        }
        await arm.CancelAsync().ConfigureAwait(false);
        try{if(pending!=null)await pending.ConfigureAwait(false);}
        catch(Exception error)when(error is IOException or OperationCanceledException or UnauthorizedAccessException or InvalidOperationException or PlatformNotSupportedException){}
        finally{old?.Dispose();}
    }
    public async ValueTask DisposeAsync()
    {
        Interlocked.Exchange(ref closed,1);
        await CancelAsync().ConfigureAwait(false);
        await arm.DisposeAsync().ConfigureAwait(false);
    }
}
