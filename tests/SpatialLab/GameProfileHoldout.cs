using System.Text.Json;
using HapticBridge.Core.Spatial;

// Replay a separately recorded actual game event stream against the saved
// profile and starting renderer. No model calls, no test labels sent to Qwen.
internal static class GameProfileHoldout
{
    private sealed record Entry(string Id,long Instance,Phase Phase,Sound Category,string Provenance,double Level,double? Pan,double Confidence,double[]? Spectrum,long Receipt,long Render,EventDiscoveryMetadata? Discovery=null,long Generation=0);
    private sealed record Metric(string Id,long Instance,int Blocks,int Peak,double LeftRms,double RightRms,double EnvelopeError,int PeakDelayMs);
    private static Metric Render(Entry[] rows,SpatialProfile profile)
    {
        var engine=new SpatialEngine(profile);var output=new short[480];var zero=new short[480];
        long origin=rows.Min(x=>x.Render), end=rows.Max(x=>x.Render);
        if(end-origin>120000)throw new InvalidDataException("Unbounded trace.");
        var queue=rows.GroupBy(x=>(x.Render-origin)/5).ToDictionary(x=>x.Key,x=>x.ToArray());
        double l=0,r=0;int peak=0,blocks=0;
        var targetEnvelope=new List<double>();var outputEnvelope=new List<double>();
        var sourceLevels=new Dictionary<(string Id,long Instance,long Generation,string Provenance),(double Level,long At)>();
        for(long block=0;block<=(end-origin)/5+80;block++)
        {
            long now=block*5;
            Emitter[] events=queue.TryGetValue(block,out var entries)?entries.Select(e=>new Emitter(e.Id,e.Instance,e.Phase,
                 Math.Clamp(e.Receipt-origin,0,now),e.Category,e.Pan,e.Confidence,e.Level,e.Provenance,Generation:e.Generation,Spectrum:e.Spectrum,Discovery:e.Discovery)).ToArray():[];
            foreach(var e in events)
            {
                var key=(e.Id,e.Instance,e.Generation,e.Provenance);
                if(e.Phase==Phase.Stop)sourceLevels.Remove(key);
                else sourceLevels[key]=(e.Level,now);
            }
            foreach(var id in sourceLevels.Where(v=>now-v.Value.At>100).Select(v=>v.Key).ToArray())sourceLevels.Remove(id);
            targetEnvelope.Add(Math.Sqrt(sourceLevels.Values.Sum(v=>v.Level*v.Level)));
            engine.Render(zero,output,events,now);
            double framePower=0;
            for(int i=0;i<480;i+=2){int a=output[i],b=output[i+1];l+=(double)a*a;r+=(double)b*b;framePower+=(double)a*a+(double)b*b;peak=Math.Max(peak,Math.Max(Math.Abs(a),Math.Abs(b)));}
            outputEnvelope.Add(Math.Sqrt(framePower/240));
            blocks++;
        }
        double targetPeak=targetEnvelope.Max(),outPeak=outputEnvelope.Max();
        double error=Math.Sqrt(targetEnvelope.Zip(outputEnvelope,(a,b)=>Math.Pow((targetPeak>0?a/targetPeak:0)-(outPeak>0?b/outPeak:0),2)).Average());
        return new(rows[0].Id,rows[0].Instance,blocks,peak,Math.Sqrt(l/(blocks*240)),Math.Sqrt(r/(blocks*240)),error,
            (outputEnvelope.IndexOf(outPeak)-targetEnvelope.IndexOf(targetPeak))*5);
    }
    public static void RunDiscovery(string root,string executable,string trace,string truthPath,string report,string[]? observationTraces=null,bool checkpointOnly=false)
    {
        var game=Game.Manual(Path.GetFullPath(executable));game.RequireCurrentBuild();
        var store=new ProfileStore(root);
        var saved=store.Load(game.Id);
        SpatialProfile candidate;SpatialProfile? previous;
        if(checkpointOnly)
        {
            var pending=Files.Load<Decision>(Path.Combine(root,game.Id+".checkpoint"))??throw new InvalidDataException("No pending source classification checkpoint.");
            if(pending.Build!=game.Build||pending.StartingProfile!=ProfileStore.Fingerprint(saved)||pending.Candidate.GameId!=game.Id)
                throw new InvalidDataException("Pending candidate belongs to a different active profile or game build.");
            candidate=pending.Candidate;candidate.Validate();previous=saved;
        }
        else
        {
            candidate=saved??throw new InvalidDataException("No saved discovery profile.");
            previous=store.Load(game.Id,true);
        }
        if(previous?.Build!=game.Build)previous=null;
        if(candidate.Build!=game.Build)throw new InvalidDataException("Profile build mismatch.");
        string candidateStored=ProfileStore.Fingerprint(candidate),previousStored=ProfileStore.Fingerprint(previous);
        // The real authorized game route applies exactly this compatibility
        // migration before entering the shared renderer. Do not benchmark
        // an obsolete stored default that production no longer uses.
        candidate=candidate.WithAuthorizedEventDefaults();
        previous=previous?.WithAuthorizedEventDefaults();
        var truth=JsonSerializer.Deserialize<Dictionary<string,Sound>>(File.ReadAllBytes(truthPath),SpatialProfile.Options)
            ??throw new InvalidDataException("Missing independently labeled source map.");
        using var doc=JsonDocument.Parse(File.ReadAllBytes(trace));
        var options=new JsonSerializerOptions{PropertyNameCaseInsensitive=true};
        options.Converters.Add(new System.Text.Json.Serialization.JsonStringEnumConverter(allowIntegerValues:false));
        var entries=doc.RootElement.GetProperty("Records").Deserialize<Entry[]>(options)??[];
        if(entries.Length==0||entries.Length>20000||entries.Any(e=>e.Render<e.Receipt||!Enum.IsDefined(e.Phase)||!Enum.IsDefined(e.Category)))throw new InvalidDataException("Invalid discovery holdout records.");
        var baseline=SpatialProfile.Universal.WithAuthorizedEventDefaults() with {Strength=candidate.Strength};
        // A held-out recording is not necessarily a never-observed identity.
        // Distinguish independent instances of discovered sources from IDs
        // not yet available to the profiler. Never give truth/holdout data
        // to the model and preserve the original full-panel acceptance gate.
        var observedIds=new HashSet<(string Id,string Provenance)>();
        var observedDigests=new List<string>();
        foreach(var path in observationTraces??[])
        {
            var bytes=File.ReadAllBytes(path);
            string digest=Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(bytes));
            if(digest==Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(trace))))
                throw new InvalidDataException("Evaluation trace cannot be an observation trace.");
            using var recorded=JsonDocument.Parse(bytes);
            var observations=recorded.RootElement.GetProperty("Records").Deserialize<Entry[]>(options)??[];
            if(observations.Length==0||observations.Length>20000)throw new InvalidDataException("Invalid observed source trace.");
            foreach(var e in observations.Where(e=>e.Category==Sound.Unknown&&e.Spectrum!=null))observedIds.Add((e.Id,e.Provenance));
            observedDigests.Add(digest);
        }
        static Sound Resolve(SpatialProfile p,Entry e)=>p.Classify(new Emitter(e.Id,e.Instance,e.Phase,0,e.Category,e.Pan,e.Confidence,e.Level,e.Provenance,Generation:e.Generation,Spectrum:e.Spectrum,Discovery:e.Discovery)).Category;
        string? TruthKey(Entry e)=>truth.ContainsKey(e.Id)?e.Id:e.Discovery?.Name is {} name&&truth.ContainsKey(name)?name:null;
        var cases=entries.Where(e=>e.Category==Sound.Unknown&&TruthKey(e)!=null)
            .GroupBy(e=>(e.Id,e.Instance,e.Generation,e.Provenance)).Where(g=>g.Any(e=>e.Phase==Phase.Start)&&g.Any(e=>e.Spectrum!=null)).ToArray();
        var measured=cases.Select(g=>{
            var actual=g.ToArray();string label=TruthKey(actual[0])!;
            var expected=truth[label];
            var reference=Render(actual.Select(e=>e with {Category=expected}).ToArray(),baseline);
            var before=Render(actual,baseline);var after=Render(actual,candidate);var previousMetric=previous!=null?Render(actual,previous):null;
            var selected=Resolve(candidate,actual[0]);
            bool physical=expected is Sound.Impact or Sound.Engine or Sound.Bright or Sound.Dig;
            var previousSelected=previous!=null?Resolve(previous,actual[0]):Sound.Unknown;
            double referenceRms=Math.Sqrt(reference.LeftRms*reference.LeftRms+reference.RightRms*reference.RightRms);
            double afterRms=Math.Sqrt(after.LeftRms*after.LeftRms+after.RightRms*after.RightRms);
            return new{label,actual[0].Id,actual[0].Instance,actual[0].Provenance,expected,selected,previousSelected,physical,
                previouslyObserved=observedDigests.Count>0?(bool?)observedIds.Contains((actual[0].Id,actual[0].Provenance)):null,
                rmsRatio=referenceRms>0?(double?)afterRms/referenceRms:null,envelopeDelta=after.EnvelopeError-reference.EnvelopeError,peakDelayDeltaMs=after.PeakDelayMs-reference.PeakDelayMs,
                previousRetained=previousMetric!=null&&physical&&reference.Peak>0&&previousMetric.Peak>=reference.Peak*.9&&Math.Sqrt(previousMetric.LeftRms*previousMetric.LeftRms+previousMetric.RightRms*previousMetric.RightRms)>=.9*referenceRms,
                previousFalseOutput=previousMetric!=null&&!physical&&previousMetric.Peak>0,
                retained=physical&&reference.Peak>0&&after.Peak>=reference.Peak*.9&&
                    Math.Sqrt(after.LeftRms*after.LeftRms+after.RightRms*after.RightRms)>=.9*Math.Sqrt(reference.LeftRms*reference.LeftRms+reference.RightRms*reference.RightRms),
                directionRegression=physical&&reference.Peak>0&&(reference.LeftRms>2*reference.RightRms&&after.RightRms>.8*after.LeftRms||reference.RightRms>2*reference.LeftRms&&after.LeftRms>.8*after.RightRms),
                falseOutput=!physical&&after.Peak>0,reference,before,previous=previousMetric,after};
        }).ToArray();
        var unique=measured.GroupBy(x=>(x.Id,x.Provenance)).Select(g=>g.First()).ToArray();
        int physicalCount=measured.Count(x=>x.physical),retained=measured.Count(x=>x.retained),nuisanceCount=measured.Count(x=>!x.physical),falseOutput=measured.Count(x=>x.falseOutput),directionRegressions=measured.Count(x=>x.directionRegression);
        int semanticCorrect=unique.Count(x=>x.physical?x.selected is Sound.Impact or Sound.Engine or Sound.Bright or Sound.Dig:x.selected==x.expected);
        bool accepted=physicalCount>0&&nuisanceCount>0&&retained>=.9*physicalCount&&semanticCorrect>=.9*unique.Length&&falseOutput==0&&directionRegressions==0;
        var result=new{game.Build,ActivationState=checkpointOnly?"pending checkpoint, not activated":"saved profile",TraceDigest=Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(trace))),
            TruthDigest=Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(truthPath))),
            UnseenSourceIds=unique.Length,HeldoutSourceIds=unique.Length,Correct=unique.Count(x=>x.selected==x.expected),
            ObservationDigests=observedDigests.ToArray(),PreviouslyObservedIds=unique.Count(x=>x.previouslyObserved==true),
            PreviouslyObservedCorrect=unique.Count(x=>x.previouslyObserved==true&&x.selected==x.expected),
            NeverObservedIds=unique.Where(x=>x.previouslyObserved==false).Select(x=>x.Id).ToArray(),
            NeverObservedAbstentions=unique.Count(x=>x.previouslyObserved==false&&x.selected==Sound.Unknown),
            CandidateStoredFingerprint=candidateStored,CandidateEffectiveFingerprint=ProfileStore.Fingerprint(candidate),
            PreviousProfileFingerprint=previous!=null?previousStored:null,PreviousEffectiveFingerprint=previous!=null?ProfileStore.Fingerprint(previous):null,
            PreviousCorrect=previous!=null?(int?)unique.Count(x=>x.previousSelected==x.expected):null,
            PreviousRetained=previous!=null?(int?)measured.Count(x=>x.previousRetained):null,
            PreviousFalseOutput=previous!=null?(int?)measured.Count(x=>x.previousFalseOutput):null,
            SemanticCorrect=semanticCorrect,UnscoredSourceIds=entries.Where(e=>e.Category==Sound.Unknown&&TruthKey(e)==null).Select(e=>e.Id).Distinct().Order().ToArray(),
            Abstained=unique.Count(x=>x.selected==Sound.Unknown),
            PhysicalInstances=physicalCount,ReferenceSilentPhysical=measured.Count(x=>x.physical&&x.reference.Peak==0),ReferenceQuietPhysical=measured.Count(x=>x.physical&&x.reference.Peak is >0 and <=100),Retained=retained,NuisanceInstances=nuisanceCount,FalseOutput=falseOutput,DirectionRegressions=directionRegressions,Accepted=accepted,Measurements=measured,
            Note="Separate actual gameplay, manually audited source semantics not supplied to the profiler. HeldoutSourceIds includes independent recordings of previously discovered identities; NeverObservedIds are distinct. Original full-panel 90% amplitude/retention and zero-false gates unchanged. Positive quiet digital reference outputs are measurable; reference-silent physical instances are not counted retained. Production default compatibility applied symmetrically. No physical controller claim."};
        File.WriteAllText(report,JsonSerializer.Serialize(result,new JsonSerializerOptions{WriteIndented=true}));
        Console.WriteLine($"{result.ActivationState}: blind source evaluation: {result.Correct}/{result.UnseenSourceIds} labels, {result.Retained}/{result.PhysicalInstances} physical retained, {result.FalseOutput}/{result.NuisanceInstances} false output.");
        if(!accepted)throw new InvalidDataException("Independent labeled source discovery did not pass. See recorded metrics.");
    }
    public static void RunQuietThresholdComparison(string trace,string report)
    {
        using var doc=JsonDocument.Parse(File.ReadAllBytes(trace));
        var options=new JsonSerializerOptions{PropertyNameCaseInsensitive=true};
        options.Converters.Add(new System.Text.Json.Serialization.JsonStringEnumConverter(allowIntegerValues:false));
        var entries=doc.RootElement.GetProperty("Records").Deserialize<Entry[]>(options)??[];
        if(entries.Length==0||entries.Length>20000||entries.Any(e=>e.Render<e.Receipt||!Enum.IsDefined(e.Phase)||!Enum.IsDefined(e.Category)))throw new InvalidDataException("Invalid independent event trace.");
        var candidate=SpatialProfile.Universal.WithAuthorizedEventDefaults();
        var former=candidate with {Graph=candidate.Graph! with {Routes=candidate.Graph.Routes.Select(r=>r.Source==SourceBand.Event&&r.EventId==null?r with {Threshold=.008}:r).ToArray()}};
        var cases=entries.Where(e=>e.Category is Sound.Impact or Sound.Engine or Sound.Bright or Sound.Dig)
            .GroupBy(e=>(e.Id,e.Instance,e.Generation,e.Provenance)).Where(g=>g.Any(e=>e.Phase==Phase.Start)&&g.Any(e=>e.Spectrum!=null))
            .Select(g=>g.ToArray()).ToArray();
        var results=cases.Select(rows=>new{rows[0].Id,rows[0].Instance,PeakInput=rows.Max(e=>e.Level),Before=Render(rows,former),After=Render(rows,candidate)}).ToArray();
        bool passed=results.Any(x=>x.PeakInput is >=.002 and <.008&&x.Before.Peak==0&&x.After.Peak>0);
        var value=new{TraceDigest=Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(trace))),PreviousGate=.008,NewDefaultGate=.002,
            Strength=candidate.Strength,RetainedQuiet=results.Count(x=>x.PeakInput is >=.002 and <.008&&x.Before.Peak==0&&x.After.Peak>0),
            Cases=results,Passed=passed,Note="Identical real game event records and strength; only default isolated-event gate differs. PCM measurements, not physical response."};
        File.WriteAllText(report,JsonSerializer.Serialize(value,new JsonSerializerOptions{WriteIndented=true}));
        Console.WriteLine($"Actual source quiet-gate comparison: {value.RetainedQuiet} previously silent real effects recovered, {results.Length} measured instances.");
        if(!passed)throw new InvalidDataException("No real quiet event was recovered within the measured trace.");
    }
    public static void Run(string root,string executable,string trace,string report)
    {
        var game=Game.Manual(Path.GetFullPath(executable));game.RequireCurrentBuild();
        var store=new ProfileStore(root);var candidate=store.Load(game.Id)??throw new InvalidDataException("No activated profile for actual game.");
        if(candidate.Build!=game.Build)throw new InvalidDataException("Saved profile incompatible with actual game build.");
        candidate=candidate.WithAuthorizedEventDefaults();
        using var json=JsonDocument.Parse(File.ReadAllBytes(trace));
        var options=new JsonSerializerOptions{PropertyNameCaseInsensitive=true};
        options.Converters.Add(new System.Text.Json.Serialization.JsonStringEnumConverter(allowIntegerValues:false));
        var entries=json.RootElement.GetProperty("Records").Deserialize<Entry[]>(options)??[];
        if(entries.Length==0||entries.Length>20000||entries.Any(e=>e.Render<e.Receipt||!Enum.IsDefined(e.Phase)||!Enum.IsDefined(e.Category)))
            throw new InvalidDataException("Invalid independent game report.");
        var baseline=SpatialProfile.Universal.WithAuthorizedEventDefaults() with {Strength=candidate.Strength};
        var cases=entries.GroupBy(e=>(e.Id,e.Instance,e.Generation,e.Provenance)).Where(g=>g.Any(e=>e.Phase==Phase.Start)&&g.Any(e=>e.Spectrum!=null))
            .Select(g=>g.ToArray()).ToArray();
        var measurements=cases.Select(c=>new{Before=Render(c,baseline),After=Render(c,candidate)}).ToArray();
        var lost=measurements.Where(x=>x.Before.Peak>100&&x.After.Peak<x.Before.Peak*.45).ToArray();
        var leakage=measurements.Where(x=>x.Before.RightRms>2*x.Before.LeftRms&&x.Before.Peak>100&&x.After.LeftRms>.8*x.After.RightRms||
          x.Before.LeftRms>2*x.Before.RightRms&&x.Before.Peak>100&&x.After.RightRms>.8*x.After.LeftRms).ToArray();
        var mixedBefore=Render(entries,baseline);var mixedAfter=Render(entries,candidate);
        File.WriteAllText(report,JsonSerializer.Serialize(new{game.Build,TraceDigest=Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(trace))),
            Instances=cases.Length,Lost=lost.Length,DirectionRegressions=leakage.Length,Measurements=measurements,MixedBefore=mixedBefore,MixedAfter=mixedAfter,
            Note="Each source was replayed alone first to avoid mistaking overlap for retention; the same original concurrent trace is replayed separately. Envelope compares normalized sampled source intensity power and output envelope; not physical actuator fidelity. Digital comparison only, not physical qualification."},
            new JsonSerializerOptions{WriteIndented=true}));
        Console.WriteLine($"Actual independently recorded holdout: {cases.Length} instances, {lost.Length} lost, {leakage.Length} direction regressions.");
        if(cases.Length==0||lost.Length!=0||leakage.Length!=0)throw new InvalidDataException("Independent actual game holdout failed.");
    }
}
