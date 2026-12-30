using System.Text.Json;
using HapticBridge.Core.Spatial;

// Replay a separately recorded actual game event stream against the saved
// profile and starting renderer. No model calls, no test labels sent to Qwen.
internal static class GameProfileHoldout
{
    private sealed record Entry(string Id,long Instance,Phase Phase,Sound Category,string Provenance,double Level,double? Pan,double Confidence,double[]? Spectrum,long Receipt,long Render);
    private sealed record Metric(string Id,long Instance,int Blocks,int Peak,double LeftRms,double RightRms);
    private static Metric Render(Entry[] rows,SpatialProfile profile)
    {
        var engine=new SpatialEngine(profile);var output=new short[480];var zero=new short[480];
        long origin=rows.Min(x=>x.Render), end=rows.Max(x=>x.Render);
        if(end-origin>120000)throw new InvalidDataException("Unbounded trace.");
        var queue=rows.GroupBy(x=>(x.Render-origin)/5).ToDictionary(x=>x.Key,x=>x.ToArray());
        double l=0,r=0;int peak=0,blocks=0;
        for(long block=0;block<=(end-origin)/5+80;block++)
        {
            long now=block*5;
            Emitter[] events=queue.TryGetValue(block,out var entries)?entries.Select(e=>new Emitter(e.Id,e.Instance,e.Phase,
                 Math.Clamp(e.Receipt-origin,0,now),e.Category,e.Pan,e.Confidence,e.Level,e.Provenance,Spectrum:e.Spectrum)).ToArray():[];
            engine.Render(zero,output,events,now);
            for(int i=0;i<480;i+=2){int a=output[i],b=output[i+1];l+=(double)a*a;r+=(double)b*b;peak=Math.Max(peak,Math.Max(Math.Abs(a),Math.Abs(b)));}
            blocks++;
        }
        return new(rows[0].Id,rows[0].Instance,blocks,peak,Math.Sqrt(l/(blocks*240)),Math.Sqrt(r/(blocks*240)));
    }
    public static void Run(string root,string executable,string trace,string report)
    {
        var game=Game.Manual(Path.GetFullPath(executable));game.RequireCurrentBuild();
        var store=new ProfileStore(root);var candidate=store.Load(game.Id)??throw new InvalidDataException("No activated profile for actual game.");
        if(candidate.Build!=game.Build)throw new InvalidDataException("Saved profile incompatible with actual game build.");
        using var json=JsonDocument.Parse(File.ReadAllBytes(trace));
        var options=new JsonSerializerOptions{PropertyNameCaseInsensitive=true};
        options.Converters.Add(new System.Text.Json.Serialization.JsonStringEnumConverter(allowIntegerValues:false));
        var entries=json.RootElement.GetProperty("Records").Deserialize<Entry[]>(options)??[];
        if(entries.Length==0||entries.Length>20000||entries.Any(e=>e.Render<e.Receipt||!Enum.IsDefined(e.Phase)||!Enum.IsDefined(e.Category)))
            throw new InvalidDataException("Invalid independent game report.");
        var baseline=SpatialProfile.Universal.WithAuthorizedEventDefaults() with {Strength=candidate.Strength};
        var cases=entries.GroupBy(e=>e.Instance).Where(g=>g.Any(e=>e.Phase==Phase.Start&&e.Spectrum!=null))
            .Select(g=>g.ToArray()).ToArray();
        var measurements=cases.Select(c=>new{Before=Render(c,baseline),After=Render(c,candidate)}).ToArray();
        var lost=measurements.Where(x=>x.Before.Peak>100&&x.After.Peak<x.Before.Peak*.45).ToArray();
        var leakage=measurements.Where(x=>x.Before.RightRms>2*x.Before.LeftRms&&x.Before.Peak>100&&x.After.LeftRms>.8*x.After.RightRms||
          x.Before.LeftRms>2*x.Before.RightRms&&x.Before.Peak>100&&x.After.RightRms>.8*x.After.LeftRms).ToArray();
        var mixedBefore=Render(entries,baseline);var mixedAfter=Render(entries,candidate);
        File.WriteAllText(report,JsonSerializer.Serialize(new{game.Build,TraceDigest=Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(trace))),
            Instances=cases.Length,Lost=lost.Length,DirectionRegressions=leakage.Length,Measurements=measurements,MixedBefore=mixedBefore,MixedAfter=mixedAfter,
            Note="Each source was replayed alone first to avoid mistaking overlap for retention; the same original concurrent trace is replayed separately. Digital comparison only, not physical qualification."},
            new JsonSerializerOptions{WriteIndented=true}));
        Console.WriteLine($"Actual independently recorded holdout: {cases.Length} instances, {lost.Length} lost, {leakage.Length} direction regressions.");
        if(cases.Length==0||lost.Length!=0||leakage.Length!=0)throw new InvalidDataException("Independent actual game holdout failed.");
    }
}
