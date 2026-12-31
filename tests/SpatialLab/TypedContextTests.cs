using System.Text.Json;
using HapticBridge.Core.Spatial;

internal static partial class ProfilerTests
{
    internal static async Task RunTypedContext()
    {
        var root=Directory.CreateTempSubdirectory("hb-typed-");
        try { await TypedContext(root.FullName);await TypedMigration(Path.Combine(root.FullName,"migration")); }
        finally { root.Delete(true); }
    }

    private sealed class PendingFeed : LiveEventFeed
    {
        protected override bool Decode(string text,long sequence,long observedAt,out Emitter emitter)
        {emitter=default;return false;}
        public bool Push(Emitter e)=>Enqueue(e);
    }

    private static async Task TypedContext(string root)
    {
        var game=MakeGame(Path.Combine(root,"game"));
        const string id="sample.17";
        var runtime=new RuntimeSourceIdentity(EventAdapter.Generic,game.Build,"Unity AudioSource","ELF x64",
            new string('C',64),"Unity Mono 2022.3.5f1");
        Guid launch=Guid.NewGuid();
        var scope=RuntimeContextScope.ForLaunch(game,runtime,launch);
        AuthorizedEventFeed Reader()=>AuthorizedEventFeed.ForRuntime(game,runtime,launch,EngineFeedPolicy.ObserveOnly);
        var relations=new RuntimeRelations(RuntimeLink.DescriptorArgument,"Audio.MaterialAction","RollOver","Surface.Apply","Movement layer","ObjectNode");
        var power=new double[14];power[5]=1;
        EventPacket Packet(long sequence,long rev,Phase phase,long instance=1,double level=.1)=>new(4,runtime.Adapter,sequence,id,
            instance,phase,Sound.Unknown,phase==Phase.Stop?0:level,.9,.3,Spectrum:phase==Phase.Stop?null:power,
            Discovery:new(null,null,null,true,id),Context:new(1,scope,id,instance,rev,relations),ContextUtcMs:1000+sequence);
        string Wire(EventPacket p)=>JsonSerializer.Serialize(p,SpatialProfile.Options);
        Emitter Read(AuthorizedEventFeed feed,EventPacket p,long t)
        {
            Check(feed.TryReceive(Wire(p),t,p.ContextUtcMs!.Value,out var e),"valid scoped packet rejected");
            return e;
        }
        var start=Packet(1,1,Phase.Start);
        var c=start.Context!;
        var reader=Reader();
        bool Invalid(EventPacket packet)=>!reader.TryReceive(Wire(packet),100,1001,out _);
        Check(!AuthorizedEventFeed.TryDecodePacket(Wire(start),runtime.Adapter,0,out _,out _)&&
            Invalid(start with {Version=3})&&Invalid(start with {Version=5})&&Invalid(start with {Category=Sound.Impact})&&
            Invalid(start with {ContextUtcMs=900})&&Invalid(start with {ContextUtcMs=1102}),"version/scope/age bypass");
        reader=Reader();
        foreach(var wrong in new[]{c with {Version=2},c with {Relations=relations with {Link=RuntimeLink.PlaybackObject}},c with {StableId="other"},c with {Instance=3},c with {Revision=0},
            c with {Scope=scope with {GameId="other"}},c with {Scope=scope with {Build="other"}},
            c with {Scope=scope with {Session=Guid.NewGuid()}},c with {Scope=scope with {Adapter=EventAdapter.OpenAL}},
            c with {Scope=scope with {Fingerprint=new string('B',64)}},c with {Relations=relations with {Member="1234"}}})
            Check(Invalid(start with {Context=wrong}),"unattributed context admitted");
        Check(Invalid(start with {Discovery=start.Discovery! with {StableIdentity="other"}})&&
            Invalid(start with {Adapter=EventAdapter.OpenAL}),"wrong stable source or adapter");
        var e1=Read(reader,start,100);
        Check(Invalid(start)&&Invalid(Packet(2,1,Phase.Update)),"duplicate revision admitted");
        var e2=Read(reader,Packet(3,2,Phase.Update,level:.35),130);
        Check(Invalid(Packet(4,2,Phase.Update))&&Invalid(Packet(2,4,Phase.Update)),"reorder admitted");
        var stop=Read(reader,Packet(5,3,Phase.Stop),160);
        Check(Invalid(Packet(6,5,Phase.Update))&&Invalid(Packet(7,1,Phase.Start))&&e1.Attribution!.Available,
            "late update or closed instance reuse");
        Console.WriteLine("PASS scoped v4 packet, launch/build/adapter, stale, duplicate, reorder, terminal lifecycle");

        string cacheDir=Path.Combine(root,"cache");
        async Task Capture(string directory,Emitter a,Emitter b,Emitter end)
        {
            await using var cache=new Observations(directory,game,effectHistoryRetention:1,captureRoute:ObservationRoute.Engine,runtime:runtime);
            foreach(var e in new[]{a,b,end})cache.Offer(Bands(),Pcm(),e.Milliseconds,[e],primaryOnly:true);
        }
        async Task<EffectHistory> Retained(string directory)
        {
            await using var cache=new Observations(directory,game,runtime:runtime);
            return cache.ReadHistories().Single();
        }
        await Capture(cacheDir,e1,e2,stop);
        var h=await Retained(cacheDir);
        Check(h is {Version:5,Complete:true,MetadataConflict:false,Context.Revision:3}&&h.SessionId==scope.Session&&
            h.Points.Length==2&&h.Points[1].Level==.35,"scoped history lost or stop counted as measurement");
        await using(var typedCache=new Observations(cacheDir,game,runtime:runtime))
            Check(typedCache.Read(out _,ObservationRoute.Engine).Count==0,"typed attribution stripped into legacy replay snapshot");
        bool Eligible(RuntimeRelations r)=>DiscoveryEvidenceGate.HasCorroboratingContext([h with {Context=c with {Relations=r}}],_=>null);
        Check(Eligible(relations)&&!Eligible(relations with {Member="Impact"})&&!Eligible(relations with {MixerBus="Master"})&&
            !Eligible(relations with {Link=RuntimeLink.PlaybackObject,Member=null,DescriptorType=null,Caller="Actor.Play",OwnerType="Impact"})&&
            !Eligible(relations with {MixerBus="RollOver"}),"diagnostic names, type keywords, or duplicate labels counted");
        Check(DiscoveryEvidenceGate.Facts([h]).Single() is {MaxRise:>0,MaxFall:0,PeakBandPower:1,DurationMs:60,PositionCount:0}&&
            !DiscoveryEvidenceGate.MatchesClaim([h],JsonSerializer.SerializeToElement(new {historyIndex=0,fact="maxRise",value=0})),
            "attributable sample facts");
        var capability=new Capabilities(true,false,"fixture",false,RuntimeAdapter:runtime);
        string Proposal(double value)=>JsonSerializer.Serialize(new{tool="classify-discovered",source=id,category="Bright",
            certainty="certain",reason="Descriptor and mixer relation accompany a measured rise.",
            sampleFact=new{historyIndex=0,fact="durationMs",value}});
        const string activate="""{"action":"activate"}""";
        var worker=new FakeWorker(Plan(),JsonSerializer.Serialize(new{tool="inspect-discovery",source=id}),Proposal(0),Proposal(60),activate);
        var messages=new List<string>();
        var job=new Profiler(root,game,"",messages.Add,()=>worker,capability,observationRoute:ObservationRoute.Engine);
        var profile=await job.Run(default);
        var row=profile.Classifications!.Single();
        Check(worker.Disposed&&row.RuntimeBinding==c.Binding(start.Discovery)&&job.RemainingObservedSourceIdentities==0&&
            worker.Evidence[2].Contains("Requested source detail")&&worker.Evidence[2].Contains("RollOver")&&
            worker.Evidence.Last().Contains("RollOver")&&messages.Any(x=>x.Contains("structured sampleFact"))&&
            worker.Evidence.All(s=>!s.Contains(scope.Session.ToString())),"typed proposal, pinned lookup or independent review");
        var committed=new ProfileStore(root).Load(game.Id)!;
        Check(committed.Classifications!.Single()==row&&ProfilingSdk.ReplayLifecycle(committed,h).Peak>0,
            "saved profile could not replay exact typed history");
        bool Renders(Emitter e,SpatialProfile? selected=null)
        {
            var pcm=new short[480];
            new SpatialEngine(selected??committed).Render(new short[480],pcm,[e],e.Milliseconds);
            return pcm.Any(v=>v!=0);
        }
        Check(Renders(e1)&&!Renders(e1 with {Attribution=null})&&!Renders(e1 with {Instance=10})&&
            !Renders(e1,committed with {Build="other"})&&!Renders(e1,committed with {RuntimeAdapterFingerprint=new string('A',64)})&&
            Renders(e1 with {Category=Sound.Impact,Attribution=null}),"runtime binding or authored priority");
        // Exercise the file tailer, generation stamping and host-only
        // decoder together, independently of TryReceive calls above.
        using(var cancel=new CancellationTokenSource())
        {
            var live=Reader();
            string path=Path.Combine(root,"session.jsonl");
            var follow=live.FollowNew(path,cancel.Token);
            Emitter[] received=[];
            try
            {
                await File.WriteAllTextAsync(path,Wire(start with {ContextUtcMs=DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()})+"\n");
                for(int n=0;n<200&&received.Length==0&&live.Counts.Rejected==0;n++)
                {await Task.Delay(5);received=live.Drain().ToArray();}
                Check(received.Length==1&&Renders(received[0])&&!live.EffectsAlive(Environment.TickCount64),"live typed observe-only file path");
            }
            finally{cancel.Cancel();try{await follow;}catch(OperationCanceledException){}}
            Check(!Renders(received.Single()),"terminated file reader left a routable scoped lease");
        }
        Console.WriteLine("PASS production typed profiler, pinned detail, structured contradiction, exact saved replay and routing");

        reader=Reader();
        var a=Read(reader,start,100);
        var q=new PendingFeed();
        q.Push(a);
        var changed=Packet(2,2,Phase.Update,level:.01);
        var contrary=relations with {MixerBus="Different layer"};
        q.Push(Read(reader,changed with {Context=changed.Context! with {Relations=contrary}},110));
        var peak=q.Drain()[0];
        var b=Read(reader,Packet(3,3,Phase.Update),140);
        var end=Read(reader,Packet(4,4,Phase.Stop),160);
        Check(q.Coalesced==1&&peak.Level==a.Level&&peak.Milliseconds==100&&!Renders(peak)&&!Renders(b with {Phase=Phase.Start}),
            "coalescing lost peak or restored contradicted committed route");
        string conflictDir=Path.Combine(root,"conflict");
        await Capture(conflictDir,peak,b,end);
        Check((await Retained(conflictDir)) is {MetadataConflict:true,Downsampled:true},"collector dropped coalesced conflict");
        await Capture(conflictDir,e1,e2,stop);
        Check((await Retained(conflictDir)).MetadataConflict,"single-slot eviction erased conflict");
        reader=Reader();
        a=Read(reader,start,100);
        b=Read(reader,Packet(2,2,Phase.Update),130);
        var terminal=Packet(3,3,Phase.Stop);
        end=Read(reader,terminal with {Context=terminal.Context! with {Relations=null}},160);
        Check(!Renders(a)&&!Renders(b with {Phase=Phase.Start})&&Renders(a with {Category=Sound.Impact}),"terminal unavailability did not revoke");
        await Capture(Path.Combine(root,"terminal"),a,b,end);
        Check((await Retained(Path.Combine(root,"terminal"))).MetadataConflict,"terminal loss not sticky");
        reader=Reader();
        a=Read(reader,start with {Context=c with {Relations=null}},100);
        b=Read(reader,Packet(2,2,Phase.Start),130);
        Check(!Renders(a)&&!Renders(b),"late metadata manufactured a complete attribution");
        reader=Reader();
        a=Read(reader,start,100);
        b=Read(reader,Packet(3,3,Phase.Update),130); // missing revision 2 of this same instance
        end=Read(reader,Packet(4,4,Phase.Stop),160);
        Check(!Renders(a)&&!Renders(b with {Phase=Phase.Start})&&
            !Renders(Read(reader,Packet(5,1,Phase.Start,2),180)),
            "a skipped revision or later voice restored conflicted source certainty");
        await Capture(Path.Combine(root,"revision-gap"),a,b,end);
        Check((await Retained(Path.Combine(root,"revision-gap"))).MetadataConflict,
            "a skipped revision disappeared from retained lifecycle evidence");

        // Distinguish a same-source contradiction after Transfer from normal
        // launch closure while the completed observation awaits its writer.
        // This checks the actual collector slot (writer-owned, not a mock).
        var collector=new EffectHistoryCollector();
        EffectHistoryCollector.Slot? completed=null;
        bool Take(EffectHistoryCollector.Slot slot){completed=slot;return true;}
        reader=Reader();
        a=Read(reader,start,100);
        b=Read(reader,Packet(2,2,Phase.Update),130);
        end=Read(reader,Packet(3,3,Phase.Stop),160);
        foreach(var e in new[]{a,b,end})
            collector.Offer([e],e.Milliseconds,Take,game,new(runtime.EngineVersion,runtime.RuntimeVersion,runtime.AdapterFingerprint));
        Check(completed!=null,"collector did not transfer completed source");
        var newContrary=Packet(4,1,Phase.Start,2);
        Read(reader,newContrary with {Context=newContrary.Context! with {Relations=contrary}},180);
        Check(completed!.Materialize().MetadataConflict,"late local conflict lost while completed history awaited writer");
        completed.Release();
        completed=null;
        reader=Reader();
        a=Read(reader,start,100);
        b=Read(reader,Packet(2,2,Phase.Update),130);
        end=Read(reader,Packet(3,3,Phase.Stop),160);
        foreach(var e in new[]{a,b,end})
            collector.Offer([e],e.Milliseconds,Take,game,new(runtime.EngineVersion,runtime.RuntimeVersion,runtime.AdapterFingerprint));
        reader.RevokeRuntimeAuthorization();
        Check(completed!=null&&!completed.Materialize().MetadataConflict,
            "normal launch close incorrectly contaminated completed history");
        completed!.Release();

        Console.WriteLine("PASS coalesced contradiction, terminal loss, revision gap, late metadata and sticky eviction guard");

        reader=Reader();
        var pressure=new PendingFeed();
        for(int i=1;i<=64;i++)Check(pressure.Push(e1 with {Instance=i,Attribution=null}),"bounded queue prefill");
        a=Read(reader,start,100);
        Check(!pressure.Push(a)&&!Renders(a),"queue loss left a routable lease");
        reader=Reader();
        for(int i=1;i<=64;i++)Read(reader,Packet(i,1,Phase.Start,i),100);
        Check(Invalid(Packet(65,1,Phase.Start,65)),"active revision eviction");
        Read(reader,Packet(66,2,Phase.Stop),110);
        Check(Invalid(Packet(67,1,Phase.Start)),"closed revision reused after pressure");
        var fresh=Read(reader,Packet(68,1,Phase.Start,66),120);
        Check(Renders(fresh),"capacity did not recover after Stop");

        const string nonce="0123456789abcdef0123456789abcdef";
        var partial=AuthorizedEventFeed.ForRuntime(game,runtime,launch,EngineFeedPolicy.PartialIsolated,nonce,committed);
        Check(partial.TryRuntimeHealth($$$"""{"HapticBridgeRuntimeHealth":1,"Nonce":"{{{nonce}}}","Sequence":1,"UtcMilliseconds":1000}""",true,100,1000),
            "valid runtime health");
        partial.NoteMeasurement(e1 with {Attribution=null},true);
        Check(!partial.PartialAlive(100),"missing context acquired ownership");
        partial.NoteMeasurement(Read(partial,start,100),true);
        Check(partial.PartialAlive(100),"matched measured source did not acquire authorized lease");
        Read(partial,changed with {Context=changed.Context! with {Relations=contrary}},110);
        Check(!partial.PartialAlive(110),"revoked context retained exclusive ownership");
        reader=Reader();
        a=Read(reader,start,100);
        var late=Packet(2,2,Phase.Start) with {ContextUtcMs=1400};
        Check(!Renders(Read(reader,late,500))&&!Renders(a),"late refresh reacquired certainty");
        reader=Reader();
        a=Read(reader,start,100);
        var legacy=Packet(2,2,Phase.Start) with {Version=3,Context=null,ContextUtcMs=null};
        Check(reader.TryReceive(Wire(legacy),110,1002,out var downgraded)&&downgraded.Attribution is {Available:false}&&
            !Renders(a)&&!Renders(downgraded),"in-voice downgrade restored routing");
        var freshLaunch=Guid.NewGuid();
        var freshScope=RuntimeContextScope.ForLaunch(game,runtime,freshLaunch);
        var reopened=AuthorizedEventFeed.ForRuntime(game,runtime,freshLaunch,EngineFeedPolicy.ObserveOnly);
        Check(!reopened.TryReceive(Wire(start),100,1001,out _),"prior launch replay");
        var validNew=Read(reopened,start with {Context=c with {Scope=freshScope}},100);
        Check(Renders(validNew),"fresh scoped playback failed");
        reopened.RevokeRuntimeAuthorization();
        Check(!Renders(validNew),"revocation left queued certainty");
        reader=Reader();
        a=Read(reader,start,100);
        Check(Invalid(start with {Context=c with {Relations=contrary}})&&!Renders(a),"contradictory duplicate retained authority");
        Console.WriteLine("PASS bounded queue and revision pressure, typed ownership qualification and fallback");

        string evicted=Path.Combine(root,"evicted");
        var directory=Path.Combine(evicted,"cache");
        await Capture(directory,e1,e2,stop);
        var stale=new FakeWorker(Plan(),Proposal(60),activate);
        stale.BeforeAnswer=answer=>{if(answer==activate)File.Delete(Directory.GetFiles(directory,"*.hbeffect").Single());};
        try
        {
            await new Profiler(evicted,game,"",_=>{},()=>stale,capability,observationRoute:ObservationRoute.Engine).Run(default);
            throw new Exception("evicted evidence reached activation");
        }
        catch(IOException error) when(error.Message.Contains("evidence changed during review")){}
        Check(stale.Disposed&&new ProfileStore(evicted).Load(game.Id)==null,"evicted proposal persisted");
        Console.WriteLine("PASS actual profiler rechecks retained source evidence after final review");
        await DiscoveryRefill(Path.Combine(root,"refill"));
    }

