using HapticBridge.Core.Spatial;
using HapticBridge.Neural;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text.Json;

if (args is ["suspension-check"])
{
    var directory=Directory.CreateTempSubdirectory("NeuralSuspended-");
    try
    {
        var path=Path.Combine(directory.FullName,"active.hbn");
        var sentinel=new byte[]{1,2,3,4};File.WriteAllBytes(path,sentinel);
        var store=new ModelStore(directory.FullName);
        if(store.Open(SpatialProfile.Universal)!=null||!store.Status.Contains("paused")||!File.ReadAllBytes(path).SequenceEqual(sentinel))
            throw new InvalidDataException("Neural suspension must leave installed checkpoints untouched and create no inference session.");
        Console.WriteLine("PASS live neural inference suspended; checkpoint untouched");
    }
    finally {directory.Delete(true);}
}
else if (args is ["install", var path, var digest]) ModelStore.Local.Install(path, digest);
else if (args is ["remove"]) ModelStore.Local.Remove();
else if (args is ["rollback"]) ModelStore.Local.Rollback();
else if (args is ["check", var model]) Checks.Run(ModelStore.Verify(model));
else if (args is ["masks", var mixedPath, var gainsPath, var renderedPath, var settingsPath])
{
    // Validation only. Replay known stem ratios through the unmodified Router.
    var pcm = Read(mixedPath);
    var profile = SpatialProfile.Parse(File.ReadAllText(settingsPath));
    var basis = SpatialProfile.Universal;
    if (new FileInfo(gainsPath).Length != pcm.Length/480*28*sizeof(float))
        throw new InvalidDataException("Wrong mask count");
    var gains = MemoryMarshal.Cast<byte,float>(File.ReadAllBytes(gainsPath)).ToArray();
    if (gains.Any(g=>g is not (>=0 and <=1))) throw new InvalidDataException("Invalid mask");
    var engine = new SpatialEngine(basis with { Strength = profile.Strength,
        Graph = basis.Graph! with { Device = profile.Graph!.Device } }, new Replay(gains));
    var result = new short[pcm.Length];
    for (int i = 0; i < result.Length; i += 480)
        engine.Render(pcm.AsSpan(i,480), result.AsSpan(i,480), default, i/480*5L);
    File.WriteAllBytes(renderedPath, MemoryMarshal.AsBytes(result.AsSpan()));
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
else if (args is ["features", var source, var destination])
{
    var pcm = Read(source);
    using var stream = new FileStream(destination, FileMode.CreateNew, FileAccess.Write);
    var engine = new SpatialEngine(SpatialProfile.Universal, new TraceFeatures(stream));
    short[] output = new short[480];
    for (int i=0; i<pcm.Length; i+=480) engine.Render(pcm.AsSpan(i,480),output);
}
else if (args.Length is 5 or 6 && args[0] is "compare" or "live")
{
    bool live = args[0] == "live";
    var mix = Read(args[1]);
    var clean = Read(args[2]);
    if (mix.Length != clean.Length) throw new InvalidDataException("Reference must be time aligned");
    var modelBytes = ModelStore.Verify(args[3]);
    var dir = Directory.CreateDirectory(args[4]).FullName;
    var metrics = new Dictionary<string,object>();
    var basis = SpatialProfile.Universal;
    var game = args.Length == 6 ? SpatialProfile.Parse(File.ReadAllText(args[5])) : null;
    if (game != null && game.Graph is not { StereoFallback:true, FineSteering:true })
        throw new ArgumentException("Comparison requires a fine-steered V2 static profile");
    if (game != null) basis = basis with { Strength = game.Strength, Graph = basis.Graph! with { Device = game.Graph!.Device } };
    Run("v1", SpatialProfile.Default with { Strength = basis.Strength }, mix);
    Run("v2", basis, mix);
    Run("clean", basis, clean);
    Run("dsp", basis, mix, new Contrast());
    using (var neural = new OnnxMask(modelBytes, live)) Run("neural", basis, mix, neural);
    if (game != null)
    {
        Run("static", game, mix);
        using var combined = new OnnxMask(modelBytes, live);
        Run("combined", game, mix, combined);
    }
    File.WriteAllText(Path.Combine(dir, "benchmark.json"),
        JsonSerializer.Serialize(metrics, new JsonSerializerOptions { WriteIndented = true }));

    void Run(string name, SpatialProfile profile, short[] pcm, ITactileMask? mask = null)
    {
        var onnx = mask as OnnxMask;
        var engine = new SpatialEngine(profile, mask);
        bool paced = mask?.Delayed == true;
        int blocks = pcm.Length/480;
        var ticks = new long[blocks];
        var inference = new long[blocks];
        var jitter = new long[blocks];
        var output = new short[pcm.Length];
        long start = Stopwatch.GetTimestamp();
        long allocated = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < blocks; i++)
        {
            if (paced)
            {
                long deadline = start + i*Stopwatch.Frequency/200;
                while (deadline - Stopwatch.GetTimestamp() > Stopwatch.Frequency/500) Thread.Sleep(1);
                while (Stopwatch.GetTimestamp() < deadline) Thread.SpinWait(32);
                jitter[i] = Stopwatch.GetTimestamp() - deadline;
            }
            long hits = onnx?.Hits ?? 0;
            long t = Stopwatch.GetTimestamp();
            engine.Render(pcm.AsSpan(480*i,480), output.AsSpan(480*i,480), default,
                paced ? Environment.TickCount64 : i*5L);
            ticks[i] = Stopwatch.GetTimestamp()-t;
            if (onnx != null && hits != onnx.Hits) inference[i] = onnx.LastTicks;
        }
        long allocatedBytes = GC.GetAllocatedBytesForCurrentThread()-allocated;
        File.WriteAllBytes(Path.Combine(dir, name+".raw"), MemoryMarshal.AsBytes(output.AsSpan(0, pcm.Length)));
        metrics[name] = new {
            blocks, hits=onnx?.Hits ?? 0, misses=onnx?.Misses ?? 0, failed=onnx?.Failed ?? false,
            delayed= paced, allocatedBytes, blockP50Ms=P(ticks,.5), blockP99Ms=P(ticks,.99),
            inferenceP50Ms=P(inference.Where(t=>t>0),.5), inferenceP99Ms=P(inference.Where(t=>t>0),.99),
            startupOrReset=onnx == null ? 0 : blocks-onnx.Hits-onnx.Misses,
            scheduleP99Ms=paced ? P(jitter,.99) : null
        };
        File.WriteAllLines(Path.Combine(dir,name+".ticks.csv"), new[]{"stopwatch_frequency,block_ticks,accepted_inference_ticks,schedule_lag_ticks"}.Concat(
            ticks.Select((t,i) => $"{Stopwatch.Frequency},{t},{inference[i]},{jitter[i]}")));
        if (onnx?.Failed == true || (!paced && onnx != null && onnx.Hits != blocks))
            throw new InvalidDataException("Inference failed");
    }
}
else throw new ArgumentException(
    "compare|live MIX.raw CLEAN.raw MODEL.onnx DIR [PROFILE.json] | check MODEL.onnx | install MODEL.onnx APPROVED_SHA256 | rollback | remove");

