using System.Diagnostics;
using System.Text.Json;

namespace HapticBridge.Core.Spatial;

public static class Validation
{
    public static string Check(SpatialProfile candidate,SpatialProfile baseline)
    {
        candidate.Validate();
        var neutral=candidate with {Strength=.35};
        var before=ProfileLab.Replay(baseline with {Strength=.35});
        var after=ProfileLab.Replay(neutral);
        if(after.Attack<Math.Max(50,before.Attack*.7))throw new InvalidDataException("Weak attack. Preserve Low impact, lower threshold or shorten attack.");
        if(after.Leakage>.08)throw new InvalidDataException("Right leakage on hard left. Restore stereo and width.");
        if(after.Tail>Math.Max(900,before.Tail*1.15))throw new InvalidDataException("Excess sustained RMS. Increase engine threshold.");
        var engine=new SpatialEngine(neutral);
        short[] x=new short[480], y=new short[480];
        double l=0,r=0;
        for(int b=0;b<12;b++)
        {
            for(int i=0;i<240;i++)x[i*2+1]=(short)(9300*Math.Sin(Math.Tau*(b*240+i)*83/48000));
            engine.Render(x,y);
            for(int i=0;i<480;i+=2){l+=Math.Abs((int)y[i]);r+=Math.Abs((int)y[i+1]);}
        }
        if(r<10000||l>r*.3)throw new InvalidDataException("Lost right-hand attack on held-out 83 Hz. Restore Low impact.");
        engine=new(neutral);
        Array.Clear(x);
        for(int b=0;b<24;b++)
        {
            for(int i=0;i<240;i++)x[i*2]=x[i*2+1]=(short)(8000*Math.Sin(Math.Tau*(b*240+i)*2400/48000));
            engine.Render(x,y);
            if(y.Any(n=>Math.Abs((int)n)>600))throw new InvalidDataException("Bright tone false positive. Remove high band or increase threshold.");
        }
        return $"pass attack {after.Attack:F0} tail {after.Tail:F0} leakage {after.Leakage:F3}, right 83Hz and bright veto";
    }
}

public sealed record Decision(string Build,SpatialProfile Candidate,string Feedback,int Revisions);
public sealed class Profiler(string root,Game game,string package,Action<string> progress,Func<IProfilerWorker>? workerFactory=null)
{
    private static string Skill(string name)
    {
        var asm=typeof(Profiler).Assembly;
        string resource=asm.GetManifestResourceNames().Single(x=>x.EndsWith("."+name+".md",StringComparison.Ordinal));
        using var reader=new StreamReader(asm.GetManifestResourceStream(resource)!);
        return reader.ReadToEnd();
    }

    public static object Inspect(Game game)
    {
        var assets=new Dictionary<string,int>();
        if(game.Folder!=null)
        {
            string dir=Files.PlainDirectory(game.Folder);
            var options=new EnumerationOptions{RecurseSubdirectories=true,MaxRecursionDepth=3,
                AttributesToSkip=FileAttributes.ReparsePoint,IgnoreInaccessible=true};
            foreach(string f in Directory.EnumerateFiles(dir,"*",options).Take(3000))
            {
                string ext=Path.GetExtension(f).ToLowerInvariant();
                string name=Path.GetFileName(f).ToLowerInvariant();
                string? tag=ext switch{".bank" or ".bnk" or ".wav" or ".ogg" or ".wem"=>ext,
                    ".dll" when name.StartsWith("fmod")=>"FMOD library",
                    ".dll" when name.Contains("openal")=>"OpenAL library",_=>null};
                if(tag!=null)assets[tag]=assets.GetValueOrDefault(tag)+1;
            }
        }
        return new{game.Id,game.Build,assets,access="stereo only unless HB_DIG_V1 live feed is attached. No bank decoding."};
    }

