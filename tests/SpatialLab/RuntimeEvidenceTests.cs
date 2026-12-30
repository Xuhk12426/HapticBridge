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
        }finally{Directory.Delete(folder,true);}
        var sessionOnly=new EventClassification("unity.session.0123456789abcdef0123456789abcdef.00000001",
            "AuthorizedFeed.Generic",Sound.Impact,true,new string('A',64),"Measured physical source");
        if(sessionOnly.Valid()||!(sessionOnly with {Certain=false,Category=Sound.Unknown}).Valid())
            throw new Exception("Session-only source has persistent authority or cannot be retained uncertain");
        Console.WriteLine("PASS runtime asset evidence: fixed independent fingerprint, malformed input, ambiguity, no false import qualification");
    }
}
