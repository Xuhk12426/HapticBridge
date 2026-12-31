using System.Buffers.Binary;
using HapticBridge.Core.Spatial;

internal static class RuntimeEvidenceTests
{
    public static void Run()
    {
        // Independent PCM16 RIFF fixture; FNV expected value generated
        // separately from the C++ runtime hash and fixed here.
        byte[] wave=new byte[48];
        "RIFF"u8.CopyTo(wave);BinaryPrimitives.WriteInt32LittleEndian(wave.AsSpan(4),40);
        "WAVEfmt "u8.CopyTo(wave.AsSpan(8));BinaryPrimitives.WriteInt32LittleEndian(wave.AsSpan(16),16);
        BinaryPrimitives.WriteInt16LittleEndian(wave.AsSpan(20),1);
        BinaryPrimitives.WriteInt16LittleEndian(wave.AsSpan(22),1);
        BinaryPrimitives.WriteInt32LittleEndian(wave.AsSpan(24),48000);
        BinaryPrimitives.WriteInt32LittleEndian(wave.AsSpan(28),96000);
        BinaryPrimitives.WriteInt16LittleEndian(wave.AsSpan(32),2);
        BinaryPrimitives.WriteInt16LittleEndian(wave.AsSpan(34),16);
        "data"u8.CopyTo(wave.AsSpan(36));BinaryPrimitives.WriteInt32LittleEndian(wave.AsSpan(40),4);
        wave[44]=1;wave[45]=2;wave[46]=3;wave[47]=4;
        const string expected="openal.buffer.34a31822f36cec6e";
        if(RuntimeAssetEvidence.FingerprintWave(wave)!=expected)throw new Exception("Runtime PCM fingerprint mismatch");
        if(RuntimeAssetEvidence.FingerprintWave(wave.AsSpan(0,47))!=null)throw new Exception("Truncated WAV accepted");
        wave[20]=3;if(RuntimeAssetEvidence.FingerprintWave(wave)!=null)throw new Exception("Unexpected encoding accepted");wave[20]=1;
        wave[47]=0;if(RuntimeAssetEvidence.FingerprintWave(wave)==expected)throw new Exception("Changed content not detected");wave[47]=4;
        var folder=Path.Combine(Path.GetTempPath(),"hb-runtime-assets-"+Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(folder);
        try{
            var game=new Game("test","test",null,"test"){Folder=folder};
            File.WriteAllBytes(Path.Combine(folder,"impact.wav"),wave);
            if(!RuntimeAssetEvidence.FindOpenAlWavReferences(game,[expected]).TryGetValue(expected,out var name)||name!="impact.wav")throw new Exception("Unique measured content reference lost");
            File.WriteAllBytes(Path.Combine(folder,"different.wav"),wave);
            if(RuntimeAssetEvidence.FindOpenAlWavReferences(game,[expected]).ContainsKey(expected))throw new Exception("Ambiguous content reference accepted");
            var bad=new byte[64];bad[0]=0x7f;bad[1]=(byte)'E';bad[2]=(byte)'L';bad[3]=(byte)'F';bad[4]=2;bad[5]=1;
            using var stream=new MemoryStream(bad);
            var probe=RuntimeAdapterDiscovery.InspectBinary(stream);
            if(probe.Dependencies.Length!=0||probe.RuntimeDetected||probe.ApiAbiVerified||probe.AutomaticExistingGameVerified)throw new Exception("Malformed ELF granted runtime support");
            string fp=new string('A',64);
            var profile=SpatialProfile.Universal.WithAuthorizedEventDefaults() with {GameId=game.Id,Build=game.Build,Route=ProfileRoute.Engine,RuntimeAdapterFingerprint=fp};
            RouteProfiles.Store(folder,ProfileRoute.Engine).Save(game.Id,profile);
            if(RouteProfiles.Load(folder,game,ProfileRoute.Engine,runtimeFingerprint:fp)==null||
                RouteProfiles.Load(folder,game,ProfileRoute.Engine,runtimeFingerprint:new string('B',64))!=null||
                RouteProfiles.Load(folder,game,ProfileRoute.Engine)!=null||
                RouteProfiles.Load(folder,game,ProfileRoute.MixedStereo,runtimeFingerprint:fp)!=null)
                throw new Exception("Runtime profile crossed acquisition or package boundary");
            var identity=new RuntimeSourceIdentity(EventAdapter.Generic,game.Build,"Unity AudioSource","Windows x64",fp,"Unity Mono 2019.4.40f1");
            if(!identity.Matches(game)||(identity with {EngineVersion="Unity Mono 6000.3.6f1"}).Matches(game)||
                identity.Matches(game with {Build="different"}))throw new Exception("Runtime identity accepted incompatible build/version");
            var classified=new EventClassification("unity.clip.hit","AuthorizedFeed.Generic",Sound.Impact,true,fp,"Measured physical source");
            var playable=profile with {Classifications=[classified]};
            if(identity.HasPlayableProfile(game,profile)||!identity.HasPlayableProfile(game,playable)||
                identity.HasPlayableProfile(game,playable with {RuntimeAdapterFingerprint=new string('B',64)})||
                identity.HasPlayableProfile(game,playable with {Classifications=[classified with {Category=Sound.Music}]})||
                identity.HasPlayableProfile(game,playable with {Classifications=[classified with {Provenance="AuthorizedFeed.OpenAL"}]})||
                identity.HasPlayableProfile(game,playable with {Graph=playable.Graph! with {Routes=[..playable.Graph.Routes,
                    new Route(SourceBand.Event,Sound.Any,0,EventId:classified.Id,Suppress:true,EventProvenance:classified.Provenance)]}}))
                throw new Exception("Partial playback may not own output without an exact renderable saved classification");
            var mutedSpecific=playable with {Voices=[..playable.Voices,new Voice(Texture.Impact,0,1,125)],
                Graph=playable.Graph! with {Routes=[..playable.Graph.Routes,new Route(SourceBand.Event,Sound.Impact,
                    playable.Voices.Length,EventId:classified.Id,EventProvenance:classified.Provenance)]}};
            if(identity.HasPlayableProfile(game,mutedSpecific))throw new Exception("Muted specific route cannot qualify using a shadowed category route");
            // Exact host-selected runtime acquisition path, not a manual
            // feed. One usable classification in the profile is necessary
            // but does not authorize unrelated observed positive sources.
            const string nonce="0123456789abcdef0123456789abcdef";
            var bound=classified with {SourceBus="Physical layer"};
            var muted=bound with {Id="unity.clip.muted"};
            var scoped=mutedSpecific with {Classifications=[bound,muted],
                Graph=mutedSpecific.Graph! with {Routes=mutedSpecific.Graph.Routes.Select(r=>r.EventId==classified.Id?r with {EventId=muted.Id}:r).ToArray()}};
            if(!identity.HasPlayableProfile(game,scoped))throw new Exception("Ownership test lacks an independently playable source");
            var feed=AuthorizedEventFeed.ForRuntime(game,identity,Guid.NewGuid(),EngineFeedPolicy.PartialIsolated,nonce,scoped);
            bool Health(AuthorizedEventFeed target,long sequence,long now)
                =>target.TryRuntimeHealth($"{{\"HapticBridgeRuntimeHealth\":1,\"Nonce\":\"{nonce}\",\"Sequence\":{sequence},\"UtcMilliseconds\":1000}}",true,now,1000);
            double[] power=new double[14];power[5]=1;
            void Receive(AuthorizedEventFeed target,string source,string? bus,long sequence,long now,double level=.25,Sound category=Sound.Unknown,double confidence=1)
            {
                var packet=new EventPacket(3,identity.Adapter,sequence,source,sequence,Phase.Start,category,level,confidence,.3,
                    Spectrum:power,Discovery:new(null,bus,null,true,source));
                if(!target.TryReceive(System.Text.Json.JsonSerializer.Serialize(packet,SpatialProfile.Options),now,1000,out var emitter))
                    throw new Exception("Legacy scoped measurement fixture rejected by actual packet receiver");
                target.NoteMeasurement(emitter,true);
            }
            if(!Health(feed,1,100))throw new Exception("Valid scoped heartbeat rejected");
            Receive(feed,bound.Id,"Changed layer",1,100);
            if(feed.PartialAlive(100))throw new Exception("Explicit changed legacy bus acquired unqualified runtime ownership");
            Receive(feed,"unity.clip.unknown","Physical layer",2,110);
            Receive(feed,muted.Id,"Physical layer",3,120);
            Receive(feed,bound.Id,"Physical layer",4,130,level:1e-12);
            if(feed.PartialAlive(130))throw new Exception("Unknown, shadow-muted or below-threshold source acquired runtime ownership");
            Receive(feed,bound.Id,"Physical layer",5,140);
            if(!feed.PartialAlive(140))throw new Exception("Measured exact playable source did not acquire runtime ownership");
            Receive(feed,"unity.clip.unknown","Physical layer",6,600);
            if(!Health(feed,2,700)||!feed.PartialAlive(700)||!feed.PartialAlive(1400)||feed.PartialAlive(1451))
                throw new Exception("Healthy idle ownership or expiry behavior regressed");
            var manual=new AuthorizedEventFeed(identity.Adapter,EngineFeedPolicy.PartialIsolated,nonce);
            if(!Health(manual,1,100))throw new Exception("Manual partial heartbeat rejected");
            Receive(manual,"unity.clip.unclassified","Physical layer",1,100);
            if(!manual.PartialAlive(100))throw new Exception("Manual/unscoped partial behavior changed");
            var observe=AuthorizedEventFeed.ForRuntime(game,identity,Guid.NewGuid(),EngineFeedPolicy.ObserveOnly,playback:scoped);
            Receive(observe,bound.Id,"Physical layer",1,100);
            if(Health(observe,1,100)||observe.PartialAlive(100))throw new Exception("Observe-only acquired ownership");
            var ambient=bound with {Id="unity.clip.ambient",Category=Sound.Ambient};
            var selectedAmbient=profile with {Classifications=[ambient],Graph=profile.Graph! with {Routes=[..profile.Graph.Routes,
                new Route(SourceBand.Event,Sound.Ambient,0,Minimum:.7,EventId:ambient.Id,EventProvenance:ambient.Provenance)]}};
            if(!identity.HasPlayableProfile(game,selectedAmbient))throw new Exception("Explicit ambient selection lost profile eligibility");
            var ambientFeed=AuthorizedEventFeed.ForRuntime(game,identity,Guid.NewGuid(),EngineFeedPolicy.PartialIsolated,nonce,selectedAmbient);
            if(!Health(ambientFeed,1,100))throw new Exception("Explicit ambient heartbeat rejected");
            Receive(ambientFeed,ambient.Id,"Physical layer",1,100,confidence:.4);
            if(ambientFeed.PartialAlive(100))throw new Exception("Explicit ambient confidence gate bypassed");
            Receive(ambientFeed,ambient.Id,"Physical layer",2,110,confidence:.9);
            if(!ambientFeed.PartialAlive(110))throw new Exception("Explicitly selected playable ambient failed ownership");
            Console.WriteLine("PASS exact scoped legacy lease requires matched playable measurement; healthy idle, observe-only and manual behavior preserved");

        }finally{Directory.Delete(folder,true);}
        var sessionOnly=new EventClassification("unity.session.0123456789abcdef0123456789abcdef.00000001",
            "AuthorizedFeed.Generic",Sound.Impact,true,new string('A',64),"Measured physical source");
        if(sessionOnly.Valid()||!(sessionOnly with {Certain=false,Category=Sound.Unknown}).Valid())
            throw new Exception("Session-only source has persistent authority or cannot be retained uncertain");
        Console.WriteLine("PASS runtime asset evidence: fixed independent fingerprint, malformed input, ambiguity, no false import qualification");
    }
}