static double? P(IEnumerable<long> ticks, double rank)
{
    var data = ticks.Order().ToArray();
    return data.Length == 0 ? null : data[(int)Math.Ceiling(rank*data.Length)-1]*1000d/Stopwatch.Frequency;
}

static short[] Read(string file)
{
    if (!BitConverter.IsLittleEndian || new FileInfo(file).Length is < 960 or > 115200000)
        throw new InvalidDataException("Expected 5 ms to 10 minutes of 48 kHz S16LE stereo");
    var bytes = File.ReadAllBytes(file);
    if (bytes.Length % 960 != 0) throw new InvalidDataException("Expected integral 5 ms hops");
    return MemoryMarshal.Cast<byte,short>(bytes).ToArray();
}

// Additional deterministic comparator. Stable, spectrally broad beds are
// discounted while preserving fresh per-side attacks and asymmetric evidence.
sealed class Contrast : ITactileMask
{
    public bool Delayed => false;
    private readonly float[] gains = new float[28];
    public void Submit(long sequence, ReadOnlySpan<float> history)
    {
        for (int side=0; side<2; side++)
        {
            int active = 0;
            for (int k=0;k<14;k++)
                if (history[39*42 + k*3 + side] > .001) active++;
            for (int k=0;k<14;k++)
            {
                int j = 39*42 + k*3 + side;
                float level = history[j], floor = level;
                for (int h=1;h<=12;h++) floor = Math.Min(floor, history[j-42*h]);
                bool asymmetric = level > 2*history[j+1-2*side];
                gains[2*k+side] = active < 5 || asymmetric ? 1 :
                    Math.Clamp(1.35f*(level-floor)/Math.Max(level,1e-7f), .15f, 1);
            }
        }
    }
    public bool TryGet(long sequence, Span<float> target) { gains.CopyTo(target); return true; }
}


sealed class TraceFeatures(Stream stream) : ITactileMask
{
    public bool Delayed => false;
    public void Submit(long sequence, ReadOnlySpan<float> history) =>
        stream.Write(MemoryMarshal.AsBytes(history[^42..]));
    public bool TryGet(long sequence, Span<float> gains) => false;
}

sealed class Replay(float[] masks) : ITactileMask
{
    public bool Delayed => false;
    public void Submit(long sequence, ReadOnlySpan<float> history) { }
    public bool TryGet(long sequence, Span<float> gains)
    {
        masks.AsSpan(checked((int)(sequence-1)*28),28).CopyTo(gains);
        return true;
    }
}
