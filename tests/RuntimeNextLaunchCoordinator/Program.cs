using HapticBridge.Core.Spatial;
const string nonce="0123456789abcdef0123456789abcdef";
static void Check(bool ok,string message){if(!ok)throw new InvalidOperationException(message);}
static async Task Reject(Func<Task> action){try{await action();}catch(InvalidOperationException){return;}throw new InvalidOperationException("Expected rejection");}
var directory=Directory.CreateTempSubdirectory("hb-next-coordinator");
try
{
    string exe=Path.Combine(directory.FullName,"player.exe");File.WriteAllText(exe,"fixture");
    var game=Game.Manual(exe);
    var id=new RuntimeSourceIdentity(EventAdapter.Generic,game.Build,"Unity AudioSource","Windows x64",new string('A',64),"Unity Mono 2019.4.40f1");
    long now=1000,utc=1000000;
    RuntimeSourceIdentity? runtime=id;
    RuntimeLaunchProcess? process=new(41,utc+1,exe,"Windows x64");
    Func<RuntimeSourceIdentity?> verify=()=>runtime;
    var arm=new RuntimeNextLaunchArm(directory.FullName,_=>verify(),(_,pid)=>process?.Pid==pid?process:null,()=>now,()=>utc);
    TaskCompletionSource<RuntimeNextLaunchSession?> completion=new(TaskCreationOptions.RunContinuationsAsynchronously);
    Task<RuntimeNextLaunchSession?> Accept(CancellationToken token)=>completion.Task.WaitAsync(token);
    await using var coordinator=new RuntimeNextLaunchCoordinator(arm,Accept,()=>now);
    var intent=new RuntimeNextLaunchIntent(game,id,EngineFeedPolicy.ObserveOnly,null);
    var idle=new RuntimeNextLaunchWatch(null,null,0,false);
    var selected=new RuntimeNextLaunchWatch(game,41,1,false);
    await Reject(()=>coordinator.ArmAsync(intent,selected));
    Check(await coordinator.ReconcileAsync(selected,intent)==null,"unarmed scan cannot grant");
    await coordinator.ArmAsync(intent,idle);
    await Reject(()=>coordinator.ArmAsync(intent,idle));
    Check(coordinator.Status==RuntimeNextLaunchStatus.Armed,"failed duplicate arm does not consume first");
    Check(arm.TryClaim(42,nonce)==null,"wrong PID");
    var grant=arm.TryClaim(41,nonce)!;Check(grant!=null,"expected verified claim");
    completion.SetResult(grant);
    for(int i=0;i<100&&coordinator.Status==RuntimeNextLaunchStatus.Armed;i++)
    {await coordinator.ReconcileAsync(idle,intent);await Task.Delay(5);}
    Check(coordinator.Status==RuntimeNextLaunchStatus.AwaitingSelection,"grant remains hidden until independent watcher");
    Check(await coordinator.ReconcileAsync(selected,intent)==grant,"exact watcher binds grant");
    Check(coordinator.MatchesBoundIntent(grant!,intent),"exact renderer restart");
    Check(!coordinator.MatchesBoundIntent(grant!,intent with {Policy=EngineFeedPolicy.PartialIsolated}),"policy change disallowed");
    now+=30_001;runtime=null;
    Check(await coordinator.ReconcileAsync(selected,intent)==null&&grant!.Follow.IsCompleted,"runtime pin change revokes");
    runtime=id;
    completion=new(TaskCreationOptions.RunContinuationsAsynchronously);
    await coordinator.ArmAsync(intent,idle);
    var second=arm.TryClaim(41,nonce)!;completion.SetResult(second);
    Check(await coordinator.ReconcileAsync(selected with {Ambiguous=true},intent)==null&&second.Follow.IsCompleted,"ambiguous process immediately retires grant");
    completion=new(TaskCreationOptions.RunContinuationsAsynchronously);
    await coordinator.ArmAsync(intent,idle,1000);
    now+=1001;
    Check(await coordinator.ReconcileAsync(idle,intent)==null&&coordinator.Status==RuntimeNextLaunchStatus.Idle,"expiry");
    completion=new(TaskCreationOptions.RunContinuationsAsynchronously);
    using var entered=new ManualResetEventSlim();
    using var release=new ManualResetEventSlim();
    verify=()=>{entered.Set();if(!release.Wait(TimeSpan.FromSeconds(10)))throw new InvalidOperationException("Fixture timed out");return runtime;};
    var arming=coordinator.ArmAsync(intent,idle);
    Check(entered.Wait(TimeSpan.FromSeconds(5)),"package verification started");
    var cancel=coordinator.CancelAsync();
    release.Set();
    try{await arming;throw new InvalidOperationException("Canceled arm resurrected");}
    catch(OperationCanceledException){}
    await cancel;
    Check(coordinator.Status==RuntimeNextLaunchStatus.Idle&&arm.TryClaim(41,nonce)==null,"cancel during package verification never resurrects authorization");
    Console.WriteLine("PASS runtime next-launch coordinator controlled fixture");
}
finally{Directory.Delete(directory.FullName,true);}