    private static object Choice(params string[] values)=>new {type="string",@enum=values};
    private static object Schema(object properties,params string[] required)=>new{type="object",properties,required,additionalProperties=false};
    private static object Number()=>new{type="number"};
    private static string Compact(object? value)=>JsonSerializer.Serialize(value,SpatialProfile.Options);

    public async Task<SpatialProfile> Run(CancellationToken token)
    {
        using var budget=CancellationTokenSource.CreateLinkedTokenSource(token);
        budget.CancelAfter(TimeSpan.FromMinutes(20));
        var stop=budget.Token;
        var store=new ProfileStore(root);
        var original=store.Load(game.Id);
        var active=original?.Version==2 && original.Build==game.Build ? original:SpatialProfile.Universal with {Strength=original?.Strength??.35};
        string file=Path.Combine(root,game.Id+".checkpoint");
        string knowledge=Path.Combine(root,game.Id+".knowledge");
        var prior=Files.Load<Decision>(knowledge);
        var resume=Files.Load<Decision>(file);
        var candidate=resume?.Build==game.Build?resume.Candidate:active;
        candidate.Validate();
        await using var cache=new Observations(Path.Combine(root,"cache"),game);
        var samples=cache.Read();
        progress($"Verifying shared model · {samples.Count} unresolved snapshots");
        await using var worker=workerFactory?.Invoke()??new LocalWorker();
        await worker.Start(package,stop);
        string system=Skill("SKILL");
        string state=Compact(new{workflow=prior?.Build==game.Build?"incremental":"initial",game.Id,game.Build,
            previous=prior?.Build==game.Build?prior.Feedback:null,resuming=resume?.Feedback,observations=samples.Count});
        async Task<JsonElement> Call(string instruction,object schema)
        {
            stop.ThrowIfCancellationRequested();
            string text=await worker.Ask(system,state+"\n"+instruction,schema,stop);
            if(text.Length>4096)throw new InvalidDataException("Tool call too large");
            return JsonSerializer.Deserialize<JsonElement>(text,SpatialProfile.Options);
        }
        var plan=await Call("Plan the investigation. Choose the first tool, second tool and skill. All remaining safety checks also run.",
            Schema(new{first=Choice("inventory","spectrum","capabilities"),second=Choice("inventory","spectrum","capabilities"),skill=Choice("routing","acoustics","providers")},"first","second","skill"));
        string name=plan.GetProperty("skill").GetString()!;
        if(name is not ("routing" or "acoustics" or "providers"))throw new InvalidDataException("Unsupported skill");
        state+="\n"+Skill(name);
        progress("Retrieved "+name);
        foreach(string tool in new[]{plan.GetProperty("first").GetString(),plan.GetProperty("second").GetString(),"inventory","spectrum","capabilities"}.Distinct()!)
        {
            stop.ThrowIfCancellationRequested();
            progress("Inspect "+tool);
            state+="\n"+tool+" "+(tool switch{
                "inventory"=>Compact(Inspect(game)),
                "spectrum"=>Compact(samples.Values.Take(8).Select(s=>new{s.Key,bands=s.Bands.Select(f=>new[]{
                    Math.Round(f.Energy,3),Math.Round(f.Pan,2),Math.Round(f.Direct,2),Math.Round(f.Flux,3)})})),
                "capabilities"=>"Signed PCM16 stereo 48kHz, no physical device qualification. "+Skill("providers"),
                _=>throw new InvalidDataException("Unsupported operation")});
        }
        state+="\n"+Skill("routing")+"\nBaseline "+Compact(ProfileLab.Replay(active));
        string feedback=resume?.Feedback??"";
        var attempts=new HashSet<string>();
        for(int i=0;i<5;i++)
        {
            stop.ThrowIfCancellationRequested();
            progress("Edit and replay · attempt "+(i+1));
            var call=await Call("Current graph "+Compact(candidate.Graph)+"\n"+feedback+
                "\nChoose one meaningful route edit. Set index to an existing route or length to append. Use exact units. Preserve Low impact and Event dig.",
                Schema(new{index=new{type="integer"},source=Choice("Low","Body","Presence","Air"),match=Choice("Impact","Engine","Any","Bright","Ambient"),
                    voice=new{type="integer"},minimum=Number(),threshold=Number(),attackMs=Number(),releaseMs=Number()},
                    "index","source","match","voice","minimum","threshold","attackMs","releaseMs"));
            try
            {
                if(!attempts.Add(call.GetRawText()))throw new InvalidDataException("Repeated edit. Change source or threshold.");
                JsonElement Required(string key) => call.TryGetProperty(key,out var value)
                    ? value : throw new InvalidDataException("Missing required field: "+key);
                double Read(string key)
                {
                    var value=Required(key);
                    if(value.ValueKind!=JsonValueKind.Number||!value.TryGetDouble(out double number))
                        throw new InvalidDataException("Expected numeric field: "+key);
                    return number;
                }
                int index=Required("index").GetInt32();
                string source=Required("source").GetString()??throw new InvalidDataException("Missing source");
                string match=Required("match").GetString()??throw new InvalidDataException("Missing match");
                var route=new Route(Enum.Parse<SourceBand>(source),Enum.Parse<Sound>(match),
                    Required("voice").GetInt32(),Read("minimum"),Read("attackMs"),Read("releaseMs"),Threshold:Read("threshold"));
                var routes=candidate.Graph!.Routes.ToList();
                if(index<0||index>routes.Count||index<routes.Count&&routes[index].Source==SourceBand.Event)
                    throw new InvalidDataException("Use an existing audio index or append at "+routes.Count);
                if(index==routes.Count)routes.Add(route);else routes[index]=route;
                var edited=candidate with {Graph=candidate.Graph with {Routes=routes.ToArray()},Build=game.Build,GameId=game.Id};
                edited.Validate();
                if(Compact(edited.Graph)==Compact(active.Graph))throw new InvalidDataException("Graph unchanged");
                progress("Replay "+Compact(route));
                feedback=Validation.Check(edited,active);
                double Peak(SpatialProfile p)
                {
                    double max=0;
                    short[] y=new short[480];
                    foreach(var sample in samples.Values)
                    {
                        new SpatialEngine(p).Render(sample.Pcm,y);
                        foreach(var v in y)max=Math.Max(max,Math.Abs((int)v));
                    }
                    return max;
                }
                feedback+=$" observation peaks {Peak(active)} -> {Peak(edited)}";
                candidate=edited;
                var checkpoint=new Decision(game.Build,candidate,feedback,i+1);
                Files.Save(file,checkpoint);
                progress(feedback);
                var verdict=await Call("Proposed "+Compact(route)+" Independent feedback "+feedback+
                    ". Request activation if justified, revise for another edit or stop for missing evidence.",
                    Schema(new{action=Choice("activate","revise","stop")},"action"));
                string? request=verdict.GetProperty("action").GetString();
                if(request=="revise")continue;
                if(request!="activate")throw new OperationCanceledException("Model requested more evidence.");
                stop.ThrowIfCancellationRequested();
                Validation.Check(candidate,active);
                if(Compact(store.Load(game.Id)!)!=Compact(original!))throw new IOException("Active profile changed. Re-run.");
                store.Save(game.Id,candidate);
                Files.Save(knowledge,checkpoint);
                foreach(var path in samples.Keys)File.Delete(path);
                File.Delete(file);
                progress($"Activated after {i+1} edits. Worker peak {worker.PeakBytes} bytes.");
                return candidate;
            }
            catch(Exception e) when(e is InvalidDataException or FormatException or ArgumentException or OverflowException)
            {
                feedback="Rejected "+call.GetRawText()+" "+e.Message;
                progress(feedback);
                Files.Save(file,new Decision(game.Build,candidate,feedback,i+1));
            }
        }
        throw new InvalidDataException("Edit budget exhausted. Previous profile retained.");
    }
}
