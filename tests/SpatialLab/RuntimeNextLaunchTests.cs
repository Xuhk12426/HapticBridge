using System.Buffers.Binary;
using System.Text;
using HapticBridge.Core.Spatial;

internal static class RuntimeNextLaunchTests
{
    private const string Nonce="0123456789abcdef0123456789abcdef";
    private static void Check(bool ok,string message)
    {if(!ok)throw new InvalidOperationException("Runtime next-launch: "+message);}
    private static void Reject<T>(Action action,string message)where T:Exception
    {try{action();}catch(T){return;}throw new InvalidOperationException("Unexpected acceptance: "+message);}
    private static MemoryStream Request(string json,int? length=null)
    {
        byte[] content=Encoding.UTF8.GetBytes(json),header=new byte[4];
        BinaryPrimitives.WriteInt32LittleEndian(header,length??content.Length);
        return new MemoryStream([..header,..content]);
    }
    public static async Task Run()
    {
        var dir=Directory.CreateTempSubdirectory("hb-runtime-arm-");
        try
        {
            string gameDir=Directory.CreateDirectory(Path.Combine(dir.FullName,"game")).FullName;
            string exe=Path.Combine(gameDir,"player.exe");File.WriteAllText(exe,"portable path fixture only");
            var game=Game.Manual(exe);
            var id=new RuntimeSourceIdentity(EventAdapter.Generic,game.Build,"Unity AudioSource","Windows x64",new string('A',64),"Unity Mono 2019.4.40f1");
            long now=1000,utc=1000000;
            RuntimeSourceIdentity? runtime=id;
            RuntimeLaunchProcess? process=new(41,utc+1,exe,"Windows x64");
            var arm=new RuntimeNextLaunchArm(dir.FullName,_=>runtime,(_,pid)=>process?.Pid==pid?process:null,()=>now,()=>utc);
            await using(arm)
            {
                Check(arm.TryClaim(41,Nonce)==null,"no in-memory arm; external spontaneous launch is not authorized");
                Reject<InvalidDataException>(()=>arm.Arm(game,id,EngineFeedPolicy.CompleteExporter),"no complete-coverage claim");
                Reject<InvalidDataException>(()=>arm.Arm(game,id,EngineFeedPolicy.PartialIsolated),"no playable profile");
                arm.Arm(game,id,EngineFeedPolicy.ObserveOnly,lifetimeMilliseconds:1000);
                Reject<InvalidOperationException>(()=>arm.Arm(game,id,EngineFeedPolicy.ObserveOnly),"single pending authorization");
                Check(arm.TryClaim(42,Nonce)==null,"wrong kernel PID");
                Check(arm.TryClaim(41,"../../escape")==null,"path-like request nonce");
                process=process! with {ExecutablePath=Path.Combine(dir.FullName,"different.exe")};
                Check(arm.TryClaim(41,Nonce)==null,"wrong image");
                process=process with {ExecutablePath=exe,Architecture="Windows x86"};
                Check(arm.TryClaim(41,Nonce)==null,"wrong architecture");
                process=process with {Architecture="Windows x64",CreationFileTimeUtc=utc-1};
                Check(arm.TryClaim(41,Nonce)==null,"already-running process, pre-arm creation time");
                process=process with {CreationFileTimeUtc=utc+1};
                runtime=id with {AdapterFingerprint=new string('B',64)};
                Check(arm.TryClaim(41,Nonce)==null,"runtime package changed after arm");
                runtime=id;
                process=null; // fake resolver's ambiguity/inaccessible result
                Check(arm.TryClaim(41,Nonce)==null,"multiple or inaccessible eligible process denied");
                process=new(41,utc+1,exe,"Windows x64");
                var grants=await Task.WhenAll(Enumerable.Range(0,16).Select(_=>Task.Run(()=>arm.TryClaim(41,Nonce))));
                var session=grants.Single(x=>x!=null)!;
                Check(grants.Count(x=>x!=null)==1,"one-use arm despite concurrent claims");
                Check(session.Feed.Policy==EngineFeedPolicy.ObserveOnly&&session.Reply.SessionNonce==null,"observe-only initial setup");
                Check(session.Reply.RequestNonce==Nonce&&session.Reply.Pid==41&&session.Reply.CreationFileTimeUtc==utc+1,"actual process identity bound, echoed nonce");
                Check(RuntimeNextLaunchArm.Token(session.Reply.FeedToken)&&session.LogPath==Path.Combine(dir.FullName,
                    RuntimeNextLaunchArm.HandoffDirectory,RuntimeNextLaunchArm.FeedDirectory,session.Reply.FeedToken+".jsonl"),"fixed generated path beneath host root");
                Check(!File.Exists(session.LogPath),"host prearmed a fresh unused log, not an existing file");
                Check(arm.TryClaim(41,Nonce)==null,"replay after one-use grant");
                Check(arm.IsCurrent(session,game,id,41,EngineFeedPolicy.ObserveOnly),"same actual process eligible");
                Check(!arm.IsCurrent(session,game,id,42,EngineFeedPolicy.ObserveOnly),"watcher selected launcher/child PID");
                Check(!arm.IsCurrent(session,game,id,41,EngineFeedPolicy.PartialIsolated),"can't silently upgrade policy");
                process=process with {CreationFileTimeUtc=utc+2};
                Check(!arm.IsCurrent(session,game,id,41,EngineFeedPolicy.ObserveOnly),"PID reused; active grant must be retired");
                await arm.CancelAsync();Check(session.Follow.IsCompleted&&!session.Feed.IsConnected,"cancel safely revokes prearmed reader");
                await session.DisposeAsync();
                Check(arm.TryClaim(41,Nonce)==null,"released session cannot revive consumed arm");

                // Expired authorization cannot be revived by rolling the wall
                // clock back; the host's own monotonic deadline gates grants.
                arm.Arm(game,id,EngineFeedPolicy.ObserveOnly,lifetimeMilliseconds:1000);
                now+=1001;utc-=250;process=new(41,utc+999,exe,"Windows x64");
                Check(arm.TryClaim(41,Nonce)==null,"expired arm despite wall-clock regression");
                arm.Arm(game,id,EngineFeedPolicy.ObserveOnly);
                await arm.CancelAsync();
                Check(arm.TryClaim(41,Nonce)==null,"cancelled pending arm");

                // No authorization survives app restart. No ticket files
                // are read; pretending to reconnect doesn't grant anything.
                await using var restarted=new RuntimeNextLaunchArm(dir.FullName,_=>id,(_,_)=>process,()=>now,()=>utc);
                Check(restarted.TryClaim(41,Nonce)==null,"fresh host has no inherited authorization");
                // Positive partial must require a valid exact physical route;
                // renderer ownership still separately requires fresh positive
                // spectral evidence and nonce-bound health.
                var baseProfile=SpatialProfile.Universal.WithAuthorizedEventDefaults() with
                {
                    GameId=game.Id,Build=game.Build,Route=ProfileRoute.Engine,RuntimeAdapterFingerprint=id.AdapterFingerprint,
                    Classifications=[new EventClassification("effect","AuthorizedFeed.Generic",Sound.Impact,true,new string('A',64),"Scoped controlled fixture only")]
                };
                // Profile fixture construction/validation is intentionally
                // not evidence of actual offline inferred classification.
                Check(id.HasPlayableProfile(game,baseProfile),"fixture profile is renderable");
                restarted.Arm(game,id,EngineFeedPolicy.PartialIsolated,baseProfile);
                var partial=restarted.TryClaim(41,Nonce);
                Check(partial!=null&&RuntimeNextLaunchArm.Token(partial.Reply.SessionNonce)&&!partial.Feed.EffectsAlive(now),
                    "partial grant has separate nonce but no ownership before measured health");
                await partial!.DisposeAsync();
            }
            // Cancellation/re-arm during an expensive identity check cannot
            // authorize a claimant from the superseded pending request.
            var entered=new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            var resume=new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            int inspections=0;
            await using(var racing=new RuntimeNextLaunchArm(dir.FullName,_=>id,(_,pid)=>{
                if(Interlocked.Increment(ref inspections)==1){entered.TrySetResult();resume.Task.GetAwaiter().GetResult();}
                return new(pid,utc+999,exe,"Windows x64");
            },()=>now,()=>utc))
            {
                racing.Arm(game,id,EngineFeedPolicy.ObserveOnly);
                var attempt=Task.Run(()=>racing.TryClaim(41,Nonce));
                await entered.Task.WaitAsync(TimeSpan.FromSeconds(3));
                await racing.CancelAsync();racing.Arm(game,id,EngineFeedPolicy.ObserveOnly);
                resume.TrySetResult();
                Check(await attempt.WaitAsync(TimeSpan.FromSeconds(3))==null,"old request cannot claim a new authorization");
                var fresh=racing.TryClaim(42,Nonce);Check(fresh!=null,"new authorization remains consumable");
                await fresh!.DisposeAsync();
            }
            int passes=0;
            await using(var reuse=new RuntimeNextLaunchArm(dir.FullName,_=>id,(_,pid)=>
                new(pid,utc+Interlocked.Increment(ref passes),exe,"Windows x64"),()=>now,()=>utc))
            {
                reuse.Arm(game,id,EngineFeedPolicy.ObserveOnly);
                Check(reuse.TryClaim(41,Nonce)==null,"process creation identity changed between verification checks");
            }
            if(OperatingSystem.IsLinux())
            {
                string unsafeRoot=Directory.CreateDirectory(Path.Combine(dir.FullName,"unsafe")).FullName;
                string outside=Directory.CreateDirectory(Path.Combine(dir.FullName,"outside")).FullName;
                Directory.CreateSymbolicLink(Path.Combine(unsafeRoot,RuntimeNextLaunchArm.HandoffDirectory),outside);
                await using var escaped=new RuntimeNextLaunchArm(unsafeRoot,_=>id,(_,pid)=>
                    new(pid,utc+10,exe,"Windows x64"),()=>now,()=>utc);
                escaped.Arm(game,id,EngineFeedPolicy.ObserveOnly);
                Check(escaped.TryClaim(41,Nonce)==null,"linked handoff directory cannot be used");
                Check(!Directory.EnumerateFileSystemEntries(outside).Any(),"no writes outside app scope");
            }
            foreach(string invalid in new[]{
                "{\"Version\":1,\"RequestNonce\":\"../../escape\"}",
                "{\"Version\":1,\"RequestNonce\":\""+Nonce+"\",\"Pid\":41}",
                "{\"Version\":1,\"RequestNonce\":\""+Nonce+"\",\"Path\":\"C:/outside\"}",
                "{\"Version\":1,\"Version\":1,\"RequestNonce\":\""+Nonce+"\"}",
                "{\"Version\":2,\"RequestNonce\":\""+Nonce+"\"}",
                "{\"Version\":1,\"RequestNonce\":\""+Nonce+"\",\"RequestNonce\":\""+Nonce+"\"}"})
                Check(await RuntimeNextLaunchProtocol.ReadRequest(Request(invalid),default)==null,"reject malformed/untrusted protocol fields");
            Check(await RuntimeNextLaunchProtocol.ReadRequest(Request("{}",4096),default)==null,"oversized request denied before allocation");
            Check(await RuntimeNextLaunchProtocol.ReadRequest(Request("{\"Version\":1,\"RequestNonce\":\""+Nonce+"\"}"),default)==Nonce,"valid supported protocol");
        }
        finally{dir.Delete(true);}
        Console.WriteLine("PASS next-launch arm: one-use authorization, concurrent/replay/wrong process, identity+expiry, fixed path, no persisted arm and strict protocol (portable resolver fixture only)");
    }
}
