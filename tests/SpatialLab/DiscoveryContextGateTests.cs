using HapticBridge.Core.Spatial;

internal static class DiscoveryContextGateTests
{
    private static void Check(bool condition,string message)
    {if(!condition)throw new Exception("Discovery context gate: "+message);}

    public static void Run()
    {
        // Synthetic source identities and measured-point fixtures only.
        // No held-out game category, asset enum or game-specific rule used.
        double[] power=new double[14];power[8]=1;
        EffectPoint Point(int ms,double level)=>new(ms,level,.8,1,power,[1f,0f,-1f],"engine-unit",1);
        EffectHistory History(EventDiscoveryMetadata meta,EffectPoint[]? points=null,bool complete=true)
            =>new(3,Guid.NewGuid(),"fixture","build",null,null,"fixture.source",1,0,Sound.Unknown,
                "AuthorizedFeed.Generic",1000,complete,points??[Point(0,.03),Point(30,.2),Point(70,.02),Point(120,.01)],meta,SessionId:Guid.NewGuid());
        string? NoAsset(EffectHistory _) => null;

        var opaque=History(new("AudioClip Index 42 ID 7",null,"Unity audio object ActorRoot",true));
        Check(DiscoveryEvidenceGate.IdentityOnlyName(opaque.Discovery!.Name),"numeric record tokens treated as descriptive role");
        Check(DiscoveryEvidenceGate.OwnerOrTransportHint(opaque.Discovery.SourceHint),"generic owner presented as event-specific role");
        Check(!DiscoveryEvidenceGate.HasPositiveRoleContext([opaque],NoAsset),"opaque name and shared owner count as positive role evidence");
        Check(DiscoveryEvidenceGate.HasPronouncedSampledPeak([opaque]),"fixture measured interior peak not identified");
        foreach(var category in new[]{Sound.Ambient,Sound.Dialogue,Sound.Music,Sound.Ui})
            Check(DiscoveryEvidenceGate.Rejection(category,"A source-specific measured envelope was examined.",[opaque],NoAsset)!=null,
                $"certain {category} allowed with only numeric name, owner, position and levels");
        Check(DiscoveryEvidenceGate.Rejection(Sound.Unknown,"Source role is not resolved by measured evidence.",[opaque],NoAsset)==null,"uncertainty was blocked");
        Check(DiscoveryEvidenceGate.Rejection(Sound.Impact,"Measured sample pattern and positional evidence examined.",[opaque],NoAsset)==null,
            "this narrow nuisance certainty correction changed the existing physical category gate");

        Check(!DiscoveryEvidenceGate.IdentityOnlyName("Footstep_01.wav"),"descriptive label lost due numeric suffix");
        var authored=History(new("Footstep_01.wav",null,null,true),[Point(0,.001),Point(30,.007),Point(70,.001)]);
        Check(DiscoveryEvidenceGate.HasPositiveRoleContext([authored],NoAsset)&&
            DiscoveryEvidenceGate.Rejection(Sound.Impact,"Measured quiet contact cue with actual authored name.",[authored],NoAsset)==null,
            "quiet descriptive source rejected by new metadata gate");
        var ui=History(new("Menu navigation confirm",null,null,false));
        Check(DiscoveryEvidenceGate.Rejection(Sound.Ui,"Measured signal and authored interface role.",[ui],NoAsset)==null,
            "semantic UI classification refused despite positive role (does not imply tactile exclusion)");
        var ambient=History(new("AssetClip Index 42 ID 7","bus:/master/environment room tone",null,false));
        Check(DiscoveryEvidenceGate.Rejection(Sound.Ambient,"Measured signal and actual unrelated room-tone bus.",[ambient],NoAsset)==null,
            "genuine authored bus evidence rejected");
        foreach(string genericBus in new[]{"Master","bus:/","bus:/Master","SFX"})
            Check(!DiscoveryEvidenceGate.HasPositiveRoleContext([opaque with {Discovery=opaque.Discovery! with {Bus=genericBus}}],NoAsset),
                "generic master bus presented as positive event role");
        Check(DiscoveryEvidenceGate.HasPositiveRoleContext([opaque],_=>"room tone ambience.wav"),"matched descriptive asset evidence rejected");
        Check(!DiscoveryEvidenceGate.HasPositiveRoleContext([opaque],_=>"001.wav"),"numeric asset filename presented as positive role");

        // Detect only the explicit denial of a pronounced sampled point.
        // No classification inferred from the peak, and incomplete/slowly
        // sampled histories cannot establish this contradiction.
        string denial="The sustained sound is lacking any sharp peaks and varies slowly.";
        Check(DiscoveryEvidenceGate.Rejection(Sound.Ambient,denial,[ambient],NoAsset)!=null,
            "certain estimate admitted with a direct contradiction to measured points");
        var flat=History(ambient.Discovery!,[Point(0,.02),Point(30,.023),Point(70,.021)]);
        Check(DiscoveryEvidenceGate.Rejection(Sound.Ambient,denial,[flat],NoAsset)==null,
            "no observed contradiction but narrative was incorrectly vetoed");
        Check(!DiscoveryEvidenceGate.HasPronouncedSampledPeak([opaque with {Complete=false}]),"partial history gave invented certainty");
        var sparse=History(ambient.Discovery!,[Point(0,.03),Point(200,.2),Point(500,.02)]);
        Check(!DiscoveryEvidenceGate.HasPronouncedSampledPeak([sparse]),"sparse sample gap overclaimed a measured sharp peak");
        Check(DiscoveryEvidenceGate.Rejection(Sound.Impact,"Not enough audio samples to establish precise attack shape.",[opaque],NoAsset)==null,
            "uncertain attack statement misread as a direct denial");

        // Manual/authored categories go straight through the deterministic
        // renderer: this gate is invoked only for new discovered decisions.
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
        Console.WriteLine("PASS opaque discovery role certainty, measured-peak contradiction and unchanged authored category routing");
    }
}
