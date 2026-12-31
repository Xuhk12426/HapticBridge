using System.Text.Json;
using HapticBridge.Core.Spatial;

internal static class IntentionalUiCueTests
{
    private static void Check(bool good,string message){if(!good)throw new InvalidOperationException("Intentional UI: "+message);}
    private static void Invalid(SpatialProfile p,string why)
    {try{p.Validate();}catch(InvalidDataException){return;}throw new InvalidOperationException("Intentional UI invalid profile accepted: "+why);}
    internal static void Run()
    {
        const string id="menu.confirm", provenance="AuthorizedFeed.Generic", game="fixture-game",build="fixture-build";
        string hash=new('A',64); double[] spectrum=new double[14];spectrum[6]=1;
        var metadata=new EventDiscoveryMetadata("Menu Confirm","Interface Selection",null,false);
        var row=new EventClassification(id,provenance,Sound.Ui,true,hash,"Independently selected intentional confirmation feedback",SourceName:metadata.Name,SourceBus:metadata.Bus);
        var basis=SpatialProfile.Universal.WithAuthorizedEventDefaults();
        var route=new Route(SourceBand.Event,Sound.Ui,0,.5,1,22,id,.002,EventProvenance:provenance,IntentionalUiEvidence:hash);
        var p=basis with {GameId=game,Build=build,Route=ProfileRoute.Engine,Classifications=[row],Graph=basis.Graph! with {StereoFallback=false,Routes=[..basis.Graph!.Routes,route]}};
        p.Validate();
        var cue=new Emitter(id,1,Phase.Start,0,Sound.Unknown,null,.25,.01,provenance,Spectrum:spectrum,Discovery:metadata);
        var zero=new short[480];
        short[] Render(SpatialProfile profile,params Emitter[] events)
        {var output=new short[480];new SpatialEngine(profile).Render(zero,output,events,0);return output;}
        static int Peak(short[] output,int channel)=>output.Where((_,n)=>n%2==channel).Max(x=>Math.Abs((int)x));
        static bool Silent(short[] output)=>output.All(x=>x==0);
        var weak=Render(p,cue);var stronger=Render(p,cue with {Id="actual.hit",Category=Sound.Impact,Level=.35});
        Check(Peak(weak,0)>0&&Peak(weak,0)==Peak(weak,1)&&Peak(weak,0)<Peak(stronger,0),"measured quiet cue is centered and naturally weaker");
        Check(weak.SequenceEqual(Render(p,cue with {Category=Sound.Ui})),"authored UI and scoped discovered UI use identical rendering");
        var right=Render(p,cue with {Pan=1,Confidence=1});
        Check(Peak(right,0)==0&&Peak(right,1)>0,"preserve actually known direction");
        var without=p with {Graph=p.Graph! with {Routes=[..basis.Graph!.Routes,route with {IntentionalUiEvidence=null}]}};
        var wildcard=without with {Graph=without.Graph! with {Routes=[..without.Graph!.Routes,new Route(SourceBand.Event,Sound.Any,0)]}};
        Check(Silent(Render(without,cue))&&Silent(Render(wildcard,cue))&&Silent(Render(wildcard,cue with {Category=Sound.Ui})),"legacy and wildcard UI remain silent");
        Check(!JsonSerializer.Serialize(without,SpatialProfile.Options).Contains("IntentionalUiEvidence"),"legacy serialization remains unchanged");
        Check(weak.SequenceEqual(Render(SpatialProfile.Parse(JsonSerializer.Serialize(p,SpatialProfile.Options)),cue)),"explicit marker survives parsing and persistence");
        foreach(var denied in new[]{cue with {Category=Sound.Dialogue},cue with {Category=Sound.Music},cue with {Id="other.menu",Category=Sound.Ui},
            cue with {Category=Sound.Ui,Provenance="AuthorizedFeed.OpenAL"},cue with {Discovery=metadata with {Name="Contrary audio"}},
            cue with {Discovery=metadata with {Bus="Music"}},cue with {Discovery=null},cue with {Discovery=metadata with {Bus=null}},cue with {Spectrum=null},cue with {Level=0},cue with {Level=.001},cue with {Milliseconds=-101}})
            Check(Silent(Render(p,denied)),"unrelated, mismatched, stale, unmeasured or too weak input emitted");
        Check(RuntimeSourceIdentity.HasPlayableRoute(p,id,provenance,Sound.Ui,.01,.25)&&
            !RuntimeSourceIdentity.HasPlayableRoute(without,id,provenance,Sound.Ui,.01,.25)&&
            !RuntimeSourceIdentity.HasPlayableRoute(p,id,provenance,Sound.Ui,.001,.25)&&
            !RuntimeSourceIdentity.HasPlayableRoute(p,"other.menu",provenance,Sound.Ui,.01,.25),"prospective and actual route eligibility agree");
        var suppressed=p with {Graph=p.Graph! with {Routes=[..p.Graph!.Routes,new Route(SourceBand.Event,Sound.Any,0,EventId:id,Suppress:true,EventProvenance:provenance)]}};
        Check(Silent(Render(suppressed,cue))&&!RuntimeSourceIdentity.HasPlayableRoute(suppressed,id,provenance,Sound.Ui,.01,.25),"explicit suppression wins");
        Invalid(p with {Route=ProfileRoute.MixedStereo},"mixed route");
        Invalid(p with {Graph=p.Graph! with {StereoFallback=true,PreferAuthorizedEffects=false}},"legacy hybrid route");
        Invalid(p with {Classifications=[]},"unvalidated source");
        Invalid(p with {Classifications=[row with {Evidence=new string('B',64)}]},"changed evidence needs new selection");
        Invalid(p with {Classifications=[row with {SourceBus=null}]},"name alone");
        Invalid(p with {Classifications=[row with {SourceBus=null,SourceRoleHint="Unity audio object DaggerfallUI"}]},"generic owner hint");
        ProfilingSdk.ValidateObservedEvents(p,without,[new Sample("menu",new Feature[4],zero,cue)]);
        Invalid(p with {Graph=p.Graph! with {Routes=[..p.Graph!.Routes,route with {AttackMs=2}]}},"duplicated intentional route");
        foreach(var bad in new[]{route with {EventId=null},route with {EventProvenance=null},route with {Match=Sound.Any},route with {Match=Sound.Dialogue},route with {Source=SourceBand.Low},route with {Suppress=true}})
            Invalid(p with {Graph=p.Graph! with {Routes=[..basis.Graph!.Routes,bad]}},"specific route contract");
        var overlap=Render(p,cue with {Pan=-1,Confidence=1},cue with {Id="actual.hit",Instance=2,Category=Sound.Impact,Level=.35,Pan=1,Confidence=1});
        Check(Peak(overlap,0)>0&&Peak(overlap,1)>Peak(overlap,0),"concurrent physical and menu cue retain independent grips");
        var renderer=new SpatialEngine(p);var pcm=new short[480];
        renderer.Render(zero,pcm,Enumerable.Range(1,32).Select(i=>cue with {Instance=i,Pan=-1,Confidence=1}).ToArray(),0);
        renderer.Render(zero,pcm,[cue with {Id="actual.hit",Instance=33,Category=Sound.Impact,Pan=1,Confidence=1,Level=.35,Milliseconds=5}],5);
        Check(Peak(pcm,1)>0,"physical activity reclaims an interface slot at bounded capacity");
        renderer=new SpatialEngine(p);renderer.Render(zero,pcm,[cue],0);
        renderer.Render(zero,pcm,[cue with {Phase=Phase.Stop,Level=0,Spectrum=null,Milliseconds=5}],5);
        for(int t=10;t<=300;t+=5)renderer.Render(zero,pcm,[],t);
        Check(Silent(pcm),"stop permits normal envelope release, no persistent vibration");
        var sessionProfile=p with {Graph=p.Graph! with {StereoFallback=true,PreferAuthorizedEffects=true}};
        var session=new SpatialSessionRenderer(sessionProfile,SpatialProfile.Universal);
        session.Render(zero,pcm,[cue],0,false);Check(Silent(pcm),"fallback cannot synthesize isolated cue");
        var unrelated=Enumerable.Repeat((short)12000,480).ToArray();
        session.Render(unrelated,pcm,[cue],5,true);Check(pcm.SequenceEqual(Render(p,cue)),"exclusive engine cue ignores listening PCM");
        var fingerprint=new string('C',64);var context=new RuntimeContext(1,new(game,build,EventAdapter.Generic,fingerprint,Guid.NewGuid()),id,1,1,
            new(RuntimeLink.DescriptorArgument,"MenuAction","Confirm","Menu.Select","Interface Selection","View"));
        var lease=new ContextLease();var receipt=new ContextReceipt(context,context.Binding(metadata),lease);
        var bound=p with {RuntimeAdapterFingerprint=fingerprint,Classifications=[row with {RuntimeBinding=receipt.Binding,ContextEvidence=new string('D',32)}]};
        bound.Validate();
        Check(!Silent(Render(bound,cue with {Attribution=receipt}))&&Silent(Render(bound,cue))&&
            Silent(Render(bound,cue with {Attribution=receipt,Instance=2})),"runtime binding exact live identity");
        lease.Revoke();Check(Silent(Render(bound,cue with {Attribution=receipt})),"revoked source cannot render");
        // Real authorized packet decoder + ownership lease, not a synthetic
        // boolean. Still a controlled adapter contract, not a gameplay claim.
        var actualGame=new Game(game,"Fixture",null,build);
        var runtime=new RuntimeSourceIdentity(EventAdapter.Generic,build,"Unity AudioSource","ELF x64",fingerprint,"Unity Mono 2019.4.40f1");
        var launch=Guid.NewGuid();var scope=RuntimeContextScope.ForLaunch(actualGame,runtime,launch);
        var discovery=metadata with {StableIdentity=id};context=context with {Scope=scope};
        var scopedProfile=bound with {Classifications=[row with {RuntimeBinding=context.Binding(discovery),ContextEvidence=new string('D',32)}]};
        const string nonce="0123456789abcdef0123456789abcdef";
        var feed=AuthorizedEventFeed.ForRuntime(actualGame,runtime,launch,EngineFeedPolicy.PartialIsolated,nonce,scopedProfile);
        Check(feed.TryRuntimeHealth($$$"""{"HapticBridgeRuntimeHealth":1,"Nonce":"{{{nonce}}}","Sequence":1,"UtcMilliseconds":1000}""",true,100,1000),"valid health alone");
        feed.NoteMeasurement(cue with {Milliseconds=100},true);
        Check(!feed.PartialAlive(100),"unbound UI cannot acquire isolated ownership");
        var packet=new EventPacket(4,EventAdapter.Generic,1,id,1,Phase.Start,Sound.Unknown,.01,.25,null,
            Spectrum:spectrum,Discovery:discovery,Context:context,ContextUtcMs:1000);
        Check(feed.TryReceive(JsonSerializer.Serialize(packet,SpatialProfile.Options),100,1000,out var observed),"exact controlled typed cue decoded");
        feed.NoteMeasurement(observed,true);
        Check(feed.PartialAlive(100),"exact measured UI cue receives the same scoped ownership lease");
        feed.RevokeRuntimeAuthorization();Check(!feed.PartialAlive(105)&&Silent(Render(scopedProfile,observed with {Milliseconds=0})),"runtime shutdown revokes authority and output");
        Console.WriteLine("PASS intentional UI cue digital weak/strong, scope, legacy, suppression, overlap, capacity, stop, exclusive fallback and runtime binding (controlled only)");
    }
}