    private static async Task TypedMigration(string root)
    {
        var game=MakeGame(Path.Combine(root,"game"));
        const string id="sample.migration";
        var runtime=new RuntimeSourceIdentity(EventAdapter.Generic,game.Build,"Unity AudioSource","ELF x64",
            new string('D',64),"Unity Mono 2022.3.5f1");
        var capability=new Capabilities(true,false,"fixture",false,RuntimeAdapter:runtime);
        var discovery=new EventDiscoveryMetadata("Material scrape","Movement layer",null,true,id);
        var relations=new RuntimeRelations(RuntimeLink.DescriptorArgument,"Audio.MaterialAction","RollOver",null,"Movement layer",null);
        var power=new double[14];power[5]=1;
        var legacy=new Emitter(id,1,Phase.Start,100,Sound.Unknown,.5,1,.4,AuthorizedEventFeed.Provenance(runtime.Adapter),
            Spectrum:power,Discovery:discovery);
        var update=legacy with {Phase=Phase.Update,Milliseconds=130,Level=.5};
        var stop=legacy with {Phase=Phase.Stop,Milliseconds=160,Level=0,Spectrum=null};
        async Task Capture(Emitter[] events)
        {
            await using var cache=new Observations(Path.Combine(root,"cache"),game,captureRoute:ObservationRoute.Engine,runtime:runtime);
            foreach(var e in events)cache.Offer(Bands(),Pcm(),e.Milliseconds,[e],primaryOnly:true);
        }
        await Capture([legacy,update,stop]);
        string Proposal(bool typed)=>typed?JsonSerializer.Serialize(new{tool="classify-discovered",source="Material scrape ["+id+"]",
            category="Bright",certainty="certain",reason="Descriptor and mixer relation accompany a measured rise.",
            sampleFact=new{historyIndex=0,fact="durationMs",value=60}}):
            JsonSerializer.Serialize(new{tool="classify-discovered",source="Material scrape ["+id+"]",category="Bright",certainty="certain",
            reason="Reported source name and distinct mixer bus accompany a measured rise."});
        const string activate="""{"action":"activate"}""";
        var firstWorker=new FakeWorker(Plan(),Proposal(false),activate);
        var first=await new Profiler(root,game,"",_=>{},()=>firstWorker,capability,observationRoute:ObservationRoute.Engine).Run(default);
        Check(first.Classifications!.Single() is {Category:Sound.Bright,RuntimeBinding:null},"legacy migration baseline did not commit");
        Guid launch=Guid.NewGuid();
        var scope=RuntimeContextScope.ForLaunch(game,runtime,launch);
        var reader=AuthorizedEventFeed.ForRuntime(game,runtime,launch,EngineFeedPolicy.ObserveOnly);
        Emitter Read(Emitter e,long rev)
        {
            var packet=new EventPacket(4,runtime.Adapter,rev,id,e.Instance,e.Phase,Sound.Unknown,e.Level,e.Confidence,e.Pan,
                Spectrum:e.Spectrum,Discovery:discovery,Context:new(1,scope,id,e.Instance,rev,relations),ContextUtcMs:1000+rev);
            Check(reader.TryReceive(JsonSerializer.Serialize(packet,SpatialProfile.Options),e.Milliseconds,1000+rev,out var typed),
                "typed migration packet rejected");
            return typed;
        }
        var typedStart=Read(legacy with {Milliseconds=200},1);
        var typedUpdate=Read(update with {Milliseconds=230},2);
        var typedStop=Read(stop with {Milliseconds=260},3);
        await Capture([typedStart,typedUpdate,typedStop]);
        await using(var cache=new Observations(Path.Combine(root,"cache"),game,runtime:runtime))
        {
            var histories=cache.ReadHistories();
            var oldHistory=histories.Single(h=>h.Version==4);
            var newHistory=histories.Single(h=>h.Version==5);
            Check(ProfilingSdk.ReplayLifecycle(first,oldHistory).Peak>100&&newHistory.Complete&&
                DiscoveryEvidenceGate.HasCorroboratingContext(histories,_=>null),"migration fixture did not retain independently routable old history and typed evidence");
        }
        var typedWorker=new FakeWorker(Plan(),Proposal(true),activate);
        var progress=new List<string>();
        SpatialProfile migrated;
        try
        {
            migrated=await new Profiler(root,game,"",progress.Add,()=>typedWorker,capability,observationRoute:ObservationRoute.Engine).Run(default);
        }
        catch(Exception e)
        {
            throw new Exception("same-category migration failed: "+string.Join(" | ",progress),e);
        }
        var mapping=migrated.Classifications!.Single();
        Check(mapping is {Category:Sound.Bright,RuntimeBinding:not null}&&
            migrated.Classify(legacy).Category==Sound.Unknown&&migrated.Classify(typedStart).Category==Sound.Bright,
            "same-category upgrade did not revoke legacy authority and retain exact typed routing");
        await using(var cache=new Observations(Path.Combine(root,"cache"),game,runtime:runtime))
        {
            var history=cache.ReadHistories().Single(h=>h.Version==5);
            var equivalent=first with {Classifications=[mapping]};
            var before=ProfilingSdk.ReplayLifecycle(equivalent,history);
            var after=ProfilingSdk.ReplayLifecycle(migrated,history);
            Check(before.Peak>100&&after.Peak==before.Peak&&after.Rms==before.Rms&&after.EnvelopeError==before.EnvelopeError,
                "same-category scoped migration changed actual digital effect rendering");
        }
        Console.WriteLine("PASS same-category legacy-to-typed migration retains exact measured effect and bars stale legacy authority");
    }

