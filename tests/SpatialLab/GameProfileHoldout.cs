using System.Text.Json;
using HapticBridge.Core.Spatial;

// Replay a separately recorded actual game event stream against the saved
// profile and starting renderer. No model calls, no test labels sent to Qwen.
internal static class GameProfileHoldout
{
    private sealed record Entry(string Id,long Instance,Phase Phase,Sound Category,string Provenance,double Level,double? Pan,double Confidence,double[]? Spectrum,long Receipt,long Render,EventDiscoveryMetadata? Discovery=null,long Generation=0);
    private sealed record Metric(string Id,long Instance,int Blocks,int Peak,double LeftRms,double RightRms,double EnvelopeError,int PeakDelayMs);
    // Existing recall gate measures preservation, not fidelity. Keep it
    // unchanged and separately flag unexplained amplification relative to
    // the same-strength, appropriately classified digital reference.
    private static bool AboveReference(int peak,double rms,int referencePeak,double referenceRms)
        => peak>referencePeak/.9+1 || rms>referenceRms/.9+1;
    private static bool QuietRecall(int quiet,int retained)=>quiet==0||retained>=.9*quiet;
    internal static void IndependentAmplitudeControl()
    {
        const string provenance="AuthorizedFeed.OpenAL";
        var spectrum=new double[14];spectrum[4]=1;
        Entry[] rows=[
            new("engine",1,Phase.Start,Sound.Engine,provenance,.045,1,1,spectrum,100,100),
            new("engine",1,Phase.Update,Sound.Engine,provenance,.045,1,1,spectrum,125,125),
            new("engine",1,Phase.Stop,Sound.Engine,provenance,0,1,1,null,150,150)];
        var basis=SpatialProfile.Universal.WithAuthorizedEventDefaults();
        var boosted=basis with {Voices=basis.Voices.Select(v=>v.Match==Texture.Sustained?v with {Gain=.7}:v).ToArray()};
        var reference=Render(rows,basis);var after=Render(rows,boosted);
        static double Rms(Metric m)=>Math.Sqrt(m.LeftRms*m.LeftRms+m.RightRms*m.RightRms);
        bool oldRetention=reference.Peak>0&&after.Peak>=reference.Peak*.9&&Rms(after)>=.9*Rms(reference);
        if(!oldRetention||!AboveReference(after.Peak,Rms(after),reference.Peak,Rms(reference))||
           AboveReference(reference.Peak,Rms(reference),reference.Peak,Rms(reference))||
           !QuietRecall(2,2)||QuietRecall(2,1)||!QuietRecall(0,0))
            throw new InvalidDataException("Independent amplitude or quiet recall control failed.");
        Console.WriteLine($"PASS independent amplitude control: old retention accepted {after.Peak}/{reference.Peak} peak, separate fidelity guard rejects; quiet gate rejects missing quiet instance.");
    }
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
                rmsRatio=referenceRms>0?(double?)afterRms/referenceRms:null,peakRatio=reference.Peak>0?(double?)after.Peak/reference.Peak:null,
                aboveReference=physical&&AboveReference(after.Peak,afterRms,reference.Peak,referenceRms),envelopeDelta=after.EnvelopeError-reference.EnvelopeError,peakDelayDeltaMs=after.PeakDelayMs-reference.PeakDelayMs,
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
        int quiet=measured.Count(x=>x.physical&&x.reference.Peak is >0 and <=100);
        int quietRetained=measured.Count(x=>x.physical&&x.reference.Peak is >0 and <=100&&x.retained);
        int amplified=measured.Count(x=>x.aboveReference);
        bool oldAcceptance=physicalCount>0&&nuisanceCount>0&&retained>=.9*physicalCount&&semanticCorrect>=.9*unique.Length&&falseOutput==0&&directionRegressions==0;
        bool accepted=oldAcceptance&&QuietRecall(quiet,quietRetained)&&amplified==0;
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
            PhysicalInstances=physicalCount,ReferenceSilentPhysical=measured.Count(x=>x.physical&&x.reference.Peak==0),ReferenceQuietPhysical=quiet,QuietRetained=quietRetained,AboveReference=amplified,OriginalAcceptance=oldAcceptance,Retained=retained,NuisanceInstances=nuisanceCount,FalseOutput=falseOutput,DirectionRegressions=directionRegressions,Accepted=accepted,Measurements=measured,
            Note="Separate actual gameplay, manually audited source semantics not supplied to the profiler. HeldoutSourceIds includes independent recordings of previously discovered identities; NeverObservedIds are distinct. Original full-panel lower-bound retention, semantic and zero-false gates unchanged; separate quiet recall and unexplained digital amplification guards added. Positive quiet digital reference outputs are measurable; reference-silent physical instances are not counted retained. Production default compatibility applied symmetrically. No physical controller claim."};
        File.WriteAllText(report,JsonSerializer.Serialize(result,new JsonSerializerOptions{WriteIndented=true}));
        Console.WriteLine($"{result.ActivationState}: blind source evaluation: {result.Correct}/{result.UnseenSourceIds} labels, {result.Retained}/{result.PhysicalInstances} physical retained, {result.FalseOutput}/{result.NuisanceInstances} false output.");
        if(!accepted)throw new InvalidDataException("Independent labeled source discovery did not pass. See recorded metrics.");
    }
    // Counterfactual concurrent replay: remove exactly one measured event
    // lifecycle from identical fixed-timing input. Unlike simply summing
    // isolated output levels this captures real contention, clipping and
    // interference in the shared production renderer.
    private readonly record struct Identity(string Id,long Instance,long Generation,string Provenance);
    private static Identity IdentityOf(Entry e)=>new(e.Id,e.Instance,e.Generation,e.Provenance);
    private static Identity IdentityOf(Emitter e)=>new(e.Id,e.Instance,e.Generation,e.Provenance);
    private sealed class ConcurrentTimeline
    {
        public readonly long Origin;
        public readonly int Blocks;
        private readonly Emitter[][] queue;
        public ConcurrentTimeline(Entry[] rows,long origin,long end)
        {
            Origin=origin;
            if(origin<0||end<origin||end-origin>120000)throw new InvalidDataException("Concurrent panel exceeds 120 seconds.");
            Blocks=checked((int)((end-origin)/5+81));
            queue=new Emitter[Blocks][];
            foreach(var group in rows.GroupBy(e=>(int)((e.Render-origin)/5)))
            {
                long now=group.Key*5L;
                queue[group.Key]=group.Select(e=>new Emitter(e.Id,e.Instance,e.Phase,Math.Clamp(e.Receipt-origin,0,now),
                    e.Category,e.Pan,e.Confidence,e.Level,e.Provenance,Generation:e.Generation,Spectrum:e.Spectrum,Discovery:e.Discovery)).ToArray();
            }
        }
        public short[] Full(SpatialProfile profile)
        {
            var wave=new short[checked(Blocks*480)];
            Render(profile,Blocks,null,(b,pcm)=>pcm.CopyTo(wave.AsSpan(b*480,480)));
            return wave;
        }
        private delegate void FrameReceiver(int block,ReadOnlySpan<short> pcm);
        private void Render(SpatialProfile profile,int blocks,Identity? omitted,FrameReceiver receive)
        {
            var renderer=new SpatialSessionRenderer(profile,SpatialProfile.Universal);
            short[] zero=new short[480];short[] output=new short[480];
            int maxEvents=queue.Max(x=>x?.Length??0);
            var filtered=new Emitter[maxEvents];
            for(int block=0;block<blocks;block++)
            {
                ReadOnlySpan<Emitter> events=queue[block]??[];
                if(omitted is {} identity)
                {
                    int count=0;
                    foreach(var e in events)if(IdentityOf(e)!=identity)filtered[count++]=e;
                    events=filtered.AsSpan(0,count);
                }
                renderer.Render(zero,output,events,block*5L,true);
                receive(block,output);
            }
        }
        public Contribution Measure(SpatialProfile profile,short[] full,Identity removed,int from,int to)
        {
            int peak=0;double left=0,right=0;long samples=0;
            // Replay all earlier events to recover oscillator/envelope state;
            // measure only the event window plus 250ms release.
            Render(profile,to,removed,(block,without)=>{
                if(block<from)return;
                var with=full.AsSpan(block*480,480);
                for(int i=0;i<480;i+=2)
                {
                    int l=(int)with[i]-without[i],r=(int)with[i+1]-without[i+1];
                    peak=Math.Max(peak,Math.Max(Math.Abs(l),Math.Abs(r)));
                    left+=(double)l*l;right+=(double)r*r;samples++;
                }
            });
            return new(peak,Math.Sqrt(left/Math.Max(1,samples)),Math.Sqrt(right/Math.Max(1,samples)));
        }
    }
    private sealed record Contribution(int Peak,double LeftRms,double RightRms)
    {
        public double Rms=>Math.Sqrt(LeftRms*LeftRms+RightRms*RightRms);
    }
    private static bool Physical(Sound s)=>s is Sound.Impact or Sound.Engine or Sound.Bright or Sound.Dig;
    private static Contribution Energy(short[] pcm)
    {
        double l=0,r=0;int peak=0;
        for(int i=0;i<pcm.Length;i+=2)
        {
            double a=pcm[i],b=pcm[i+1];l+=a*a;r+=b*b;peak=Math.Max(peak,Math.Max(Math.Abs(pcm[i]),Math.Abs(pcm[i+1])));
        }
        return new(peak,Math.Sqrt(l/(pcm.Length/2)),Math.Sqrt(r/(pcm.Length/2)));
    }
    internal static void ConcurrentReplayControl()
    {
        const string provenance="AuthorizedFeed.OpenAL";
        var spectrum=new double[14];spectrum[8]=1;
        Entry[] rows=[
            new("left",1,Phase.Start,Sound.Impact,provenance,.08,-1,1,spectrum,100,100),
            new("right",2,Phase.Start,Sound.Impact,provenance,.06,1,1,spectrum,100,100),
            new("ambient",3,Phase.Start,Sound.Ambient,provenance,.9,0,1,spectrum,100,100),
            new("left",1,Phase.Update,Sound.Impact,provenance,.08,-1,1,spectrum,130,130),
            new("right",2,Phase.Update,Sound.Impact,provenance,.06,1,1,spectrum,130,130),
            new("ambient",3,Phase.Update,Sound.Ambient,provenance,.9,0,1,spectrum,130,130),
            new("left",1,Phase.Stop,Sound.Impact,provenance,0,-1,1,null,160,160),
            new("right",2,Phase.Stop,Sound.Impact,provenance,0,1,1,null,160,160),
            new("ambient",3,Phase.Stop,Sound.Ambient,provenance,0,0,1,null,160,160)];
        var profile=SpatialProfile.Universal.WithAuthorizedEventDefaults();
        var timeline=new ConcurrentTimeline(rows,100,160);
        var full=timeline.Full(profile);
        var left=timeline.Measure(profile,full,IdentityOf(rows[0]),0,timeline.Blocks);
        var right=timeline.Measure(profile,full,IdentityOf(rows[1]),0,timeline.Blocks);
        var ambient=timeline.Measure(profile,full,IdentityOf(rows[2]),0,timeline.Blocks);
        if(left.Peak<=0||right.Peak<=0||left.LeftRms<=2*left.RightRms||right.RightRms<=2*right.LeftRms||
            ambient.Peak!=0||!full.SequenceEqual(timeline.Full(profile)))
            throw new InvalidDataException("Concurrent ablation control failed.");
        Console.WriteLine("PASS concurrent replay control: isolated contributions measured during actual overlap, silent nuisance invariant, deterministic replay");
    }
    // A prior, fully released source must not alter the oscillator phase of
    // an unrelated later source. Otherwise counterfactual ablations mistake
    // phase-state contamination for intensity or spatial contribution.
    internal static void EventPhaseIsolationControl()
    {
        const string provenance="AuthorizedFeed.OpenAL";
        double[] spectrum=new double[14];spectrum[8]=1;
        Entry[] earlier=[
            new("early",1,Phase.Start,Sound.Impact,provenance,.08,1,1,spectrum,100,100),
            new("early",1,Phase.Stop,Sound.Impact,provenance,0,1,1,null,125,125)];
        Entry[] later=[
            new("later",2,Phase.Start,Sound.Impact,provenance,.055,-1,1,spectrum,1900,1900),
            new("later",2,Phase.Update,Sound.Impact,provenance,.055,-1,1,spectrum,1930,1930),
            new("later",2,Phase.Stop,Sound.Impact,provenance,0,-1,1,null,1950,1950)];
        var profile=SpatialProfile.Universal.WithAuthorizedEventDefaults();
        var withEarly=new ConcurrentTimeline(earlier.Concat(later).ToArray(),100,1950).Full(profile);
        var withoutEarly=new ConcurrentTimeline(later,100,1950).Full(profile);
        var offset=(1900-100)/5*480;
        int maxError=0,nonzero=0;
        for(int i=offset;i<withEarly.Length;i++){
            maxError=Math.Max(maxError,Math.Abs((int)withEarly[i]-withoutEarly[i]));
            if(withoutEarly[i]!=0)nonzero++;
        }
        if(nonzero==0||maxError>1)
            throw new InvalidDataException($"Unrelated fully released earlier source changes later PCM: peak difference {maxError} (nonzero control {nonzero}).");
        Console.WriteLine($"PASS isolated source carrier phase is timeline-stable after prior tails expire; max {maxError} PCM difference");
    }
    public static void RunConcurrentDiscovery(string root,string executable,string trace,string truthPath,string report)
    {
        var game=Game.Manual(Path.GetFullPath(executable));game.RequireCurrentBuild();
        var saved=new ProfileStore(root).Load(game.Id)??throw new InvalidDataException("No saved discovery profile.");
        if(saved.Build!=game.Build)throw new InvalidDataException("Profile build mismatch.");
        var candidate=saved.WithAuthorizedEventDefaults();
        var baseline=SpatialProfile.Universal.WithAuthorizedEventDefaults() with {Strength=candidate.Strength};
        var truth=JsonSerializer.Deserialize<Dictionary<string,Sound>>(File.ReadAllBytes(truthPath),SpatialProfile.Options)
            ??throw new InvalidDataException("Missing independently labeled identities.");
        var traceBytes=File.ReadAllBytes(trace);using var doc=JsonDocument.Parse(traceBytes);
        var options=new JsonSerializerOptions{PropertyNameCaseInsensitive=true};
        options.Converters.Add(new System.Text.Json.Serialization.JsonStringEnumConverter(allowIntegerValues:false));
        var rows=doc.RootElement.GetProperty("Records").Deserialize<Entry[]>(options)??[];
        if(rows.Length==0||rows.Length>20000||rows.Any(e=>e.Render<e.Receipt||!Enum.IsDefined(e.Phase)||!Enum.IsDefined(e.Category)))
            throw new InvalidDataException("Invalid concurrent holdout records.");
        Sound? Label(Entry e)=>e.Category!=Sound.Unknown?e.Category:truth.TryGetValue(e.Id,out var category)?category:
            e.Discovery?.Name is {} name&&truth.TryGetValue(name,out category)?category:null;
        // Unknown, unlabelled voices cannot be treated as ground truth.
        // Keep every independently labelled and every authored voice in
        // exactly the original timeline, and count omitted unknown IDs.
        var panel=rows.Where(e=>Label(e)!=null).ToArray();
        var cases=panel.Where(e=>e.Category==Sound.Unknown).GroupBy(IdentityOf)
            .Where(g=>g.Any(e=>e.Phase==Phase.Start)&&g.Any(e=>e.Spectrum!=null)).ToArray();
        if(cases.Length is <1 or >256)throw new InvalidDataException("Concurrent panel must contain 1–256 independently labelled lifecycles.");
        long origin=rows.Min(e=>e.Render),end=rows.Max(e=>e.Render);
        var observed=new ConcurrentTimeline(panel,origin,end);
        var reference=new ConcurrentTimeline(panel.Select(e=>e with {Category=Label(e)!.Value}).ToArray(),origin,end);
        var fullBefore=observed.Full(baseline);var fullAfter=observed.Full(candidate);var fullReference=reference.Full(baseline);
        var measurements=cases.Select(g=>{
            var label=Label(g.First())!.Value;bool physical=Physical(label);
            int from=(int)((g.Min(e=>e.Render)-origin)/5),to=Math.Min(observed.Blocks,(int)((g.Max(e=>e.Render)-origin)/5)+51);
            var expected=reference.Measure(baseline,fullReference,g.Key,from,to);
            var before=observed.Measure(baseline,fullBefore,g.Key,from,to);
            var after=observed.Measure(candidate,fullAfter,g.Key,from,to);
            double? ratio=expected.Rms>0?after.Rms/expected.Rms:null;
            bool retained=physical&&expected.Peak>0&&after.Peak>=.9*expected.Peak&&ratio>=.9;
            bool leakage=physical&&expected.Peak>0&&(expected.LeftRms>2*expected.RightRms&&after.RightRms>.8*after.LeftRms||
                expected.RightRms>2*expected.LeftRms&&after.LeftRms>.8*after.RightRms);
            return new{g.Key,label,physical,from,to,expected,before,after,ratio,retained,leakage,aboveReference=physical&&AboveReference(after.Peak,after.Rms,expected.Peak,expected.Rms),falseOutput=!physical&&after.Peak>0,
                referenceSilent=physical&&expected.Peak==0,referenceQuiet=physical&&expected.Peak is >0 and <=100};
        }).ToArray();
        int physicalCount=measurements.Count(x=>x.physical),nuisanceCount=measurements.Count(x=>!x.physical);
        int quietCount=measurements.Count(x=>x.referenceQuiet),quietRetained=measurements.Count(x=>x.referenceQuiet&&x.retained);
        bool originalPassed=physicalCount>0&&nuisanceCount>0&&measurements.Count(x=>x.retained)>=.9*physicalCount&&
            QuietRecall(quietCount,quietRetained)&&!measurements.Any(x=>x.falseOutput||x.leakage);
        bool passed=originalPassed&&!measurements.Any(x=>x.aboveReference);
        var result=new{game.Build,TraceDigest=Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(traceBytes)),
            CandidateFingerprint=ProfileStore.Fingerprint(saved),TotalRecords=rows.Length,LabelledRecords=panel.Length,
            UnscoredIds=rows.Where(e=>Label(e)==null).Select(e=>e.Id).Distinct().Order().ToArray(),
            Physical=measurements.Count(x=>x.physical),Retained=measurements.Count(x=>x.retained),
            Quiet=measurements.Count(x=>x.referenceQuiet),QuietRetained=measurements.Count(x=>x.referenceQuiet&&x.retained),
            ReferenceSilent=measurements.Count(x=>x.referenceSilent),Nuisance=measurements.Count(x=>!x.physical),
            FalseOutput=measurements.Count(x=>x.falseOutput),DirectionRegressions=measurements.Count(x=>x.leakage),
            FullBefore=Energy(fullBefore),FullAfter=Energy(fullAfter),FullReference=Energy(fullReference),AboveReference=measurements.Count(x=>x.aboveReference),OriginalPassed=originalPassed,Passed=passed,Measurements=measurements,
            Note="Actual time-aligned concurrent event panel. Each ablation reruns the same shared production renderer from the fixed original start, keeping all other labelled/authored sources. Nonlinear difference is a digital causal contribution, not physical actuator fidelity; unlabelled unknown identities excluded and listed. Independent from isolated acceptance."};
        File.WriteAllText(report,JsonSerializer.Serialize(result,new JsonSerializerOptions{WriteIndented=true}));
        Console.WriteLine($"Concurrent discovery: {result.Retained}/{result.Physical} physical, {result.QuietRetained}/{result.Quiet} quiet, {result.FalseOutput}/{result.Nuisance} nuisance contributions, {result.DirectionRegressions} direction regressions.");
        if(!passed)throw new InvalidDataException("Independent concurrent labelled replay did not pass. See recorded metrics.");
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
