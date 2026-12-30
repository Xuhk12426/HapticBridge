using HapticBridge.Core.Spatial;
using System.Text.Json;

internal static class DiscoveryContextGateTests
{
    private static void Check(bool condition,string message)
    {if(!condition)throw new Exception("Discovery context gate: "+message);}

    public static void Run()
    {
        double[] power=new double[14];power[8]=1;
        EffectPoint Point(int ms,double level)=>new(ms,level,.8,1,power,[1f,0f,-1f],"engine-unit",1);
        EffectHistory History(EventDiscoveryMetadata meta,EffectPoint[]? points=null,bool complete=true)
            =>new(3,Guid.NewGuid(),"fixture","build",null,null,"fixture.source",1,0,Sound.Unknown,
                "AuthorizedFeed.Generic",1000,complete,points??[Point(0,.03),Point(30,.2),Point(70,.02),Point(120,.01)],meta,SessionId:Guid.NewGuid());
        string? NoAsset(EffectHistory _) => null;
        JsonElement Claim(int history,string fact,double value)=>JsonSerializer.SerializeToElement(new{historyIndex=history,fact,value});

        var opaque=History(new("AudioClip Index 42 ID 7",null,"Unity audio object ActorRoot",true));
        Check(DiscoveryEvidenceGate.IdentityOnlyName(opaque.Discovery!.Name),"numeric record tokens treated as descriptive role");
        Check(DiscoveryEvidenceGate.OwnerOrTransportHint(opaque.Discovery.SourceHint),"generic owner presented as event-specific role");
        Check(!DiscoveryEvidenceGate.HasCorroboratingContext([opaque],NoAsset),"opaque identity/owner/position/energy treated as corroborating context");
        var alone=History(new("Footstep_01.wav",null,null,true));
        Check(!DiscoveryEvidenceGate.IdentityOnlyName(alone.Discovery!.Name)&&!DiscoveryEvidenceGate.HasCorroboratingContext([alone],NoAsset),
            "single descriptive name wrongly establishes context");
        var duplicate=History(new("Footstep_01.wav","bus:/Footstep_01","Footstep_01",true));
        Check(!DiscoveryEvidenceGate.HasCorroboratingContext([duplicate],NoAsset),"duplicate role labels counted as distinct corroboration");
        var generic=History(new("runtime source","bus:/Effects","metadata fixture",true));
        Check(!DiscoveryEvidenceGate.HasCorroboratingContext([generic],NoAsset),"two generic fields counted as role evidence");
        var authored=History(new("Footstep_01.wav","Locomotion contact",null,true),[Point(0,.001),Point(30,.007),Point(70,.001)]);
        Check(DiscoveryEvidenceGate.HasCorroboratingContext([authored],NoAsset),"quiet source with independent authored channels rejected");
        var ui=History(new("Menu navigation confirm","Interface selection",null,false));
        Check(DiscoveryEvidenceGate.HasCorroboratingContext([ui],NoAsset),"available UI role context confused with tactile relevance");
        var ambient=History(new("room tone", "bus:/master/environment background",null,false));
        Check(DiscoveryEvidenceGate.HasCorroboratingContext([ambient],NoAsset),"distinct authored role channels not available");
        foreach(string genericBus in new[]{"Master","bus:/","bus:/Master","SFX","Group01","Channel02","group_19/channel-4","bus:/Root/Group07"})
            Check(!DiscoveryEvidenceGate.HasCorroboratingContext([opaque with {Discovery=opaque.Discovery! with {Bus=genericBus}}],NoAsset),
                "generic master bus presented as positive event role");
        Check(!DiscoveryEvidenceGate.HasCorroboratingContext([opaque],_=>"room tone ambience.wav"),"single exact asset label treated as definitive semantic context");
        Check(DiscoveryEvidenceGate.HasCorroboratingContext([opaque with {Discovery=opaque.Discovery! with{Bus="environment background"}}],_=>"room tone ambience.wav"),
            "opaque ID with exact asset relation and actual different bus lost");
        Check(!DiscoveryEvidenceGate.HasCorroboratingContext([opaque],_=>"001.wav"),"numeric asset filename presented as positive role");

        var zeroMeasured=authored with{Points=[Point(0,0),Point(30,0)]};
        var tinyMeasured=authored with{Points=[Point(0,0),Point(30,1e-12)]};
        Check(!DiscoveryEvidenceGate.HasPositiveSpectrum(zeroMeasured)&&
            !DiscoveryEvidenceGate.HasMeasuredLifecycle([zeroMeasured,zeroMeasured]),
            "zero-level normalized spectrum treated as measured physical evidence");
        Check(DiscoveryEvidenceGate.HasMeasuredLifecycle([tinyMeasured]),"true quiet positive spectrum rejected");
        var noPower=tinyMeasured with{Points=[Point(0,0),Point(30,1e-12) with{Spectrum=new double[14]}]};
        Check(!DiscoveryEvidenceGate.HasMeasuredLifecycle([noPower]),"invalid zero power distribution treated as measured");
        var lateContext=authored with{Discovery=authored.Discovery! with{SourceHint="original surface contact"}};
        Check(!DiscoveryEvidenceGate.HasMetadataConflict([authored,lateContext]),"late genuinely new context treated as contradiction");
        var contraryBus=authored with{Discovery=authored.Discovery! with{Bus="interface navigation"}};
        var contraryHint=lateContext with{Discovery=lateContext.Discovery! with{SourceHint="different authored context"}};
        Check(DiscoveryEvidenceGate.HasMetadataConflict([authored,contraryBus])&&
            !DiscoveryEvidenceGate.HasCorroboratingContext([authored,contraryBus],NoAsset),
            "distinct explicit bus histories combined as corroboration");
        Check(DiscoveryEvidenceGate.HasMetadataConflict([lateContext,contraryHint])&&
            !DiscoveryEvidenceGate.HasCorroboratingContext([lateContext,contraryHint],NoAsset),
            "distinct explicit source hints combined as corroboration");

        // Structured claims only: no subjective peak/shape conclusion, no
        // prose parsing (including quoted or negated text), no absolute
        // floor. Exact source-local facts can be cited without inventing
        // what happened between samples.
        Check(DiscoveryEvidenceGate.MatchesClaim([opaque],Claim(0,"peakOffsetMs",30)),"actual sampled peak offset rejected");
        Check(!DiscoveryEvidenceGate.MatchesClaim([opaque],Claim(0,"peakOffsetMs",70)),"contradictory offset admitted");
        Check(!DiscoveryEvidenceGate.MatchesClaim([opaque],Claim(0,"peakLevel",0)),"contradictory peak level admitted");
        Check(DiscoveryEvidenceGate.MatchesClaim([opaque],Claim(0,"maxSampleGapMs",50)),"actual sample gap rejected");
        Check(DiscoveryEvidenceGate.MatchesClaim([opaque],Claim(0,"firstToPeak",.15)),"displayed ratio rejected");
        var smoothSparse=History(ambient.Discovery!,[Point(0,.03),Point(200,.2),Point(500,.02)]);
        Check(DiscoveryEvidenceGate.MatchesClaim([smoothSparse],Claim(0,"peakOffsetMs",200))&&
            DiscoveryEvidenceGate.MatchesClaim([smoothSparse],Claim(0,"maxSampleGapMs",300)),"sparse smooth hump facts lost");
        Check(!DiscoveryEvidenceGate.MatchesClaim([smoothSparse],Claim(0,"maxSampleGapMs",20)),"unmeasured dense waveform invented");
        var tiny=History(ambient.Discovery!,[Point(0,1e-12),Point(30,3e-12),Point(70,1e-12)]);
        Check(DiscoveryEvidenceGate.MatchesClaim([tiny],Claim(0,"peakLevel",3e-12))&&
            !DiscoveryEvidenceGate.MatchesClaim([tiny],Claim(0,"peakLevel",0)),"tiny measured positives were treated as zero");
        var multiple=new[]{smoothSparse,opaque};
        Check(DiscoveryEvidenceGate.MatchesClaim(multiple,Claim(0,"sampleCount",4))&&
            DiscoveryEvidenceGate.MatchesClaim(multiple,Claim(1,"sampleCount",3))&&
            !DiscoveryEvidenceGate.MatchesClaim(multiple,Claim(1,"peakOffsetMs",30)),"facts cross-attributed between histories");
        Check(!DiscoveryEvidenceGate.MatchesClaim(multiple,Claim(4,"peakLevel",.2)),"unexposed history index admitted");

        // Manual/authored categories still go straight through the renderer.
        var profile=SpatialProfile.Universal.WithAuthorizedEventDefaults();
        var renderer=new SpatialEngine(profile with {Graph=profile.Graph! with{StereoFallback=false}});
        var zero=new short[480];var output=new short[480];
        var known=new Emitter("known.source",10,Phase.Start,100,Sound.Impact,1,1,.4,"AuthorizedFeed.Generic",
            Spectrum:power,Discovery:opaque.Discovery);
        renderer.Render(zero,output,[known],100);
        Check(output.Any(x=>x!=0),"existing authored Impact route no longer renders opaque metadata");
        renderer=new SpatialEngine(profile with {Graph=profile.Graph! with{StereoFallback=false}});
        renderer.Render(zero,output,[known with {Category=Sound.Dialogue}],100);
        Check(output.All(x=>x==0),"existing authored dialogue behavior changed");
        renderer=new SpatialEngine(profile with {Graph=profile.Graph! with{StereoFallback=false}});
        renderer.Render(zero,output,[known with {Category=Sound.Ui}],100);
        Check(output.All(x=>x==0),"old sealed synthesized UI output policy changed unexpectedly");
        Console.WriteLine("PASS corroborating discovery provenance, exact source-local sample facts and unchanged authored routing");
    }
}
