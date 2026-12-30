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

        }finally{Directory.Delete(folder,true);}
        var sessionOnly=new EventClassification("unity.session.0123456789abcdef0123456789abcdef.00000001",
            "AuthorizedFeed.Generic",Sound.Impact,true,new string('A',64),"Measured physical source");
        if(sessionOnly.Valid()||!(sessionOnly with {Certain=false,Category=Sound.Unknown}).Valid())
            throw new Exception("Session-only source has persistent authority or cannot be retained uncertain");
        Console.WriteLine("PASS runtime asset evidence: fixed independent fingerprint, malformed input, ambiguity, no false import qualification");
    }
}
