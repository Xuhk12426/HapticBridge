using HapticBridge.Core.Spatial;
using System.Runtime.InteropServices;

// Research-only CLI: exact deterministic renderer/observation bridge, no model store or inference.
// Research pipe only. Each request carries a reset flag and 240 stereo PCM16
// frames. Reply with the matching rendered block, with no device or playback.
if (args is ["reference-pipe", var pipeProfile])
{
    if (!BitConverter.IsLittleEndian) throw new PlatformNotSupportedException();
    var profile = SpatialProfile.Parse(File.ReadAllText(pipeProfile));
    var basis = SpatialProfile.Universal;
    var settings = basis with { Strength = profile.Strength,
        Graph = basis.Graph! with { Device = profile.Graph!.Device } };
    using var inputPipe = Console.OpenStandardInput();
    using var outputPipe = Console.OpenStandardOutput();
    var pcm = new short[480];
    var rendered = new short[480];
    var engine = new SpatialEngine(settings);
    long tick = 0;
    while (true)
    {
        int flag = inputPipe.ReadByte();
        if (flag == -1) break;
        if (flag == 1)
        {
            engine = new SpatialEngine(settings);
            tick = 0;
        }
        else if (flag != 0) throw new InvalidDataException("Invalid reset flag");
        inputPipe.ReadExactly(MemoryMarshal.AsBytes(pcm.AsSpan()));
        engine.Render(pcm, rendered, default, tick);
        tick += 5;
        outputPipe.Write(MemoryMarshal.AsBytes(rendered.AsSpan()));
        outputPipe.Flush();
    }
}
else if (args is ["tactile-observe" or "semantic-observe", var obsInput, var evidencePath, var obsProfile])
{
    var data=Read(obsInput); var profile=SpatialProfile.Parse(File.ReadAllText(obsProfile));
    var settings=SpatialProfile.Universal with { Strength=profile.Strength,
        Graph=SpatialProfile.Universal.Graph! with { Device=profile.Graph!.Device } };
    var evidence=new double[data.Length/480*TactileEvidence.Length];
    int evidenceHops=args[0]=="semantic-observe"?160:100;
    if(args[0]=="semantic-observe" && data.Length%(480*evidenceHops)!=0)throw new InvalidDataException("Incomplete evidence clip");
    for(int start=0;start<data.Length;start+=480*evidenceHops)
    {
        var engine=new SpatialEngine(settings);
        for(int i=start;i<Math.Min(data.Length,start+480*evidenceHops);i+=480)
            engine.ObserveTactile(data.AsSpan(i,480),evidence.AsSpan(i/480*TactileEvidence.Length,TactileEvidence.Length));
    }
    File.WriteAllBytes(evidencePath,MemoryMarshal.AsBytes(evidence.AsSpan()));
}
else if (args is ["tactile-render" or "tactile-redistribute" or "tactile-render-profile" or "semantic-render" or "semantic-redistribute" or "semantic-adjacent", var predictedPath, var observedPath, var tactileOutput, var tactileProfile])
{
    var profile=SpatialProfile.Parse(File.ReadAllText(tactileProfile));
    // Profile choice is independent of the prediction.
    var settings=args[0]=="tactile-render-profile"?profile:SpatialProfile.Universal with { Strength=profile.Strength,
        Graph=SpatialProfile.Universal.Graph! with { Device=profile.Graph!.Device } };
    var predicted=MemoryMarshal.Cast<byte,double>(File.ReadAllBytes(predictedPath)).ToArray();
    var observed=observedPath=="-"?null:MemoryMarshal.Cast<byte,double>(File.ReadAllBytes(observedPath)).ToArray();
    if(predicted.Length%TactileEvidence.Length!=0 || observed!=null&&observed.Length!=predicted.Length)
        throw new InvalidDataException("Invalid tactile frame data");
    int n=predicted.Length/TactileEvidence.Length;var output=new short[n*480];
    var bounded=new double[TactileEvidence.Length];
    bool semantic=args[0] is "semantic-render" or "semantic-redistribute" or "semantic-adjacent";
    int tactileHops=semantic?160:100;
    if(semantic && n%tactileHops!=0)throw new InvalidDataException("Incomplete tactile clip");
    for(int start=0;start<n;start+=tactileHops)
    {
        var engine=new SpatialEngine(settings);
        for(int i=start;i<Math.Min(n,start+tactileHops);i++)
        {
            var v=predicted.AsSpan(i*TactileEvidence.Length,TactileEvidence.Length);
            if(observed!=null) {
                var m=observed.AsSpan(i*TactileEvidence.Length,TactileEvidence.Length);
                if(args[0]=="semantic-adjacent")TactileEvidence.BoundAdjacent(v,m,bounded);
                else TactileEvidence.Bound(v,m,bounded,args[0] is "tactile-redistribute" or "semantic-redistribute");
                engine.RenderTactile(bounded,output.AsSpan(i*480,480));
            } else engine.RenderTactile(v,output.AsSpan(i*480,480));
        }
    }
    File.WriteAllBytes(tactileOutput,MemoryMarshal.AsBytes(output.AsSpan()));
}
else if (args is ["reference" or "reference-clips" or "reference-profile-clips" or "semantic-reference", var input, var outputPath, var profilePath])
{
    // Freeze eligibility on clean unmasked V2 before adding distractors or opening a model.
    var profile = SpatialProfile.Parse(File.ReadAllText(profilePath));
    var basis = SpatialProfile.Universal;
    var settings = args[0]=="reference-profile-clips"?profile:basis with { Strength = profile.Strength,
        Graph = basis.Graph! with { Device = profile.Graph!.Device } };
    var sourcePcm = Read(input);
    var result = new short[sourcePcm.Length];
    // Fixed 500 ms diagnostic scenes start with fresh renderer history.
    // The ordinary reference command still plays a single continuous stream.
    int length=args[0]=="semantic-reference"?480*160:args[0]!="reference"?480*100:sourcePcm.Length;
    if (sourcePcm.Length % length != 0) throw new InvalidDataException("Incomplete reference clip");
    for (int start = 0; start < sourcePcm.Length; start += length)
    {
        var engine = new SpatialEngine(settings);
        for (int i = 0; i < length; i += 480)
            engine.Render(sourcePcm.AsSpan(start+i,480), result.AsSpan(start+i,480), default, i/480*5L);
    }
    File.WriteAllBytes(outputPath, MemoryMarshal.AsBytes(result.AsSpan()));
}
else if (args is ["tactile-bound", var predictionPath, var mixturePath, var boundedPath, var boundMode])
{
    var p=MemoryMarshal.Cast<byte,double>(File.ReadAllBytes(predictionPath)).ToArray();
    var m=MemoryMarshal.Cast<byte,double>(File.ReadAllBytes(mixturePath)).ToArray();
    if(p.Length==0||p.Length!=m.Length||p.Length%TactileEvidence.Length!=0)
        throw new InvalidDataException("Invalid guard frames");
    if(boundMode is not ("per-band" or "bank" or "adjacent"))throw new ArgumentException("Invalid guard mode");
    var output=new double[p.Length];
    for(int i=0;i<p.Length;i+=TactileEvidence.Length)
    {
        var pp=p.AsSpan(i,TactileEvidence.Length);var mm=m.AsSpan(i,TactileEvidence.Length);
        var o=output.AsSpan(i,TactileEvidence.Length);
        if(boundMode=="adjacent")TactileEvidence.BoundAdjacent(pp,mm,o);
        else TactileEvidence.Bound(pp,mm,o,boundMode=="bank");
    }
    File.WriteAllBytes(boundedPath,MemoryMarshal.AsBytes(output.AsSpan()));
}
else if (args is ["tactile-alias-check"])
{
    var p=new double[TactileEvidence.Length];var m=new double[TactileEvidence.Length];
    try { TactileEvidence.Bound(p,m,m); throw new InvalidOperationException("Aliased observed evidence accepted"); }
    catch(ArgumentException) {}
    try { TactileEvidence.BoundAdjacent(p,m,p); throw new InvalidOperationException("Aliased prediction accepted"); }
    catch(ArgumentException) {}
}
else if (args is ["renderer-check"]) Checks.Run();
else throw new ArgumentException("Reference, tactile observation/replay/guard; renderer-check. Legacy model commands are retired.");

static short[] Read(string file)
{
    if (!BitConverter.IsLittleEndian || new FileInfo(file).Length is < 960 or > 115200000)
        throw new InvalidDataException("Expected 5 ms to 10 minutes of 48 kHz S16LE stereo");
    var bytes = File.ReadAllBytes(file);
    if (bytes.Length % 960 != 0) throw new InvalidDataException("Expected integral 5 ms hops");
    return MemoryMarshal.Cast<byte,short>(bytes).ToArray();
}