    private static async Task DiscoveryRefill(string root)
    {
        var game=MakeGame(Path.Combine(root,"game"));
        var cap=new Capabilities(true,false,"fixture",false,EventAdapter.OpenAL);
        var power=new double[14];power[2]=1;
        await using(var cache=new Observations(Path.Combine(root,"cache"),game,captureRoute:ObservationRoute.Engine))
        {
            for(int i=0;i<17;i++)
            {
                long t=100*i;
                string key=$"opaque.{i:00}";
                var e=new Emitter(key,i+1,Phase.Start,t,Sound.Unknown,null,.25,i==16?1e-12:.2,
                    "AuthorizedFeed.OpenAL",Spectrum:power,Discovery:new(null,null,null,false,key));
                cache.Offer(Bands(),Pcm(),t,[e],primaryOnly:true);
                cache.Offer(Bands(),Pcm(),t+10,[e with {Phase=Phase.Update,Milliseconds=t+10}],primaryOnly:true);
                cache.Offer(Bands(),Pcm(),t+50,[e with {Phase=Phase.Stop,Milliseconds=t+50,Level=0}],primaryOnly:true);
            }
        }
        var worker=new DiscoveryBudgetWorker(17);
        var first=new Profiler(root,game,"",_=>{},()=>worker,cap,observationRoute:ObservationRoute.Engine);
        var partial=await first.Run(default);
        Check(worker.Completed.Count==16&&worker.Completed.First()=="opaque.16"&&
            first.AbstainedSourceIdentities==16&&first.RemainingObservedSourceIdentities==17,"refill, quiet priority or honest pending count");
        var next=new DiscoveryBudgetWorker(17);
        var second=new Profiler(root,game,"",_=>{},()=>next,cap,observationRoute:ObservationRoute.Engine);
        var result=await second.Run(default);
        Check(next.Completed.Count==1&&!worker.Completed.Overlaps(next.Completed)&&second.AbstainedSourceIdentities==17&&
            second.RemainingObservedSourceIdentities==17&&partial.Classifications!.All(c=>result.Classifications!.Contains(c)),
            "incremental run repeated or dropped reviews or reported abstentions as resolved");
        Console.WriteLine("PASS real profiler refill past twelve, tiny quiet identity, incremental continuation and unresolved abstentions");
    }
}
