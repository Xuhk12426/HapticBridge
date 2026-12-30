using System.Text.Json;
using HapticBridge.Core.Spatial;

internal static class PartialRuntimeOwnershipTests
{
    private const string Nonce="0123456789abcdef0123456789abcdef";
    private const string Legacy="{\"HapticBridgeEffectsAlive\":1}";
    private static long Now=>Environment.TickCount64;
    private static long Utc=>DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
    private static void Require(bool ok,string message)
    {if(!ok)throw new InvalidOperationException("Partial runtime ownership: "+message);}
    private static async Task Until(Func<bool> ready,string message)
    {for(int i=0;i<200;i++){if(ready())return;await Task.Delay(5);}Require(false,message);}
    private static string Marker(long seq,long? utc=null,string nonce=Nonce)
        =>$"{{\"HapticBridgeRuntimeHealth\":1,\"Nonce\":\"{nonce}\",\"Sequence\":{seq},\"UtcMilliseconds\":{utc??Utc}}}";
    private static string Packet(long seq,bool spectrum=true,EventAdapter adapter=EventAdapter.Generic,double level=.25)
    {
        double[] power=new double[14];power[5]=1;
        return JsonSerializer.Serialize(new EventPacket(spectrum?2:1,adapter,seq,"runtime.effect",1,
            Phase.Start,Sound.Impact,level,1,-1,Spectrum:spectrum?power:null),SpatialProfile.Options);
    }
    private static void Append(string path,params string[] records)=>File.AppendAllText(path,string.Join("\n",records)+"\n");
    private static async Task End(Task follow,CancellationTokenSource cancel)
    {cancel.Cancel();try{await follow;}catch(OperationCanceledException){}}
    public static async Task RunLegacyInterop(string dotnet,string producer)
    {
        var temp=Directory.CreateTempSubdirectory("hb-partial-interop-");
        try
        {
            string path=Path.Combine(temp.FullName,"feed.jsonl");
            using var stop=new CancellationTokenSource();
            var feed=new AuthorizedEventFeed(EventAdapter.Generic,EngineFeedPolicy.PartialIsolated,Nonce);
            var follow=feed.FollowNew(path,stop.Token);
            var profile=SpatialProfile.Universal.WithAuthorizedEventDefaults() with {GameId="fixture-game",Build="fixture-build",Route=ProfileRoute.Engine,
                Graph=SpatialProfile.Universal.WithAuthorizedEventDefaults().Graph! with {PreferAuthorizedEffects=true},
                Classifications=[new("runtime.physical",AuthorizedEventFeed.Provenance(EventAdapter.Generic),Sound.Impact,true,new string('A',64),"Independent measured sample")]};
            profile.Validate();
            var renderer=new SpatialSessionRenderer(profile,SpatialProfile.Universal);
            short[] pcm=new short[480],output=new short[480];
            int rightOnly=0,fallback=0,quietOwned=0;bool sawOwner=false,expired=false;
            var clock=new EventClock(feed,(input,events,now,owns)=>{
                renderer.Render(input,output,events,now,owns);
                var peaks=DiagnosticLab.Peaks(output);
                if(owns){sawOwner=true;if(peaks.Left==0&&peaks.Right>0)rightOnly++;
                    if(peaks.Left!=0)throw new InvalidDataException("Unclassified or mixed left audio leaked into isolated route");
                    if(peaks.Right==0)quietOwned++;}
                else {if(sawOwner)expired=true;if(peaks.Left>0)fallback++;}
            },preferEffects:true,reset:renderer.Discontinuity);
            var start=new System.Diagnostics.ProcessStartInfo(dotnet){UseShellExecute=false};
            foreach(var arg in new[]{producer,"runtime-interop",path,Nonce})start.ArgumentList.Add(arg);
            using var process=System.Diagnostics.Process.Start(start)??throw new InvalidOperationException("Producer did not start");
            try
            {
                long begin=Now;int sample=0;
                while(Now-begin<3100)
                {
                    for(int i=0;i<pcm.Length;i+=2){pcm[i]=(short)(11000*Math.Sin(Math.Tau*100*(sample++)/48000));pcm[i+1]=0;}
                    clock.Submit(pcm,Now);
                    await Task.Delay(5);
                }
                Require(process.HasExited&&process.ExitCode==0,"producer finished cleanly");
                Require(sawOwner&&rightOnly>=20&&quietOwned>0&&fallback>0&&expired,
                    "actual C#7.3 producer, partial renderer, quiet lease and fallback expiry");
                Require(feed.Counts.Rejected==0,"real producer schema accepted");
                Console.WriteLine($"PASS production legacy producer -> consumer -> renderer; {rightOnly} right-only owned blocks, {quietOwned} silent owned blocks, {fallback} fallback blocks");
            }finally{if(!process.HasExited){process.Kill();await process.WaitForExitAsync();}await End(follow,stop);}
        }finally{temp.Delete(true);}
    }
    public static async Task Run()
    {
        var dir=Directory.CreateTempSubdirectory("hb-partial-owner-");
        try
        {
            foreach(var policy in new[]{EngineFeedPolicy.ObserveOnly,EngineFeedPolicy.CompleteExporter,EngineFeedPolicy.PartialIsolated})
            {
                string path=Path.Combine(dir.FullName,policy+".jsonl");
                if(policy==EngineFeedPolicy.PartialIsolated)File.WriteAllText(path,"");
                using var stop=new CancellationTokenSource();
                var feed=new AuthorizedEventFeed(EventAdapter.Generic,policy,policy==EngineFeedPolicy.PartialIsolated?Nonce:null);
                // The PartialIsolated policy still cannot take ownership from
                // a user-selected arbitrary log or replayed existing file.
                var follow=policy==EngineFeedPolicy.PartialIsolated?feed.Follow(path,stop.Token):feed.FollowNew(path,stop.Token);
                try{
                    if(policy==EngineFeedPolicy.PartialIsolated)await Until(()=>feed.IsConnected,"manual reader connected");
                    Append(path,Packet(1),Marker(1));
                    await Until(()=>feed.Counts.Received==1&&feed.Counts.Rejected==1,"control records consumed");
                    Require(!feed.EffectsAlive(Now),"runtime health cannot grant ownership to other policy/manual log");
                    Append(path,Legacy);
                    if(policy==EngineFeedPolicy.CompleteExporter)await Until(()=>feed.EffectsAlive(Now),"legacy complete exporter lease preserved");
                    else {await Until(()=>feed.Counts.Rejected==2,"legacy marker rejected");Require(!feed.EffectsAlive(Now),"partial/observe-only cannot accept complete marker");}
                }finally{await End(follow,stop);}
            }
            string livePath=Path.Combine(dir.FullName,"fresh.jsonl");
            using var cancel=new CancellationTokenSource();
            var live=new AuthorizedEventFeed(EventAdapter.Generic,EngineFeedPolicy.PartialIsolated,Nonce);
            var task=live.FollowNew(livePath,cancel.Token);
            int resets=0,calls=0;bool owner=false;short supplied=0;
            short[] stereo=Enumerable.Repeat((short)7000,480).ToArray();
            var clock=new EventClock(live,(pcm,events,now,owned)=>{calls++;owner=owned;supplied=pcm[0];},
                tailMilliseconds:350,preferEffects:true,reset:()=>resets++);
            try
            {
                Append(livePath,"{\"HapticBridgeEpoch\":1}",Packet(1,false),Packet(2,true,level:0),
                    Marker(1,nonce:"ffffffffffffffffffffffffffffffff"),Marker(1,Utc-10000),
                    Marker(1,Utc+10000),Marker(1).Replace("\"Sequence\":1","\"Sequence\":1,\"Sequence\":1"),Legacy,Marker(1));
                await Until(()=>live.Counts.Received==2&&live.Counts.Rejected==5,"invalid markers/zero & metadata packets consumed");
                clock.Submit(stereo,Now);Require(!owner&&supplied==7000,"health without positive spectral evidence is not owner");
                Append(livePath,Packet(3,true,EventAdapter.OpenAL));
                await Until(()=>live.Counts.Rejected==6,"wrong adapter");
                Require(!live.EffectsAlive(Now),"wrong adapter cannot qualify runtime");
                Append(livePath,Packet(3));
                await Until(()=>live.EffectsAlive(Now),"first measured source + fresh nonce grants partial lease");
                clock.Submit(stereo,Now);Require(owner&&supplied==0&&resets==1,"partial rendering exclusive; mixed audio suppressed");

                // Healthy quiet scans may renew a lease without any additional
                // spectral events. Stop/release and silence are not disconnects.
                for(int i=2;i<=5;i++)
                {
                    await Task.Delay(200);
                    Append(livePath,Marker(i));
                    clock.Tick(Now);
                }
                Require(live.EffectsAlive(Now),"quiet runtime renews across original TTL");
                // A replay within the valid UTC window does not renew the lease.
                Append(livePath,Marker(5));
                await Until(()=>live.Counts.Rejected==7,"duplicate sequence rejected");
                await Until(()=>!live.EffectsAlive(Now),"stale health expires");
                int before=calls;
                clock.Tick(Now);
                Require(!owner&&supplied==0&&calls>before&&resets==2,"expiry forces reset and silent synthetic tick even after tail, with no stereo");
                clock.Submit(stereo,Now);Require(!owner&&supplied==7000,"expiry restores deterministic input exclusively");
                Append(livePath,Marker(6));
                await Task.Delay(40);
                Require(!live.EffectsAlive(Now),"stale measurement cannot reacquire after lease expiry");
                Append(livePath,Packet(4));
                await Until(()=>live.EffectsAlive(Now),"fresh positive measurement requalifies");
                clock.Submit(stereo,Now);Require(owner,"requalified runtime owns");

                // Replacement resets the generation and all measured proof;
                // even a current valid nonce/sequence requires new proof.
                string replacement=livePath+".new";Append(replacement,"{\"HapticBridgeEpoch\":2}",Marker(7));
                File.Move(replacement,livePath,true);
                await Until(()=>live.Reconnects>0&&!live.EffectsAlive(Now),"generation replacement invalidates lease");
                Append(livePath,Marker(6),Packet(1));
                await Until(()=>live.Counts.Rejected>=8&&live.EffectsAlive(Now),"replay rejected yet new-generation evidence and health valid");
                clock.Submit(stereo,Now);
                Require(owner&&resets>=4,"generation reset clears renderer even when nominal owner unchanged");
                File.Delete(livePath);
                await Until(()=>!live.IsConnected&&!live.EffectsAlive(Now),"disconnect clears partial lease");

                // Bounded unread backlog skip removes proof rather than
                // treating any old queued health as freshly arriving.
                Append(livePath,"{\"HapticBridgeEpoch\":3}",Packet(1),Marker(8));
                await Until(()=>live.EffectsAlive(Now),"fresh reconnect with fresh evidence");
                long backlogGeneration=live.Evidence.Generation;
                // A near-threshold append may be drained in chunks before
                // it becomes an unread backlog. Wait for the actual file
                // generation reset, not merely independent lease expiry.
                using(var burst=new FileStream(livePath,FileMode.Append,FileAccess.Write,FileShare.ReadWrite))
                {burst.Write(System.Text.Encoding.UTF8.GetBytes(new string('x',1_048_576)+"\n"));burst.Flush();}
                await Until(()=>live.Evidence.Generation>backlogGeneration&&!live.EffectsAlive(Now),"oversized backlog revokes proof");
                Append(livePath,Marker(9));
                await Task.Delay(40);
                Require(!live.EffectsAlive(Now),"post-backlog marker alone cannot qualify");
            }finally{await End(task,cancel);}
        }finally{dir.Delete(true);}
        Console.WriteLine("PASS session-bound partial runtime ownership: explicit policy, fresh launch, nonce/UTC/sequence, positive spectrum, quiet renewal, expiry, rotation, disconnect, backlog");
    }
}
