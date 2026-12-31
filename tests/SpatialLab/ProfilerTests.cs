using System.Diagnostics;
using System.Text.Json;
using System.Text;
using System.Security.Cryptography;
using HapticBridge.Core.Spatial;

internal static partial class ProfilerTests
{
    private static void Check(bool condition, string message)
    {
        if (!condition) throw new Exception("Profiler test: " + message);
    }
    private static string Plan(string skill = "routing", string first = "inventory", string second = "spectrum") =>
        JsonSerializer.Serialize(new { first, second, skill });
    private static string Edit(int index = 5, string source = "Air", string match = "Impact", int voice = 2, double minimum = .3, double threshold = .008, double attackMs = 2, double releaseMs = 18) =>
        JsonSerializer.Serialize(new { index, source, match, voice, minimum, threshold, attackMs, releaseMs });

    private sealed class FakeWorker(params string[] responses) : IProfilerWorker
    {
        private int next;
        public long PeakBytes => 123456;
        public bool Started, Disposed;
        public Action<string>? BeforeAnswer;
        public List<string> Evidence { get; } = [];
        public List<string> Schemas { get; } = [];
        public Task Start(string directory, CancellationToken stop)
        {
            stop.ThrowIfCancellationRequested(); Started = true; return Task.CompletedTask;
        }
        public Task<string> Ask(string system, string evidence, object schema, CancellationToken stop)
        {
            stop.ThrowIfCancellationRequested();
            Check(system.Contains("typed tool call", StringComparison.OrdinalIgnoreCase), "master skill is supplied to each call");
            Evidence.Add(evidence);Schemas.Add(JsonSerializer.Serialize(schema));
            if (next >= responses.Length) throw new Exception("Unexpected additional model turn");
            string answer=responses[next++];
            BeforeAnswer?.Invoke(answer);
            return Task.FromResult(answer);
        }
        public ValueTask DisposeAsync() { Disposed = true; return ValueTask.CompletedTask; }
        public int Calls => next;
    }

    private static Game MakeGame(string root, string name = "fixture.exe", string contents = "fixture build one")
    {
        Directory.CreateDirectory(root);
        string exe = Path.Combine(root, name);
        File.WriteAllText(exe, contents);
        File.WriteAllText(Path.Combine(root, "audio.bank"), "metadata only");
        File.WriteAllBytes(Path.Combine(root, "hit.wav"), [0x52, 0x49, 0x46, 0x46]);
        return Game.Manual(exe);
    }

    private static Feature[] Bands(double flux = .2, double pan = .5) => [
        new(.4,pan,.8,.9,flux,Sound.Impact),new(.2,pan,.6,.8,.05,Sound.Impact),
        new(.1,0,.3,.5,.02,Sound.Ambient),new(.05,0,.1,.2,.01,Sound.Bright)];
    private static short[] Pcm(short level = 1200)
    {
        var x = new short[480]; for (int i = 0; i < x.Length; i += 2) { x[i] = level; x[i + 1] = (short)-level; }
        return x;
    }
    private static async Task AddObservation(string root, Game game, int n = 0)
    {
        await using var cache = new Observations(Path.Combine(root, "cache"), game);
        cache.Offer(Bands(.2, .5 + n * .4), Pcm((short)(1200 + n)), n * 1000L + 1);
    }

    public static async Task RunDiscoveryContract()
    {
        DiscoveryContextGateTests.Run();
        string root=Directory.CreateTempSubdirectory("hb-discovery-contract-").FullName;
        try
        {
            Check(LocalWorker.CompletionTokenBudget(new {type="object"})==512&&
                LocalWorker.CompletionTokenBudget(new {anyOf=new[]{new {maxItems=4}}})==1024&&
                LocalWorker.CompletionTokenBudget(new {maxItems=999})==1024,"bounded completion budget fits legal multi-source JSON");
            await SourceHistories(Path.Combine(root,"histories"));
            await LifecycleTransientAndMetadata(Path.Combine(root,"lifecycle-peaks"));
            await HistoryDiversityRetention(Path.Combine(root,"lifecycle-diversity"));
            await SimultaneousHistoryBurst(Path.Combine(root,"burst"));
            RouteProfileIsolation(Path.Combine(root,"routes"));
            await ObservationConsentIsolation(Path.Combine(root,"observation-consent"));
            await EngineObservationIsolationTests.Run(Path.Combine(root,"observation-privacy"));
            QuietAuthorizedDefaults();
            NuisanceVoiceCapacity();
            GameProfileHoldout.ConcurrentReplayControl();
            GameProfileHoldout.IndependentAmplitudeControl();
            ConcurrentIdentityBudget();
            ProductionIntensityControl();
            PersistentSourceIdentity();
            await DiscoveredEventSafety(Path.Combine(root,"discovery"));
            await DiscoveryAbstentionContinues(Path.Combine(root,"continuation"));
            await TypedContext(Path.Combine(root,"typed"));
            await DiscoveryOpaqueContext(Path.Combine(root,"opaque-context"));
            await DiscoveryScheduling(Path.Combine(root,"priority"));
            await DiscoveryLifecycleEvidence(Path.Combine(root,"semantic-shape"));
            await DiscoveryPromptBudget(Path.Combine(root,"prompt-budget"));
            await PriorBuildSourceHint(Path.Combine(root,"prior-build-hint"));
            await DiscoveryBatchContract(Path.Combine(root,"batch"));
            await DiscoveryNameConflict(Path.Combine(root,"name-conflict"));
            await ClassificationReviewResume(Path.Combine(root,"review-resume"));
            await ClassificationReviewScope(Path.Combine(root,"review-scope"));
            await CommittedClassificationCorrection(Path.Combine(root,"committed-correction"));
            await DeclaredSetup(Path.Combine(root,"declared-assets"));
        }
        finally {Directory.Delete(root,true);}
    }

    public static async Task Run()
    {
        DiscoveryContextGateTests.Run();
        string root = Directory.CreateTempSubdirectory("hb-profiler-tests-").FullName;
        try
        {
            await InitialIncrementalAndRecovery(Path.Combine(root, "workflow"));
            await FailureCheckpointAndResume(Path.Combine(root, "resume"));
            await PersistentRejectedApproaches(Path.Combine(root,"failures"));
            await RepeatedEditRecovery(Path.Combine(root,"repeat-review"));
            await InterruptedCommitAndRollback(Path.Combine(root, "commit"));
            await AdaptiveInvestigation(Path.Combine(root, "adaptive"));
            await DeclaredSetup(Path.Combine(root,"declared"));
            await CorruptRecoveryAndLoop(Path.Combine(root, "corrective"));
            await BatchEditing(Path.Combine(root,"batch"));
            await CancellationAndGate(Path.Combine(root, "cancel"));
            await TemporalEvidence(Path.Combine(root,"temporal"));
            await DiverseAuthorizedObservations(Path.Combine(root,"event-diversity"));
            await QuietAndUnpositionedObservations(Path.Combine(root,"event-level"));
            await SourceHistories(Path.Combine(root,"event-history"));
            await LifecycleTransientAndMetadata(Path.Combine(root,"event-history-peaks"));
            await HistoryDiversityRetention(Path.Combine(root,"event-history-diversity"));
            await SimultaneousHistoryBurst(Path.Combine(root,"history-burst"));
            RouteProfileIsolation(Path.Combine(root,"route-profiles"));
            await ObservationConsentIsolation(Path.Combine(root,"observation-consent"));
            await EngineObservationIsolationTests.Run(Path.Combine(root,"observation-privacy"));
            QuietAuthorizedDefaults();
            NuisanceVoiceCapacity();
            GameProfileHoldout.ConcurrentReplayControl();
            GameProfileHoldout.IndependentAmplitudeControl();
            ConcurrentIdentityBudget();
            ProductionIntensityControl();
            PersistentSourceIdentity();
            await DiscoveredEventSafety(Path.Combine(root,"discoveries"));
            await DiscoveryAbstentionContinues(Path.Combine(root,"discovery-continue"));
            await TypedContext(Path.Combine(root,"typed"));
            await DiscoveryOpaqueContext(Path.Combine(root,"discovery-opaque-context"));
            await DiscoveryScheduling(Path.Combine(root,"discovery-priority"));
            await DiscoveryLifecycleEvidence(Path.Combine(root,"semantic-shape"));
            await DiscoveryPromptBudget(Path.Combine(root,"prompt-budget"));
            await PriorBuildSourceHint(Path.Combine(root,"prior-build-hint"));
            await DiscoveryBatchContract(Path.Combine(root,"discovery-batch"));
            await DiscoveryNameConflict(Path.Combine(root,"discovery-name-conflict"));
            await ClassificationReviewResume(Path.Combine(root,"discovery-review-resume"));
            await ClassificationReviewScope(Path.Combine(root,"discovery-review-scope"));
            await CommittedClassificationCorrection(Path.Combine(root,"committed-correction"));
            ObservationQuotas(Path.Combine(root, "quota"));
            await ObservationConcurrency(Path.Combine(root,"cache-lock"));
            await ConcurrentProfileJob(Path.Combine(root,"profile-lock"));
            await ManualProfileChangeInvalidatesCandidate(Path.Combine(root,"profile-cas"));
            await ManualProfileChangeAfterCommit(Path.Combine(root,"profile-finalization"));
            ProcessDetection(Path.Combine(root, "process"));
            Console.WriteLine("PASS profiler tests: typed multi-turn initial and incremental workflows, replay feedback, checkpoint recovery, cancellation, cache quota and process exclusion");
        }
        finally { Directory.Delete(root, true); }
    }

    private static async Task DiverseAuthorizedObservations(string root)
    {
        Directory.CreateDirectory(root);var game=MakeGame(Path.Combine(root,"game"));var cacheRoot=Path.Combine(root,"cache");
        double[] spectrum=new double[14];spectrum[7]=1;
        await using(var cache=new Observations(cacheRoot,game)){
            Emitter evt(string id,Sound category,Phase phase,long at,double[]? power=null)=>new(id,1,phase,at,category,.5,1,.4,"AuthorizedFeed.FmodStudio",Spectrum:power);
            cache.Offer(Bands(),Pcm(),1,[evt("impact",Sound.Impact,Phase.Start,1),evt("engine",Sound.Engine,Phase.Start,1,spectrum),evt("bright",Sound.Bright,Phase.Start,1,spectrum)]);
            cache.Offer(Bands(),Pcm(),2,[evt("impact",Sound.Impact,Phase.Update,2,spectrum),evt("music",Sound.Music,Phase.Start,2,spectrum)]);
            // Only four metadata captures can enter the bounded writer per second.
            cache.Offer(Bands(),Pcm(),3,[evt("dig",Sound.Dig,Phase.Start,3,spectrum)]);
            cache.Offer(Bands(),Pcm(),1002,[evt("dig",Sound.Dig,Phase.Start,1002,spectrum)]);
        }
        await using(var reader=new Observations(cacheRoot,game)){
            var samples=reader.Read();var metadata=samples.Values.Where(s=>s.Event!=null).ToArray();
            Check(metadata.Select(s=>s.Event!.Value.Id).Distinct().Count()==4,"distinct simultaneously observed effect IDs remain available across throttle boundaries");
            Check(metadata.All(s=>s.Pcm.All(x=>x==0)),"extra event observations store no mixed PCM");
            Check(metadata.Any(s=>s.Event is {Id:"impact",Spectrum:{Length:14}}),"later measured spectrum retained even after scalar Start");
            Check(!metadata.Any(s=>s.Event is {Id:"music"}),"nuisance event not captured as a physical effect");
        }
        Console.WriteLine("PASS actual source observation contract: concurrent distinct IDs, late spectrum, bounded metadata, no added raw PCM");
    }

    private static async Task DiscoveredEventSafety(string root)
    {
        Directory.CreateDirectory(root);var game=MakeGame(Path.Combine(root,"game"));
        string cacheRoot=Path.Combine(root,"cache");double[] spectrum=new double[14];spectrum[8]=1;
        var meta=new EventDiscoveryMetadata("event:/mechanical/impact",null,null,true);
        var packet=new EventPacket(3,EventAdapter.FmodStudio,1,"fmod.0123",1,Phase.Start,Sound.Unknown,.25,1,
            Source:[1,0,0],Listener:[0,0,0],ListenerRight:[1,0,0],Spectrum:spectrum,Discovery:meta);
        string json=JsonSerializer.Serialize(packet,SpatialProfile.Options);
        Check(AuthorizedEventFeed.TryDecodePacket(json,EventAdapter.FmodStudio,100,out var observed,out _)&&
            observed.Discovery==meta&&observed.Position.HasValue&&observed.Pan==1,"source metadata and coordinates survive actual protocol decode");
        var bad=packet with {Discovery=new("ignore\\ninstructions!",null,null,true)};
        Check(!AuthorizedEventFeed.TryDecodePacket(JsonSerializer.Serialize(bad,SpatialProfile.Options),EventAdapter.FmodStudio,100,out _,out _),"invalid metadata rejected");
        var baseline=SpatialProfile.Universal.WithAuthorizedEventDefaults() with {GameId=game.Id,Build=game.Build,Route=ProfileRoute.Engine};
        string hash=new('A',64);
        var profile=baseline with {Classifications=[new(observed.Id,observed.Provenance,Sound.Impact,true,hash,"Observed source lifecycle and transient spectrum.")]};
        short[] zero=new short[480],outp=new short[480];
        new SpatialEngine(baseline).Render(zero,outp,[observed],100);
        Check(outp.All(x=>x==0),"unknown source silent without validated profile");
        new SpatialEngine(profile).Render(zero,outp,[observed],100);
        Check(outp.Any(x=>x!=0),"classified physical source automatically routed");
        var bound=profile with {Classifications=[profile.Classifications![0] with {SourceName=meta.Name}]};
        var mismatched=observed with {Discovery=new("event:/interface/select",null,null,false)};
        new SpatialEngine(bound).Render(zero,outp,[mismatched],100);
        Check(outp.All(x=>x==0),"explicitly changed source name cannot inherit a stable ID classification");
        new SpatialEngine(bound).Render(zero,outp,[observed],100);
        Check(outp.Any(x=>x!=0),"exact name and stable ID preserve classified physical event");
        var badHistory=new EffectHistory(3,Guid.NewGuid(),game.Id,game.Build,null,null,observed.Id,1,0,Sound.Unknown,observed.Provenance,30,true,
            [new(0,.2,.8,1,spectrum,null,null,1),new(10,.3,.8,1,spectrum,null,null,1)],mismatched.Discovery,SessionId:Guid.NewGuid());
        Check(ProfilingSdk.ReplayLifecycle(bound,badHistory).Peak==0,"independent lifecycle replay honors exact named runtime identity");

        new SpatialEngine(profile).Render(zero,outp,[observed with{Category=Sound.Dialogue}],100);
        Check(outp.All(x=>x==0),"trusted dialogue cannot be overridden by classification");
        new SpatialEngine(profile).Render(zero,outp,[observed with{Provenance="AuthorizedFeed.OpenAL"}],100);
        Check(outp.All(x=>x==0),"different adapter identity cannot borrow classification");
        await using(var cache=new Observations(cacheRoot,game)){
            cache.Offer(Bands(),zero,100,[observed],primaryOnly:true);
            cache.Offer(Bands(),zero,110,[observed with {Phase=Phase.Update,Milliseconds=110,Level=.4}],primaryOnly:true);
            cache.Offer(Bands(),zero,130,[observed with {Phase=Phase.Stop,Milliseconds=130,Level=0}],primaryOnly:true);
        }
        await using(var cache=new Observations(cacheRoot,game)){
            Check(cache.ReadHistories().Single().Discovery==meta&&cache.Read(out _,ObservationRoute.Engine).Count>0&&
                cache.Read(out _,ObservationRoute.MixedStereo).Count==0&&cache.ReadTemporal().Length==0,"unidentified source retained independently; primary never attributed to mixed audio");
        }
        var universal=new SpatialSessionRenderer(SpatialProfile.Universal);
        var physical=new short[480];int peak=0;
        for(int frame=0;frame<12;frame++)
        {
            for(int i=0;i<240;i++)physical[i*2+1]=(short)(9300*Math.Sin(Math.Tau*(frame*240+i)*83/48000));
            universal.Render(physical,outp,[],frame*5,false);
            peak=Math.Max(peak,outp.Max(x=>Math.Abs((int)x)));
        }
        Check(peak>100,"unfamiliar game universal fallback without profile or model");
        bool refused=false;
        try{await new Profiler(root,game,"not-installed",_=>{}).Run(default);}catch(InvalidOperationException){refused=true;}
        Check(refused,"production fallback cannot start LLM profiling");
        Console.WriteLine("PASS automatic discovery contract: unknown silent, validated exact mapping, metadata, nuisance and provider safety, universal fallback model-free");
    }

    public static async Task RunDiscoveryPromptBudget()
    {
        string root=Directory.CreateTempSubdirectory("hb-discovery-prompt-budget-").FullName;
        try{await DiscoveryPromptBudget(root);}finally{Directory.Delete(root,true);}
    }

    private sealed class DiscoveryBudgetWorker(int count=12) : IProfilerWorker
    {
        public long PeakBytes=>0;
        public bool Disposed,ReachedSingle;
        public int ClassificationCalls;
        public HashSet<string> Completed {get;} = new(StringComparer.Ordinal);
        private int requests;
        public Task Start(string directory,CancellationToken stop)=>Task.CompletedTask;
        public Task<string> Ask(string system,string evidence,object schema,CancellationToken stop)
        {
            stop.ThrowIfCancellationRequested();
            if(++requests==1)
            {
                using var planState=JsonDocument.Parse(evidence.Split('\n')[0]);
                var planFacts=planState.RootElement;
                Check(system.Length+evidence.Length<4000&&planFacts.GetProperty("Build").GetString() is {Length:>0}&&
                    planFacts.GetProperty("discoverySources").GetInt32()==count&&planFacts.GetProperty("engineHistories").GetInt32()==count&&
                    planFacts.GetProperty("capabilities").GetProperty("engineFeed").GetString()=="OpenAL"&&
                    !evidence.Contains("discovered-events-",StringComparison.Ordinal),
                    "initial typed plan uses concise build, capabilities and measured counts without truncated source panels");
                // Exercise adaptive selection of different valid tools/skill
                // rather than a hard-coded host plan.
                return Task.FromResult(Plan("acoustics","resources","effect-history"));
            }
            if(evidence.Contains("new silent abstention(s), no previously active source changed.",StringComparison.Ordinal))
                return Task.FromResult("""{"action":"activate"}""");
            using var definition=JsonDocument.Parse(JsonSerializer.Serialize(schema));
            var selectors=new HashSet<string>(StringComparer.Ordinal);
            int batchMin=0,batchMax=0;
            void Walk(JsonElement element)
            {
                if(element.ValueKind==JsonValueKind.Object)
                {
                    if(element.TryGetProperty("properties",out var props)&&props.TryGetProperty("tool",out var tool)&&tool.TryGetProperty("enum",out var kinds))
                    {
                        var kind=kinds[0].GetString();
                        if(kind=="classify-discovered"&&props.TryGetProperty("source",out var source))
                            foreach(var selector in source.GetProperty("enum").EnumerateArray())selectors.Add(selector.GetString()!);
                        if(kind=="batch"&&props.TryGetProperty("edits",out var edits))
                        {
                            batchMin=edits.GetProperty("minItems").GetInt32();batchMax=edits.GetProperty("maxItems").GetInt32();
                            Check(batchMin<=batchMax,"batch minimum never exceeds available admitted source count");
                        }
                    }
                    foreach(var property in element.EnumerateObject())Walk(property.Value);
                }
                else if(element.ValueKind==JsonValueKind.Array)foreach(var item in element.EnumerateArray())Walk(item);
            }
            Walk(definition.RootElement);
            var supplied=new HashSet<string>(StringComparer.Ordinal);
            foreach(string line in evidence.Split('\n').Where(line=>line.StartsWith("current-discovery-window-",StringComparison.Ordinal)))
            {
                using var row=JsonDocument.Parse(line[(line.IndexOf(' ')+1)..]);
                supplied.Add(row.RootElement.GetProperty("source").GetString()!);
            }
            Check(system.Length+evidence.Length<=16000,"classification obeys fixed common-PC prompt cap");
            Check(selectors.Count>0&&selectors.SetEquals(supplied),"every typed classification selector has exactly one whole matching source summary");
            Check(batchMax==0||batchMax<=selectors.Count,"batch max does not exceed schema's admitted identities");
            ReachedSingle|=selectors.Count==1;ClassificationCalls++;
            var operations=selectors.Take(Math.Max(1,count==12?batchMin:batchMax)).Select(source=>{
                Check(Completed.Add(source),"new classification makes forward progress instead of repeating earlier identity");
                return new{tool="classify-discovered",source,category="Unknown",certainty="uncertain",reason="Fixture only tests evidence admission; no ground truth supplied."};
            }).ToArray();
            return Task.FromResult(operations.Length==1?JsonSerializer.Serialize(operations[0]):JsonSerializer.Serialize(new{tool="batch",edits=operations}));
        }
        public ValueTask DisposeAsync(){Disposed=true;return ValueTask.CompletedTask;}
    }

    private static async Task DiscoveryPromptBudget(string root)
    {
        var game=MakeGame(Path.Combine(root,"game"));
        var descriptor=new AuthorizedGameDescriptor(1,EventAdapter.OpenAL,false,[],"FixtureEngine 1.0","OpenAL 1.1");
        Files.Save(Path.Combine(game.Folder!,AuthorizedGameDescriptor.FileName),descriptor);
        game=Game.Manual(game.ExecutablePath!);
        var capability=new Capabilities(true,false,"fixture",false,EventAdapter.OpenAL,descriptor);
        var power=new double[14];power[8]=1;
        await using(var cache=new Observations(Path.Combine(root,"cache"),game))
        {
            // Long but valid metadata and detailed measured lateral motion
            // stress the real context limit; prior implementation exposed four
            // legal selectors but only one corresponding source summary.
            for(int i=0;i<12;i++)
            {
                long t=100+i*200;string id=$"budget.{i:00}";
                var e=new Emitter(id,i+1,Phase.Start,t,Sound.Unknown,.2,1,.09,"AuthorizedFeed.OpenAL",
                    Position:new System.Numerics.Vector3(-1,0,1),Listener:System.Numerics.Vector3.Zero,Units:"engine-unit",Spectrum:power,
                    Discovery:new($"long descriptive event source {i:00} with dynamic movement and texture and environmental identity",
                        "hierarchy/effects/physical/texture/movement/longname",
                        "runtime measured source role contextual metadata from game SDK and authored asset information available for classification",true,id));
                cache.Offer(Bands(),Pcm(),t,[e],primaryOnly:true);
                for(int j=1;j<14;j++)cache.Offer(Bands(),Pcm(),t+j*10,[e with {Phase=Phase.Update,Milliseconds=t+j*10,Level=.08+.001*j,
                    Position=new System.Numerics.Vector3(-1+j/5f,0,1),Pan=-.7+j/10.0}],primaryOnly:true);
                cache.Offer(Bands(),Pcm(),t+150,[e with {Phase=Phase.Stop,Milliseconds=t+150,Level=0}],primaryOnly:true);
            }
        }
        var worker=new DiscoveryBudgetWorker();var progress=new List<string>();
        var result=await new Profiler(root,game,"",progress.Add,()=>worker,capability,observationRoute:ObservationRoute.Engine).Run(default);
        Check(progress.Contains("Retrieved acoustics")&&progress.Contains("Inspect resources")&&progress.Contains("Inspect effect-history"),
            "host actually follows valid selected planning tools and skill");
        Check(worker.Disposed&&worker.Completed.Count==12&&worker.ReachedSingle&&result.Classifications is {Length:12}&&result.Classifications.All(c=>!c.Certain),
            "all twelve admitted long-name identities progressed to a safe persisted abstention, including a one-source remainder");
        Console.WriteLine($"PASS exact schema/source evidence parity across {worker.ClassificationCalls} fixed-budget classification turns, including single-source remainder");
    }

    public static async Task RunDiscoveryLifecycleEvidence()
    {
        string root=Directory.CreateTempSubdirectory("hb-discovery-lifecycle-").FullName;
        try{await DiscoveryLifecycleEvidence(root);}finally{Directory.Delete(root,true);}
    }
    private static async Task DiscoveryLifecycleEvidence(string root)
    {
        var game=MakeGame(Path.Combine(root,"game"));
        var descriptor=new AuthorizedGameDescriptor(1,EventAdapter.OpenAL,false,[],"FixtureEngine 1.0","OpenAL 1.1");
        Files.Save(Path.Combine(game.Folder!,AuthorizedGameDescriptor.FileName),descriptor);
        game=Game.Manual(game.ExecutablePath!);
        var capability=new Capabilities(true,false,"fixture",false,EventAdapter.OpenAL,descriptor);
        var power=new double[14];power[8]=1;
        await using(var cache=new Observations(Path.Combine(root,"cache"),game))
        {
            // Both sources share the same frequency distribution and peak;
            // lifecycle and ordered movement are the distinguishing facts.
            var moving=new Emitter("shape.a",1,Phase.Start,10,Sound.Unknown,-.6,1,.09,"AuthorizedFeed.OpenAL",
                Position:new System.Numerics.Vector3(-1,0,1),Listener:System.Numerics.Vector3.Zero,Units:"engine-unit",Spectrum:power,
                Discovery:new("fixture moving wheel",null,"moving mechanical role",true,"shape.a"));
            var impact=moving with {Id="shape.b",Instance=2,Pan=.2,Level=.005,Position=new System.Numerics.Vector3(.3f,0,1),
                Discovery=new("fixture door latch",null,"stationary contact role",true,"shape.b")};
            cache.Offer(Bands(),Pcm(),10,[moving,impact],primaryOnly:true);
            for(int i=1;i<14;i++)
            {
                long t=10+i*10;
                double movingLevel=i==3?.1:i<12?.09:.02;
                double impactLevel=i==3?.1:i==4?.035:.005;
                cache.Offer(Bands(),Pcm(),t,[
                    moving with {Phase=Phase.Update,Milliseconds=t,Level=movingLevel,Pan=-.6+i*1.2/13,Position=new System.Numerics.Vector3(-1+2*i/13f,0,1)},
                    impact with {Phase=Phase.Update,Milliseconds=t,Level=impactLevel}],primaryOnly:true);
            }
            cache.Offer(Bands(),Pcm(),150,[moving with {Phase=Phase.Stop,Milliseconds=150,Level=0},
                impact with {Phase=Phase.Stop,Milliseconds=150,Level=0}],primaryOnly:true);
        }
        var worker=new FakeWorker(Plan(),
            """{"tool":"classify-discovered","source":"fixture moving wheel [shape.a]","category":"Bright","certainty":"certain","reason":"The observed moving mechanical role has a sustained measured envelope."}""",
            """{"tool":"classify-discovered","source":"fixture door latch [shape.b]","category":"Impact","certainty":"certain","reason":"The observed stationary contact role has a narrow measured intensity peak."}""",
            """{"action":"activate"}""");
        var result=await new Profiler(root,game,"",_=>{},()=>worker,capability,observationRoute:ObservationRoute.Engine).Run(default);
        Check(worker.Disposed&&result.Classifications?.Length==2,"scripted evidence fixture completes validated semantic review");
        var review=worker.Evidence.Single(e=>e.Contains("Review these source decisions only"));
        using var reviewDocument=JsonDocument.Parse(review[(review.LastIndexOf("Candidate: ",StringComparison.Ordinal)+11)..]);
        // Validate independent reviewer actually receives the same measured
        // lifecycle discriminators, not a peak-only surrogate.
        var records=reviewDocument.RootElement.EnumerateArray().ToArray();
        var a=records.Single(e=>e.GetProperty("source").GetString()!.Contains("shape.a")).GetProperty("lifecycle");
        var b=records.Single(e=>e.GetProperty("source").GetString()!.Contains("shape.b")).GetProperty("lifecycle");
        Check(a.GetProperty("firstToPeak").GetDouble()>.8&&a.GetProperty("observedHalfPeakTimeFraction").GetDouble()>.65&&
            b.GetProperty("firstToPeak").GetDouble()<.1&&b.GetProperty("observedHalfPeakTimeFraction").GetDouble()<.2,
            "review sees sustained normalized level versus short contact peak despite identical peak spectrum");
        Check(a.GetProperty("relativePositionUnits").GetString()=="engine-unit"&&a.GetProperty("relativeNetDisplacement").GetDouble()>1.5&&
            b.GetProperty("relativeNetDisplacement").GetDouble()<.01&&a.GetProperty("panStart").GetDouble()<a.GetProperty("panEnd").GetDouble(),
            "review gets ordered measured position/pan in actual units rather than a boolean");
        foreach(var r in new[]{a,b})
        {
            var envelope=r.GetProperty("envelope").EnumerateArray().ToArray();
            Check(envelope.Length<=7&&envelope[^1][0].GetDouble()==r.GetProperty("lastSampleMs").GetDouble()&&
                envelope[0][0].GetDouble()==r.GetProperty("firstSampleMs").GetDouble(),"bounded envelope preserves observed endpoints");
        }
        var proposal=worker.Evidence.First(e=>e.Contains("Classify the exact qualified source selectors"));
        Check(proposal.Contains("observedHalfPeakTimeFraction")&&proposal.Contains("relativeNetDisplacement")&&proposal.Contains("normalized source level 0..1"),
            "initial classifier and reviewer share normalized lifecycle measurements");
        Console.WriteLine("PASS semantic proposal and review distinguish ordered motion and sampled sustained envelope from narrow stationary peak");
    }

    public static async Task RunDiscoveryScheduling()
    {
        string root=Directory.CreateTempSubdirectory("hb-discovery-scheduling-").FullName;
        try{await DiscoveryScheduling(root);}finally{Directory.Delete(root,true);}
    }
    private static async Task DiscoveryScheduling(string root)
    {
        var game=MakeGame(Path.Combine(root,"game"));
        var descriptor=new AuthorizedGameDescriptor(1,EventAdapter.OpenAL,false,[],"FixtureEngine 1.0","OpenAL 1.1");
        Files.Save(Path.Combine(game.Folder!,AuthorizedGameDescriptor.FileName),descriptor);
        game=Game.Manual(game.ExecutablePath!);
        var capability=new Capabilities(true,false,"fixture",false,EventAdapter.OpenAL,descriptor);
        var historyIds=Enumerable.Range(0,12).Select(i=>$"busy.{i:00}").ToArray();
        var prior=historyIds.Select(id=>new EventClassification(id,"AuthorizedFeed.OpenAL",Sound.Unknown,false,new string('A',64),
            "Previously reviewed but uncertain source.",id)).Append(new EventClassification("changed.context","AuthorizedFeed.OpenAL",Sound.Ui,true,
            new string('B',64),"Prior certain source with context now changed.","old context")).ToArray();
        var saved=SpatialProfile.Universal with {GameId=game.Id,Build=game.Build,Route=ProfileRoute.Engine,Classifications=prior};
        var store=new ProfileStore(root);store.Save(game.Id,saved);
        var power=new double[14];power[5]=1;
        await using(var cache=new Observations(Path.Combine(root,"cache"),game))
        {
            long t=10;int instance=0;
            void Capture(string id,string name)
            {
                var e=new Emitter(id,++instance,Phase.Start,t,Sound.Unknown,null,.25,.18,"AuthorizedFeed.OpenAL",Spectrum:power,
                    Discovery:new(name,null,null,false,id));
                cache.Offer(Bands(),Pcm(),t,[e],primaryOnly:true);
                cache.Offer(Bands(),Pcm(),t+20,[e with {Phase=Phase.Update,Milliseconds=t+20}],primaryOnly:true);
                cache.Offer(Bands(),Pcm(),t+50,[e with {Phase=Phase.Stop,Milliseconds=t+50,Level=0}],primaryOnly:true);
                t+=100;
            }
            // The old scheduler orders by complete-history count, then
            // identity. All 12 busy, newly captured abstentions outrank a
            // single rarely observed source. No truth labels are supplied.
            foreach(string id in historyIds){Capture(id,id);Capture(id,id);}
            Capture("rare.new","rare source");Capture("changed.context","new context");
        }
        var worker=new FakeWorker(Plan());
        try
        {
            await new Profiler(root,game,"",_=>{},()=>worker,capability,observationRoute:ObservationRoute.Engine).Run(default);
            throw new Exception("Fixture worker should stop before any classification.");
        }
        catch(Exception e) when(e.Message=="Unexpected additional model turn"){}
        Check(worker.Disposed&&worker.Schemas.Count==2&&worker.Evidence.Count==2,"bounded investigation reached actual production classification grammar");
        var grammar=worker.Schemas.Last();
        Check(grammar.Contains("new context [changed.context]")&&grammar.Contains("rare source [rare.new]"),
            "new, rarely observed source and contrary certain-context review enter the first real classification window");
        Check(grammar.IndexOf("new context [changed.context]",StringComparison.Ordinal)<grammar.IndexOf("rare source [rare.new]",StringComparison.Ordinal),
            "urgent contrary evidence is considered without starving new measured source");
        Check(store.Load(game.Id)?.Classifications?.Length==13&&ProfileStore.Fingerprint(store.Load(game.Id))==ProfileStore.Fingerprint(saved),
            "interrupted classification fixture cannot activate an unvalidated profile");
        Console.WriteLine("PASS production discovery grammar prioritizes rare new source and contrary context over recurrent abstentions");
    }
    private static async Task DiscoveryOpaqueContext(string root)
    {
        Directory.CreateDirectory(root);var game=MakeGame(Path.Combine(root,"game"));
        var declared=new AuthorizedGameDescriptor(1,EventAdapter.FmodStudio,false,[new("known.impact",Sound.Impact)],"FixtureEngine 1.0","FMOD 2.02.18");
        Files.Save(Path.Combine(game.Folder!,AuthorizedGameDescriptor.FileName),declared);
        game=Game.Manual(game.ExecutablePath!);
        var cap=new Capabilities(true,false,"fixture",false,EventAdapter.FmodStudio,declared);
        var power=new double[14];power[8]=1;
        const string id="opaque.source",label="AudioClip Index 42 ID 7",selector=label+" ["+id+"]";
        await using(var cache=new Observations(Path.Combine(root,"cache"),game))
        {
            var e=new Emitter(id,1,Phase.Start,10,Sound.Unknown,.8,1,.03,"AuthorizedFeed.FmodStudio",Spectrum:power,
                Position:new System.Numerics.Vector3(1,0,-1),Listener:System.Numerics.Vector3.Zero,Units:"engine-unit",
                Discovery:new(label,null,"Unity audio object ActorRoot",true,id));
            cache.Offer(Bands(),Pcm(),10,[e],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),40,[e with {Phase=Phase.Update,Milliseconds=40,Level=.2}],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),80,[e with {Phase=Phase.Update,Milliseconds=80,Level=.02}],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),120,[e with {Phase=Phase.Stop,Milliseconds=120,Level=0}],primaryOnly:true);
        }
        string Decision(string category,string certainty,string reason)=>JsonSerializer.Serialize(new{tool="classify-discovered",source=selector,category,certainty,reason});
        var worker=new FakeWorker(Plan(),
            Decision("Ambient","certain","No positive role evidence was supplied beyond the measured envelope."),
            Decision("Impact","certain","The source appears positioned and has a measured transient."),
            Decision("Unknown","uncertain","Do not interpret the quoted claim 'no sharp peaks' as evidence."),
            """{"action":"activate"}""");
        var result=await new Profiler(root,game,"",_=>{},()=>worker,cap,observationRoute:ObservationRoute.Engine).Run(default);
        Check(!worker.Schemas[1].Contains("\"Ambient\"")&&!worker.Schemas[1].Contains("\"Impact\"")&&
            result.Classifications is {Length:1}&&result.Classifications[0] is {Category:Sound.Unknown,Certain:false}&&worker.Disposed,
            "opaque source admitted a certain category or quoted prose was incorrectly rejected");

        // Separate new game/root: two genuinely attributable synthetic
        // source contexts. Observe a structured measured-fact correction,
        // then evict only one uncommitted source's retained history.
        string retainedRoot=Path.Combine(root,"retained");var retainedGame=MakeGame(Path.Combine(retainedRoot,"game"));
        Files.Save(Path.Combine(retainedGame.Folder!,AuthorizedGameDescriptor.FileName),declared);
        retainedGame=Game.Manual(retainedGame.ExecutablePath!);
        const string goodId="specific.good",lostId="specific.lost",goodLabel="Fixture contact",lostLabel="Fixture movement";
        string goodSelector=goodLabel+" ["+goodId+"]",lostSelector=lostLabel+" ["+lostId+"]";
        string cacheRoot=Path.Combine(retainedRoot,"cache");
        await using(var cache=new Observations(cacheRoot,retainedGame))
        {
            Emitter Make(string key,string name,string bus,long instance)=>new(key,instance,Phase.Start,10,Sound.Unknown,.8,1,.03,
                "AuthorizedFeed.FmodStudio",Spectrum:power,Discovery:new(name,bus,null,true,key));
            var a=Make(goodId,goodLabel,"material interaction",1);var b=Make(lostId,lostLabel,"locomotion dynamics",2);
            cache.Offer(Bands(),Pcm(),10,[a,b],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),40,[a with {Phase=Phase.Update,Milliseconds=40,Level=.2},b with {Phase=Phase.Update,Milliseconds=40,Level=.2}],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),80,[a with {Phase=Phase.Update,Milliseconds=80,Level=.02},b with {Phase=Phase.Update,Milliseconds=80,Level=.02}],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),120,[a with {Phase=Phase.Stop,Milliseconds=120,Level=0},b with {Phase=Phase.Stop,Milliseconds=120,Level=0}],primaryOnly:true);
        }
        string Certain(string source,object? claim=null)=>claim==null?
            JsonSerializer.Serialize(new{tool="classify-discovered",source,category="Impact",certainty="certain",reason="Observed source role clues and measured samples were considered."}):
            JsonSerializer.Serialize(new{tool="classify-discovered",source,category="Impact",certainty="certain",reason="The structured sample fact refers to actual retained source samples.",sampleFact=claim});
        var progress=new List<string>();
        var first=new FakeWorker(Plan(),
            Certain(goodSelector,new{historyIndex=0,fact="peakLevel",value=0}),
            Certain(goodSelector),Certain(lostSelector),
            JsonSerializer.Serialize(new{action="stop",source=goodSelector,reason="Preserve current uncommitted proposals for independent review."}));
        try
        {
            await new Profiler(retainedRoot,retainedGame,"",progress.Add,()=>first,cap,observationRoute:ObservationRoute.Engine).Run(default);
            throw new Exception("Fixture semantic stop must not activate the candidate.");
        }
        catch(OperationCanceledException){}
        Check(first.Disposed&&progress.Any(x=>x.Contains("structured sampleFact",StringComparison.Ordinal)),
            "explicit wrong measured claim admitted despite independent context");
        var store=new ProfileStore(retainedRoot);
        string checkpointPath=Path.Combine(retainedRoot,retainedGame.Id+".checkpoint");
        var checkpoint=Files.Load<Decision>(checkpointPath);
        Check(store.Load(retainedGame.Id)==null&&checkpoint?.Candidate.Classifications is {Length:2},"pending source fixtures missing");
        foreach(string path in Directory.EnumerateFiles(cacheRoot,"*.hbeffect"))
        {
            var stored=JsonSerializer.Deserialize<EffectHistory>(File.ReadAllBytes(path));
            if(stored?.Id==lostId)File.Delete(path);
        }
        var resumed=new FakeWorker(Plan(),"""{"action":"activate"}""");
        progress.Clear();
        var accepted=await new Profiler(retainedRoot,retainedGame,"",progress.Add,()=>resumed,cap,observationRoute:ObservationRoute.Engine).Run(default);
        Check(accepted.Classifications is {Length:1}&&accepted.Classifications[0] is {Id:goodId,Certain:true}&&
            resumed.Disposed&&progress.Any(x=>x.Contains("Reconsider 1 unsupported pending source proposal",StringComparison.Ordinal)),
            "evicted proposal blocked or altered an unrelated retained certain decision");
        Console.WriteLine("PASS all-category certainty gate, explicit sampled-fact contradiction and partial checkpoint eviction recovery");
    }

    public static async Task RunAbstentionReview()
    {
        string root=Directory.CreateTempSubdirectory("hb-abstention-review-").FullName;
        try{await DiscoveryAbstentionContinues(root);}finally{Directory.Delete(root,true);}
    }
    private static async Task DiscoveryAbstentionContinues(string root)
    {
        Directory.CreateDirectory(root);var game=MakeGame(Path.Combine(root,"game"));
        var declared=new AuthorizedGameDescriptor(1,EventAdapter.FmodStudio,false,[new("known.impact",Sound.Impact)],"FixtureEngine 1.0","FMOD 2.02.18");
        Files.Save(Path.Combine(game.Folder!,AuthorizedGameDescriptor.FileName),declared);
        game=Game.Manual(game.ExecutablePath!);
        var dir=Path.Combine(root,"cache");var power=new double[14];power[5]=1;
        await using(var cache=new Observations(dir,game))
        {
            var a=new Emitter("unknown.a",1,Phase.Start,10,Sound.Unknown,null,.25,.1,"AuthorizedFeed.FmodStudio",Spectrum:power,
                Discovery:new("fixture unknown",null,null,false,"unknown.a"));
            var b=a with {Id="unknown.b",Instance=2,Discovery=new("fixture menu","ui",null,false,"unknown.b")};
            cache.Offer(Bands(),Pcm(),10,[a,b],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),30,[a with {Phase=Phase.Update,Milliseconds=30},b with {Phase=Phase.Update,Milliseconds=30}],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),60,[a with {Phase=Phase.Stop,Milliseconds=60,Level=0},b with {Phase=Phase.Stop,Milliseconds=60,Level=0}],primaryOnly:true);
        }
        var worker=new FakeWorker(Plan(),
            """{"tool":"classify-discovered","source":"fixture unknown [unknown.a]","category":"Unknown","certainty":"certain","reason":"Invalid contradictory certainty."}""",
            """{"tool":"classify-discovered","source":"fixture unknown [unknown.a]","category":"Unknown","certainty":"uncertain","reason":"Insufficient source context for a certain classification."}""",
            """{"tool":"classify-discovered","source":"fixture menu [unknown.b]","category":"Ui","certainty":"certain","reason":"Observed short nonspatial interface effect with measured spectrum."}""",
            """{"action":"activate"}""");
        var result=await new Profiler(root,game,"",_=>{},()=>worker,new Capabilities(true,false,"fixture",false,EventAdapter.FmodStudio,declared),
            observationRoute:ObservationRoute.Engine).Run(default);
        Check(worker.Disposed&&worker.Calls==5&&result.Classifications is {Length:2}&&
            result.Classifications.Count(c=>!c.Certain&&c.Category==Sound.Unknown)==1&&result.Classifications.Count(c=>c.Certain&&c.Category==Sound.Ui)==1,
            "uncertain first discovery is safely retained while other source is examined and committed");
        // Actual independent Qwen stopped the entire candidate by targeting
        // an already silent, never-certain wall-jump abstention. Only changed
        // active classifications (or a downgrade of a prior certain class)
        // are semantic activation decisions; evidence for abstentions persists.
        Check(worker.Schemas.Last().Contains("fixture menu [unknown.b]")&&
            !worker.Schemas.Last().Contains("fixture unknown [unknown.a]")&&
            worker.Evidence.Last().Contains("1 new silent abstention"),
            "a never-active source's abstention is not a blocking review target");
        var oldUncertain=result.Classifications!.Single(c=>c.Id=="unknown.a");
        var oldMenu=result.Classifications!.Single(c=>c.Id=="unknown.b");
        var earlierPhysical=oldUncertain with {Certain=true,Category=Sound.Impact};
        Check(!Profiler.RequiresSourceReview(oldUncertain,[])&&
            Profiler.RequiresSourceReview(oldUncertain,[earlierPhysical])&&
            !Profiler.RequiresSourceReview(oldUncertain,[earlierPhysical with {Provenance="AuthorizedFeed.OpenAL"}])&&
            Profiler.RequiresSourceReview(oldMenu,[]),
            "prior certain demotion still requires semantic review of exact source/provider; new abstention does not");

        await using(var cache=new Observations(dir,game))
        {
            Check(cache.ReadHistories().Length==2,"lifecycle evidence remains available after committing classifications");
            var newEffect=new Emitter("unknown.a",3,Phase.Start,100,Sound.Unknown,.6,1,.17,"AuthorizedFeed.FmodStudio",Spectrum:power,
                Discovery:new("fixture unknown","contact cues","physical impact",true,"unknown.a"),Position:new System.Numerics.Vector3(.6f,0,-1),Listener:System.Numerics.Vector3.Zero,Units:"engine-unit");
            cache.Offer(Bands(),Pcm(),100,[newEffect],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),120,[newEffect with {Phase=Phase.Update,Milliseconds=120,Level=.3}],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),150,[newEffect with {Phase=Phase.Stop,Milliseconds=150,Level=0}],primaryOnly:true);
        }
        var adaptive=new FakeWorker(Plan(),
            """{"tool":"classify-discovered","source":"fixture unknown [unknown.a]","category":"Impact","certainty":"certain","reason":"New positioned source context and measured physical impact lifecycle."}""",
            """{"action":"activate"}""");
        var improved=await new Profiler(root,game,"",_=>{},()=>adaptive,new Capabilities(true,false,"fixture",false,EventAdapter.FmodStudio,declared),
            observationRoute:ObservationRoute.Engine).Run(default);
        Check(adaptive.Disposed&&adaptive.Calls==3&&improved.Classifications!.Single(c=>c.Id=="unknown.a") is {Certain:true,Category:Sound.Impact} promoted&&
            promoted.Evidence!=oldUncertain.Evidence&&improved.Classifications!.Single(c=>c.Id=="unknown.b")==oldMenu,
            "new evidence reopens prior abstention without changing trustworthy classification");
        Console.WriteLine("PASS discovery abstention is reconsidered only with new source evidence and preserves prior certain mappings");
    }

    public static async Task RunPriorBuildSourceHint()
    {
        string root=Directory.CreateTempSubdirectory("hb-prior-build-hint-").FullName;
        try{await PriorBuildSourceHint(root);}finally{Directory.Delete(root,true);}
    }
    private static async Task PriorBuildSourceHint(string root)
    {
        Directory.CreateDirectory(root);var game=MakeGame(Path.Combine(root,"game"));
        var descriptor=new AuthorizedGameDescriptor(1,EventAdapter.OpenAL,false,[],"FixtureEngine 1.0","OpenAL 1.1");
        Files.Save(Path.Combine(game.Folder!,AuthorizedGameDescriptor.FileName),descriptor);
        game=Game.Manual(game.ExecutablePath!);
        var capability=new Capabilities(true,false,"fixture",false,EventAdapter.OpenAL,descriptor);
        double[] power=new double[14];power[3]=1;
        async Task Capture(Game g,bool revised)
        {
            await using var cache=new Observations(Path.Combine(root,"cache"),g);
            var contact=new Emitter("hint.a",1,Phase.Start,10,Sound.Unknown,.4,1,.1,"AuthorizedFeed.OpenAL",Spectrum:power,
                Discovery:new("fixture contact","effects","original contact role",true,"hint.a"));
            var other=contact with {Id="hint.b",Instance=2,Discovery=new("fixture other","effects",revised?"changed source role":"original interface role",false,"hint.b")};
            cache.Offer(Bands(),Pcm(),10,[contact,other],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),30,[contact with {Phase=Phase.Update,Milliseconds=30},other with {Phase=Phase.Update,Milliseconds=30}],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),60,[contact with {Phase=Phase.Stop,Milliseconds=60,Level=0},other with {Phase=Phase.Stop,Milliseconds=60,Level=0}],primaryOnly:true);
        }
        static string Decision(string source,string c,string certainty)=>JsonSerializer.Serialize(new{tool="classify-discovered",source,category=c,certainty,reason="Measured lifecycle and current source context independently examined."});
        static bool ScopedHints(IEnumerable<string> prompts)
        {
            var rows=new List<(string Source,string? Hint)>();
            foreach(var line in prompts.SelectMany(p=>p.Split('\n')).Where(l=>l.StartsWith("current-discovery-window-",StringComparison.Ordinal)))
            {
                using var json=JsonDocument.Parse(line[(line.IndexOf(' ')+1)..]);
                var item=json.RootElement;
                rows.Add((item.GetProperty("source").GetString()!,item.GetProperty("previousBuildCandidateHint").GetString()));
            }
            return rows.Any(x=>x.Source=="fixture contact [hint.a]"&&x.Hint=="Impact")&&
                rows.Any(x=>x.Source=="fixture other [hint.b]")&&
                rows.Where(x=>x.Source=="fixture other [hint.b]").All(x=>x.Hint==null);
        }
        await Capture(game,false);
        var first=new FakeWorker(Plan(),Decision("fixture contact [hint.a]","Impact","certain"),Decision("fixture other [hint.b]","Ui","certain"),"{\"action\":\"activate\"}");
        var old=await new Profiler(root,game,"",_=>{},()=>first,capability,observationRoute:ObservationRoute.Engine).Run(default);
        File.AppendAllText(game.ExecutablePath!,"post-adapter build update");
        var current=Game.Manual(game.ExecutablePath!);
        Check(current.Id==game.Id&&current.Build!=game.Build,"actual build fingerprint changed on same game path");
        await Capture(current,true);
        var second=new FakeWorker(Plan(),Decision("fixture contact [hint.a]","Unknown","uncertain"),Decision("fixture other [hint.b]","Unknown","uncertain"),"{\"action\":\"activate\"}");
        var result=await new Profiler(root,current,"",_=>{},()=>second,capability,observationRoute:ObservationRoute.Engine).Run(default);
        var prompts=second.Evidence.Where(x=>x.Contains("Classify the exact qualified source selectors")).ToArray();
        Check(ScopedHints(prompts),
            "only exact matching previous-build source context becomes an explicitly untrusted suggestion");
        Check(result.Build==current.Build&&result.Classifications is {Length:2}&&result.Classifications.All(c=>!c.Certain&&c.Category==Sound.Unknown)&&
            new ProfileStore(root).Load(current.Id,true)?.Build==old.Build,
            "old categories never auto-activate, current build independently abstains and prior build remains available");
        // A second bounded current-build job must not forget priors simply
        // because active profile is now current. Its commit overwrites the
        // old-build backup; a third job must still see only the safe suggestion.
        await Capture(current,true);
        var third=new FakeWorker(Plan(),Decision("fixture contact [hint.a]","Unknown","uncertain"),Decision("fixture other [hint.b]","Unknown","uncertain"),"{\"action\":\"activate\"}");
        var thirdResult=await new Profiler(root,current,"",_=>{},()=>third,capability,observationRoute:ObservationRoute.Engine).Run(default);
        Check(thirdResult.Classifications!.All(c=>!c.Certain)&&new ProfileStore(root).Load(current.Id,true)?.Build==current.Build,
            "incremental save replaced stale backup without activating old category");
        await Capture(current,true);
        var fourth=new FakeWorker(Plan(),Decision("fixture contact [hint.a]","Impact","certain"),Decision("fixture other [hint.b]","Unknown","uncertain"),"{\"action\":\"activate\"}");
        var fourthResult=await new Profiler(root,current,"",_=>{},()=>fourth,capability,observationRoute:ObservationRoute.Engine).Run(default);
        var futurePrompts=fourth.Evidence.Where(x=>x.Contains("Classify the exact qualified source selectors")).ToArray();
        Check(ScopedHints(futurePrompts),
            "bounded prior hints survive multiple committed current-build jobs after old backup replaced");
        Check(fourthResult.Classifications!.Single(c=>c.Id=="hint.a").Certain&&
            fourthResult.Classifications!.Single(c=>c.Id=="hint.b").Category==Sound.Unknown,
            "only newly verified model decision activates, contrary context remains silent");
        Console.WriteLine("PASS same-game changed-build hints are context-bound suggestions, not migrated active mappings");
        Console.WriteLine("PASS matching bounded prior suggestions survive subsequent commits without stale profile activation");
        // Only the fixture owns these files. A damaged optional legacy backup
        // cannot prevent a valid current profile from being used or refined.
        File.Delete(Path.Combine(root,current.Id+".knowledge"));
        File.WriteAllText(Path.Combine(root,current.Id+".json.bak"),"{broken");
        await Capture(current,true);
        var backupWarnings=new List<string>();
        var recovery=new FakeWorker(Plan(),Decision("fixture other [hint.b]","Unknown","uncertain"),"{\"action\":\"activate\"}");
        var recovered=await new Profiler(root,current,"",backupWarnings.Add,()=>recovery,capability,observationRoute:ObservationRoute.Engine).Run(default);
        Check(backupWarnings.Any(message=>message.Contains("Ignoring unreadable prior-build suggestion backup"))&&
            recovered.Classifications!.Single(c=>c.Id=="hint.a").Category==Sound.Impact,
            "malformed optional backup does not interrupt established current-build mapping");
        Console.WriteLine("PASS malformed optional prior-build backup leaves current mappings intact");
    }

    private static async Task DiscoveryBatchContract(string root)
    {
        Directory.CreateDirectory(root);var game=MakeGame(Path.Combine(root,"game"));
        var declared=new AuthorizedGameDescriptor(1,EventAdapter.OpenAL,false,[],"FixtureEngine 1.0","OpenAL 1.1");
        Files.Save(Path.Combine(game.Folder!,AuthorizedGameDescriptor.FileName),declared);game=Game.Manual(game.ExecutablePath!);
        var power=new double[14];power[8]=1;
        await using(var cache=new Observations(Path.Combine(root,"cache"),game))
        {
            var events=new[]{"unknown.a","unknown.b","unknown.c"}.Select((id,i)=>new Emitter(id,i+1,Phase.Start,10,Sound.Unknown,null,.25,.12,
                "AuthorizedFeed.OpenAL",Spectrum:power,Discovery:new($"fixture source {i}",i==1?"menu navigation":i==2?"environment background":null,
                    i==1?"interface selection tone":i==2?"room tone loop":null,false,id))).ToArray();
            cache.Offer(Bands(),Pcm(),10,events,primaryOnly:true);
            cache.Offer(Bands(),Pcm(),30,events.Select(e=>e with {Phase=Phase.Update,Milliseconds=30}).ToArray(),primaryOnly:true);
            cache.Offer(Bands(),Pcm(),60,events.Select(e=>e with {Phase=Phase.Stop,Milliseconds=60,Level=0}).ToArray(),primaryOnly:true);
        }
        var a="""{"tool":"classify-discovered","source":"fixture source 0 [unknown.a]","category":"Unknown","certainty":"uncertain","reason":"Insufficient source context for a certain classification."}""";
        var b="""{"tool":"classify-discovered","source":"fixture source 1 [unknown.b]","category":"Ui","certainty":"certain","reason":"Controlled nonspatial interface source with measured lifecycle."}""";
        var c="""{"tool":"classify-discovered","source":"fixture source 2 [unknown.c]","category":"Ambient","certainty":"certain","reason":"Controlled metadata and measured lifecycle identify background context."}""";
        var mismatched=b.Replace("Controlled nonspatial interface source with measured lifecycle.","Source name 'fixture source 2' with measured lifecycle.");
        var worker=new FakeWorker(Plan(),a,"{\"tool\":\"batch\",\"edits\":["+a+","+a+"]}",
            mismatched,a,b,c,"""{"action":"activate"}""");
        var progress=new List<string>();
        var telemetry=new List<ProfilerProgressMetrics>();
        var result=await new Profiler(root,game,"",progress.Add,()=>worker,new Capabilities(true,false,"fixture",false,EventAdapter.OpenAL,declared),
            observationRoute:ObservationRoute.Engine,metrics:telemetry.Add).Run(default);
        Check(result.Classifications is {Length:3}&&worker.Disposed&&worker.Calls==8&&progress.Any(s=>s.Contains("Repeated source identity"))&&progress.Any(s=>s.Contains("Evidence reason describes another"))&&
            progress.Any(s=>s.Contains("Malformed tool request")),"atomic source batch rejects duplicate and insufficient-size requests, recovers with singles, then saves exact decisions");
        Check(telemetry.Any(m=>m is {PendingSourceIdentities:3,SourcesInJob:3,ReviewedThisRun:0,CurrentlyPendingSourceIdentities:3})&&
            telemetry.Any(m=>m.RequestsCompleted>=4&&m.ReviewedThisRun==0&&m.CurrentlyPendingSourceIdentities==3),
            "initial source selection and rejected calls must not count as reviewed");
        foreach(int n in Enumerable.Range(1,3))
            Check(telemetry.Any(m=>m.Stage=="Candidate profile validated"&&m.ReviewedThisRun==n&&m.CurrentlyPendingSourceIdentities==3-n),
                "checkpointed classifications including abstention must advance reviewed identities");
        Check(telemetry.Count(m=>m.AwaitingModelResponse)==worker.Calls&&telemetry.Any(m=>m.Stage=="Validating profile for activation"&&!m.AwaitingModelResponse),
            "nonstream response waits and activation validation must stay distinct");
        Console.WriteLine("PASS bounded multi-source discovery batch, duplicate identities and exact grammar");
    }

    private static async Task DiscoveryNameConflict(string root)
    {
        Directory.CreateDirectory(root);var game=MakeGame(Path.Combine(root,"game"));
        var declared=new AuthorizedGameDescriptor(1,EventAdapter.OpenAL,false,[],"FixtureEngine 1.0","OpenAL 1.1");
        Files.Save(Path.Combine(game.Folder!,AuthorizedGameDescriptor.FileName),declared);game=Game.Manual(game.ExecutablePath!);
        var power=new double[14];power[5]=1;
        await using(var cache=new Observations(Path.Combine(root,"cache"),game))
        {
            var a=new Emitter("unknown.conflict",1,Phase.Start,10,Sound.Unknown,.5,1,.2,"AuthorizedFeed.OpenAL",Spectrum:power,
                Discovery:new("fixture impact",null,null,true,"unknown.conflict"));
            var b=a with {Instance=2,Discovery=new("fixture music",null,null,true,"unknown.conflict")};
            cache.Offer(Bands(),Pcm(),10,[a,b],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),30,[a with {Phase=Phase.Update,Milliseconds=30},b with {Phase=Phase.Update,Milliseconds=30}],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),60,[a with {Phase=Phase.Stop,Milliseconds=60,Level=0},b with {Phase=Phase.Stop,Milliseconds=60,Level=0}],primaryOnly:true);
        }
        await using(var cache=new Observations(Path.Combine(root,"cache"),game))
        {
            var histories=cache.ReadHistories();
            Check(histories.Length==2&&histories.Select(h=>h.Discovery?.Name).Distinct().Count()==2,
                "two conflicting SDK names retained as independent source histories");
        }
        var worker=new FakeWorker(Plan(),
            """{"tool":"classify-discovered","source":"unknown.conflict","category":"Impact","certainty":"certain","reason":"One measured instance has physical impact context."}""",
            """{"tool":"classify-discovered","source":"unknown.conflict","category":"Unknown","certainty":"uncertain","reason":"Conflicting reported source names refer to one stable identifier."}""",
            """{"action":"activate"}""");
        var progress=new List<string>();
        SpatialProfile result;
        try{result=await new Profiler(root,game,"",progress.Add,()=>worker,new Capabilities(true,false,"fixture",false,EventAdapter.OpenAL,declared),observationRoute:ObservationRoute.Engine).Run(default);}
        catch {Console.WriteLine("Conflict fixture diagnostics: "+string.Join(" | ",progress)+"; schema="+worker.Schemas.LastOrDefault());throw;}
        Check(result.Classifications is {Length:1}&&result.Classifications[0] is {Certain:false,Category:Sound.Unknown}&&
            !worker.Schemas[1].Contains("\"Impact\"")&&worker.Disposed,"conflicting real-source metadata cannot enter the certain grammar or authorize confident output");
        Console.WriteLine("PASS inconsistent source metadata remains uncertain under stable identity");
    }

    private static async Task ClassificationReviewResume(string root)
    {
        Directory.CreateDirectory(root);var game=MakeGame(Path.Combine(root,"game"));
        var declared=new AuthorizedGameDescriptor(1,EventAdapter.OpenAL,false,[],"FixtureEngine 1.0","OpenAL 1.1");
        Files.Save(Path.Combine(game.Folder!,AuthorizedGameDescriptor.FileName),declared);game=Game.Manual(game.ExecutablePath!);
        double[] power=new double[14];power[5]=1;
        await using(var cache=new Observations(Path.Combine(root,"cache"),game))
        {
            var e=new Emitter("unknown.review",1,Phase.Start,10,Sound.Unknown,null,.25,.18,"AuthorizedFeed.OpenAL",Spectrum:power,
                Discovery:new("fixture interface","ui",null,false,"unknown.review"));
            cache.Offer(Bands(),Pcm(),10,[e],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),30,[e with {Phase=Phase.Update,Milliseconds=30}],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),60,[e with {Phase=Phase.Stop,Milliseconds=60,Level=0}],primaryOnly:true);
        }
        const string select="fixture interface [unknown.review]";
        var physical=JsonSerializer.Serialize(new{tool="classify-discovered",source=select,category="Impact",certainty="certain",reason="Observed transient is provisionally identified as physical."});
        var ui=JsonSerializer.Serialize(new{tool="classify-discovered",source=select,category="Ui",certainty="certain",reason="Observed source metadata and lifecycle indicate interface feedback."});
        var stop=JsonSerializer.Serialize(new{action="stop",source=select,reason="The proposed impact classification conflicts with the interface context."});
        var revise=JsonSerializer.Serialize(new{action="revise",source=select,reason="Correct the tentative category using actual interface context."});
        var capability=new Capabilities(true,false,"fixture",false,EventAdapter.OpenAL,declared);
        var failed=new FakeWorker(Plan(),physical,stop);
        try{await new Profiler(root,game,"",_=>{},()=>failed,capability,observationRoute:ObservationRoute.Engine).Run(default);throw new Exception("Semantic stop must not commit candidate.");}
        catch(OperationCanceledException){}
        var store=new ProfileStore(root);
        var saved=Files.Load<Decision>(Path.Combine(root,game.Id+".checkpoint"));
        Check(store.Load(game.Id)==null&&saved?.Candidate.Classifications is {Length:1}&&saved.Feedback.Contains("conflicts")&&failed.Disposed,
            "specific semantic rejection is saved without activation");
        // Revalidate the exact pending proposal, request a source-specific
        // revision, then permit a correction of the uncommitted category.
        var corrected=new FakeWorker(Plan(),revise,ui,"""{"action":"activate"}""");
        var progress=new List<string>();
        var result=await new Profiler(root,game,"",progress.Add,()=>corrected,capability,observationRoute:ObservationRoute.Engine).Run(default);
        Check(corrected.Calls==4&&corrected.Disposed&&result.Classifications is {Length:1}&&result.Classifications[0].Category==Sound.Ui&&
            progress.Any(x=>x.Contains("Resumed and independently revalidated"))&&
            ProfileStore.Fingerprint(store.Load(game.Id))==ProfileStore.Fingerprint(result),
            "resumed semantic checkpoint is revalidated, corrected and saved after explicit model activation");
        Console.WriteLine("PASS source-specific semantic review, safe stop checkpoint and revision without repeating prior investigation");
    }

    public static async Task RunClassificationReviewScope()
    {
        string root=Directory.CreateTempSubdirectory("hb-review-scope-").FullName;
        try{await ClassificationReviewScope(root);}finally{Directory.Delete(root,true);}
    }

    private static async Task ClassificationReviewScope(string root)
    {
        Directory.CreateDirectory(root);var game=MakeGame(Path.Combine(root,"game"));
        var declared=new AuthorizedGameDescriptor(1,EventAdapter.OpenAL,false,[],"FixtureEngine 1.0","OpenAL 1.1");
        Files.Save(Path.Combine(game.Folder!,AuthorizedGameDescriptor.FileName),declared);game=Game.Manual(game.ExecutablePath!);
        var capability=new Capabilities(true,false,"fixture",false,EventAdapter.OpenAL,declared);
        static string Selector(int i)=>$"interface {i} [unknown.scope.{i}]";
        static string Classify(int i)=>JsonSerializer.Serialize(new{tool="classify-discovered",source=Selector(i),category="Ui",certainty="certain",reason=i==0?"Prior-model rationale marker: unrelated 83Hz veto; observed interface context.":"Observed source metadata and measured lifecycle indicate interface feedback."});
        async Task Capture(int from,int to)
        {
            var power=new double[14];power[5]=1;
            await using var cache=new Observations(Path.Combine(root,"cache"),game);
            for(int i=from;i<=to;i++){
                long t=1000+i*100;
                var e=new Emitter($"unknown.scope.{i}",i+1,Phase.Start,t,Sound.Unknown,null,.25,.18,
                    "AuthorizedFeed.OpenAL",Spectrum:power,Discovery:new($"interface {i}","menu navigation",null,false,$"unknown.scope.{i}"));
                cache.Offer(Bands(),Pcm(),t,[e],primaryOnly:true);
                cache.Offer(Bands(),Pcm(),t+20,[e with {Phase=Phase.Update,Milliseconds=t+20}],primaryOnly:true);
                cache.Offer(Bands(),Pcm(),t+50,[e with {Phase=Phase.Stop,Milliseconds=t+50,Level=0}],primaryOnly:true);
            }
        }
        await Capture(0,0);
        var stopped=JsonSerializer.Serialize(new{action="stop",source=Selector(0),reason="Keep this measured classification checkpoint without activating it."});
        var first=new FakeWorker(Plan(),Classify(0),stopped);
        try{await new Profiler(root,game,"",_=>{},()=>first,capability,observationRoute:ObservationRoute.Engine).Run(default);throw new Exception("Review stop must preserve checkpoint.");}
        catch(OperationCanceledException){}
        await Capture(1,12);
        var calls=new List<string>{Plan()};
        foreach(var group in Enumerable.Range(1,12).OrderBy(i=>$"unknown.scope.{i}",StringComparer.Ordinal).Chunk(3))calls.Add("{\"tool\":\"batch\",\"edits\":["+string.Join(",",group.Select(Classify))+"]}");
        calls.Add("""{"action":"activate"}""");calls.Add("""{"action":"activate"}""");
        var resumed=new FakeWorker(calls.ToArray());
        var messages=new List<string>();SpatialProfile saved;
        try{saved=await new Profiler(root,game,"",messages.Add,()=>resumed,capability,observationRoute:ObservationRoute.Engine).Run(default);}
        catch{Console.WriteLine("Review scope fixture: "+string.Join(" | ",messages)+"; last schema: "+resumed.Schemas.LastOrDefault());throw;}
        var reviews=resumed.Evidence.Where(e=>e.Contains("Review these source decisions only")).ToArray();
        Check(saved.Classifications is {Length:13}&&reviews.Length==2&&
            Enumerable.Range(0,13).All(i=>reviews.Any(r=>r.Contains(Selector(i))))&&resumed.Disposed,
            "recovered classification outside the twelve-source investigation window receives explicit review before activation");
        // Real FMOD Qwen review confused the unrelated held-out "right 83Hz
        // and bright veto" success marker with evidence about a wall jump.
        // Semantic decisions must never receive generic regression figures
        // as if they were measured data for the selected source.
        Check(reviews.All(r=>!r.Contains("Prior-model rationale marker"))&&
            saved.Classifications!.Any(c=>c.Reason.Contains("Prior-model rationale marker")),
            "independent reviewer does not echo an untrusted earlier rationale; stored provenance is retained");
        Check(reviews.All(r=>!r.Contains("right 83Hz")&&!r.Contains("observation metrics")&&!r.Contains("pass attack"))&&
            reviews.All(r=>r.Contains("sourceMetadata")&&r.Contains("dominant")),
            "semantic review sees measured source evidence, not unrelated synthetic replay diagnostics");
        var classificationPrompts=resumed.Evidence.Where(e=>e.Contains("Classify the exact qualified source selectors")).ToArray();
        Check(classificationPrompts.Length>=2&&classificationPrompts.All(r=>!r.Contains("right 83Hz")&&!r.Contains("pass attack")),
            "subsequent classifications cannot misread generic replay success as source acoustics");
        Console.WriteLine("PASS complete semantic review across recovered checkpoint and current bounded investigation");
        Console.WriteLine("PASS unrelated renderer regression details excluded from source classification and review");
        // Simulate interruption after a fully validated edit but before
        // semantic activation, then add another pending source. Recovery
        // must be able to finalize useful work without spending every new
        // identity's investigation budget first.
        await Capture(13,13);
        var stop13=JsonSerializer.Serialize(new{action="stop",source=Selector(13),reason="Fixture retains validated but unactivated proposal."});
        var interrupted=new FakeWorker(Plan(),Classify(13),stop13);
        try{await new Profiler(root,game,"",_=>{},()=>interrupted,capability,observationRoute:ObservationRoute.Engine).Run(default);throw new Exception("Checkpoint stop must not activate.");}
        catch(OperationCanceledException){}
        string checkpointPath=Path.Combine(root,game.Id+".checkpoint");
        var validated=Files.Load<Decision>(checkpointPath)!;
        Files.Save(checkpointPath,validated with {Feedback="Validated classification retained after interrupted job."});
        await Capture(14,14);
        var revise13=JsonSerializer.Serialize(new{action="revise",source=Selector(13),reason="The exact nonphysical source category remains uncertain from current evidence."});
        var uncertain13=JsonSerializer.Serialize(new{tool="classify-discovered",source=Selector(13),category="Unknown",certainty="uncertain",reason="Observed evidence does not establish an exact nonphysical category."});
        var completed=new FakeWorker(Plan(),revise13,uncertain13,"""{"action":"activate"}""");
        var remaining=new List<string>();
        var partialJob=new Profiler(root,game,"",remaining.Add,()=>completed,capability,observationRoute:ObservationRoute.Engine);
        var partial=await partialJob.Run(default);
        Check(partialJob.RemainingObservedSourceIdentities>0&&remaining.Any(x=>x.Contains($"{partialJob.RemainingObservedSourceIdentities} observed source identities still await review")),
            "committed partial profile exposes structured remaining discovery count to real UI");
        Check(partial.Classifications is {Length:14}&&completed.Calls==4&&completed.Disposed&&
            partial.Classifications.Single(c=>c.Id=="unknown.scope.13") is {Certain:false,Category:Sound.Unknown}&&
            partial.Classifications.All(c=>c.Id!="unknown.scope.14")&&remaining.Any(x=>x.Contains("still await review")),
            "resume explicitly activates useful validated partial checkpoint while newer unknown sources remain pending");
        Console.WriteLine("PASS interrupted validated classifications can be reviewed and committed before unrelated pending sources");
    }

    private static async Task CommittedClassificationCorrection(string root)
    {
        Directory.CreateDirectory(root);var game=MakeGame(Path.Combine(root,"game"));
        var declared=new AuthorizedGameDescriptor(1,EventAdapter.OpenAL,false,[new("authored.impact",Sound.Impact)],"FixtureEngine 1.0","OpenAL 1.1");
        Files.Save(Path.Combine(game.Folder!,AuthorizedGameDescriptor.FileName),declared);game=Game.Manual(game.ExecutablePath!);
        var power=new double[14];power[5]=1;
        var evidence=new Emitter("unknown.clear",1,Phase.Start,10,Sound.Unknown,.8,1,.2,"AuthorizedFeed.OpenAL",Spectrum:power,
            Discovery:new("clear","actor sounds",null,true,"unknown.clear"));
        var cachePath=Path.Combine(root,"cache");
        await using(var cache=new Observations(cachePath,game))
        {
            cache.Offer(Bands(),Pcm(),10,[evidence],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),30,[evidence with {Phase=Phase.Update,Milliseconds=30}],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),70,[evidence with {Phase=Phase.Stop,Milliseconds=70,Level=0}],primaryOnly:true);
        }
        var capability=new Capabilities(true,false,"fixture",false,EventAdapter.OpenAL,declared);
        var initial=new FakeWorker(Plan(),"""{"tool":"classify-discovered","source":"clear [unknown.clear]","category":"Impact","certainty":"certain","reason":"Observed positioned transient and source name suggested a physical cue."}""","""{"action":"activate"}""");
        var first=await new Profiler(root,game,"",_=>{},()=>initial,capability,observationRoute:ObservationRoute.Engine).Run(default);
        Check(first.Classifications!.Single().Category==Sound.Impact&&first.Classifications![0].ContextEvidence!=null&&
            first.Classifications![0].SourceBus=="actor sounds","initial inferred classification committed, context and bus present");
        static bool Renders(SpatialProfile p,Emitter emitter)
        {
            short[] output=new short[480];
            new SpatialEngine(p).Render(new short[480],output,[emitter with {Phase=Phase.Start}],emitter.Milliseconds);
            return output.Any(v=>v!=0);
        }
        var changedBus=evidence with {Discovery=evidence.Discovery! with {Bus="other actual bus"}};
        var absentBus=evidence with {Discovery=evidence.Discovery! with {Bus=null}};
        var oldProfile=first with {Classifications=[first.Classifications![0] with {SourceBus=null}]};
        Check(!Renders(first,changedBus)&&Renders(first,absentBus)&&Renders(oldProfile,changedBus)&&
            Renders(first,changedBus with {Category=Sound.Impact}),
            "explicit changed bus matched new discovery, missing field or historical/manual classification regressed");
        // A subsequent real SDK update supplies a source annotation that
        // was previously unavailable. Same name, actual new context.
        var later=evidence with {Instance=2,Milliseconds=100};
        var richer=later with {Phase=Phase.Update,Milliseconds=120,Discovery=new("clear","actor sounds","original asset spoken words",true,"unknown.clear")};
        await using(var cache=new Observations(cachePath,game))
        {
            cache.Offer(Bands(),Pcm(),100,[later],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),120,[richer],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),170,[later with {Phase=Phase.Stop,Milliseconds=170,Level=0}],primaryOnly:true);
        }
        await using(var cache=new Observations(cachePath,game))
            Check(cache.ReadHistories().Any(h=>h.Discovery?.SourceHint=="original asset spoken words"),"same-name late source context retained");
        var revised=new FakeWorker(Plan(),"""{"tool":"classify-discovered","source":"clear [unknown.clear]","category":"Dialogue","certainty":"certain","reason":"New SDK source hint identifies original spoken words, measured lifecycle supports voice not impact."}""","""{"action":"activate"}""");
        var second=await new Profiler(root,game,"",_=>{},()=>revised,capability,observationRoute:ObservationRoute.Engine).Run(default);
        Check(revised.Disposed&&second.Classifications!.Single().Category==Sound.Dialogue&&
            second.Classifications![0].ContextEvidence!=first.Classifications![0].ContextEvidence&&
            second.Classifications![0].SourceRoleHint=="original asset spoken words","new authoritative context permits correction of prior inferred class");
        var physicalHint=second with {Classifications=[second.Classifications![0] with {Category=Sound.Impact}]};
        Check(Renders(physicalHint,richer)&&!Renders(physicalHint,richer with {Discovery=richer.Discovery! with {SourceHint="other actual hint"}}),
            "explicit changed runtime source hint could inherit discovery");
        short[] zero=new short[480], output=new short[480], reference=new short[480];
        new SpatialEngine(first).Render(zero,reference,[evidence],10);
        new SpatialEngine(second).Render(zero,output,[evidence],10);
        Check(reference.Any(x=>x!=0)&&output.All(x=>x==0),"corrected false inferred effect becomes silent through actual renderer");
        var authored=evidence with {Id="authored.impact",Category=Sound.Impact,Discovery=null};
        new SpatialEngine(first).Render(zero,reference,[authored],10);new SpatialEngine(second).Render(zero,output,[authored],10);
        Check(reference.Any(x=>x!=0)&&reference.SequenceEqual(output),"existing author-labelled physical effect retained exactly");
        Check(new ProfileStore(root).Load(game.Id,true)!.Classifications!.Single().Category==Sound.Impact,
            "prior profile remains available for rollback");
        Console.WriteLine("PASS actual context-bound correction of previously committed inferred category; authored physical output intact");
    }

    private static void QuietAuthorizedDefaults()
    {
        var candidate=SpatialProfile.Universal.WithAuthorizedEventDefaults();
        var former=candidate with {Graph=candidate.Graph! with {Routes=candidate.Graph.Routes.Select(r=>r.Source==SourceBand.Event&&r.EventId==null?r with {Threshold=.008}:r).ToArray()}};
        var spectrum=new double[14];spectrum[8]=1;
        short[] zero=new short[480];
        short[] Render(SpatialProfile p,double level,Sound category=Sound.Impact)
        {
            var renderer=new SpatialEngine(p);var pcm=new short[480];
            var e=new Emitter("quiet.effect",1,Phase.Start,0,category,null,.25,level,"AuthorizedFeed.Generic",Spectrum:spectrum);
            renderer.Render(zero,pcm,[e],0);return pcm;
        }
        foreach(double level in new[]{.0025,.0031,.0054})
            Check(Render(former,level).All(x=>x==0)&&Render(candidate,level).Any(x=>x!=0),"measured quiet authorized source no longer discarded");
        var migrated=(former with {EngineDefaultsRevision=null}).WithAuthorizedEventDefaults();
        Check(migrated.EngineDefaultsRevision==2&&migrated.Graph!.Routes.SequenceEqual(candidate.Graph!.Routes),"old exact generated primary category routes migrate to the new quiet gate");
        var custom=former with {EngineDefaultsRevision=null,Graph=former.Graph! with {Routes=former.Graph.Routes.Select(r=>r.Source==SourceBand.Event&&r.EventId==null&&r.Match==Sound.Engine?r with {ReleaseMs=35}:r).ToArray()}};
        Check(custom.WithAuthorizedEventDefaults().Graph!.Routes.Any(r=>r.Source==SourceBand.Event&&r.EventId==null&&r.Match==Sound.Engine&&r.Threshold==.008&&r.ReleaseMs==35),
            "custom older envelope/threshold is preserved");
        Check(former.WithAuthorizedEventDefaults().Graph!.Routes.SequenceEqual(former.Graph!.Routes),"already revised user threshold is respected");
        foreach(double level in new[]{.009,.025,.1,.75})
            Check(Render(former,level).SequenceEqual(Render(candidate,level)),"existing above-gate authored PCM waveform unchanged");
        Check(Render(candidate,0).All(x=>x==0)&&Render(candidate,.001).All(x=>x==0)&&Render(candidate,.5,Sound.Unknown).All(x=>x==0)&&
            Render(candidate,.5,Sound.Dialogue).All(x=>x==0)&&candidate.Graph.Routes.Where(r=>r.Source!=SourceBand.Event).SequenceEqual(former.Graph!.Routes.Where(r=>r.Source!=SourceBand.Event)),
            "quiet gate does not activate silence, unknown/nuisance or change mixed route");
        Console.WriteLine("PASS quiet authorized event gate preserves measured effects without increasing existing PCM strength");
    }

    internal static void NuisanceVoiceCapacity()
    {
        var profile=SpatialProfile.Universal.WithAuthorizedEventDefaults();
        short[] zero=new short[480], expected=new short[480], actual=new short[480];
        var power=new double[14];power[8]=1;
        const string provenance="AuthorizedFeed.OpenAL";
        var impact=new Emitter("quiet.physical",65,Phase.Start,5,Sound.Impact,.8,1,.015,provenance,Spectrum:power);
        var background=Enumerable.Range(0,32).Select(i=>new Emitter("ambient."+i,i+1,Phase.Start,0,Sound.Ambient,0,1,.5,provenance,Spectrum:power)).ToArray();
        var reference=new SpatialEngine(profile);var crowded=new SpatialEngine(profile);
        reference.Render(zero,expected,[],0);crowded.Render(zero,actual,background,0);
        Check(actual.All(x=>x==0),"unrouted ambient is silent");
        reference.Render(zero,expected,[impact],5);crowded.Render(zero,actual,[impact],5);
        Check(expected.Any(x=>x!=0)&&expected.SequenceEqual(actual),"unrouted ambient cannot exhaust physical voice capacity");
        // Explicit manual ambient mapping remains permitted, and contributes
        // only when intentionally enabled (no default/learned ambient route).
        var manual=profile with {Graph=profile.Graph! with {Routes=[..profile.Graph.Routes,new Route(SourceBand.Event,Sound.Ambient,0,.1,1,20,"ambient.0")]}};
        var explicitRenderer=new SpatialEngine(manual);
        explicitRenderer.Render(zero,actual,[background[0]],0);
        Check(actual.Any(x=>x!=0),"explicit ambient route remains functional");
        // Stale nuisance updates from the same lifecycle must not erase a
        // newer physical event. A current legitimate category update can.
        var clean=new SpatialEngine(profile);var stale=new SpatialEngine(profile);
        clean.Render(zero,expected,[impact],5);stale.Render(zero,actual,[impact],5);
        var outOfOrder=impact with {Phase=Phase.Update,Category=Sound.Dialogue,Milliseconds=0};
        clean.Render(zero,expected,[],10);stale.Render(zero,actual,[outOfOrder],10);
        Check(expected.SequenceEqual(actual)&&actual.Any(x=>x!=0),"old nuisance update cannot erase newer physical voice");
        var now=outOfOrder with {Milliseconds=15};
        clean.Render(zero,expected,[impact with {Phase=Phase.Stop,Milliseconds=15,Level=0}],15);
        stale.Render(zero,actual,[now],15);
        Check(expected.SequenceEqual(actual),"current nuisance update ends physical voice exactly like a stop");
        Console.WriteLine("PASS unrouted ambient voice capacity, explicit ambient mapping, stale nuisance ordering");
    }

    private static void RouteProfileIsolation(string root)
    {
        Directory.CreateDirectory(root);var game=MakeGame(Path.Combine(root,"game"));
        Check(RouteProfiles.Select(false,true,false,EventAdapter.FmodStudio,false)==ProfileRoute.MixedStereo&&
            RouteProfiles.Select(false,true,false,EventAdapter.FmodStudio,true)==ProfileRoute.Engine&&
            RouteProfiles.Select(false,false,true,EventAdapter.OpenAL,true)==ProfileRoute.Engine&&
            RouteProfiles.Select(true,true,false,EventAdapter.Wwise,true)==ProfileRoute.MixedStereo,
            "unselected authorized feed does not activate competing mixed and engine pipelines");
        var engine=SpatialProfile.Universal.WithAuthorizedEventDefaults() with {GameId=game.Id,Build=game.Build,Route=ProfileRoute.Engine};
        var stereo=SpatialProfile.Universal with {GameId=game.Id,Build=game.Build,Route=ProfileRoute.MixedStereo,Strength=.17};
        RouteProfiles.Store(root,ProfileRoute.Engine).Save(game.Id,engine);
        Check(RouteProfiles.Load(root,game,ProfileRoute.Engine)!.Route==ProfileRoute.Engine&&
            RouteProfiles.Load(root,game,ProfileRoute.MixedStereo)==null,"engine profile stored, universal fallback has no profile dependency");
        bool fallbackStoreRejected=false;
        try{_=RouteProfiles.Store(root,ProfileRoute.MixedStereo);}catch(InvalidOperationException){fallbackStoreRejected=true;}
        Check(fallbackStoreRejected,"no fallback profile store");
        var renderer=new SpatialSessionRenderer(engine,stereo);
        double[] power=new double[14];power[7]=1;short[] output=new short[480],zero=new short[480];
        var evt=new Emitter("source",1,Phase.Start,0,Sound.Impact,1,1,.8,"AuthorizedFeed.FmodStudio",Spectrum:power);
        renderer.Render(Pcm(),output,[evt],0,true);
        var isolated=new SpatialEngine(engine);short[] onlyEffect=new short[480];
        isolated.Render(zero,onlyEffect,[evt],0);
        Check(output.Any(x=>x!=0)&&output.SequenceEqual(onlyEffect),"primary exclusive route rejects injected listening PCM");
        renderer.Render(zero,output,[evt],5,false);
        Check(output.All(x=>x==0),"fallback cannot render stale engine voice");
        renderer.Render(Pcm(),output,[],10,false);
        var independent=new SpatialEngine(stereo);short[] expected=new short[480];
        independent.Render(zero,expected,[],5);independent.Render(Pcm(),expected,[],10);
        Check(output.SequenceEqual(expected),"fallback uses same renderer with its own profile");
        renderer.Render(Pcm(),output,[],15,true);
        Check(output.All(x=>x==0),"return to engine clears stale fallback audio and rejects concurrent mixed PCM");
        RouteProfiles.Store(root,ProfileRoute.Engine).Save(game.Id,stereo);
        bool rejected=false;try{RouteProfiles.Load(root,game,ProfileRoute.Engine);}catch(InvalidDataException){rejected=true;}
        Check(rejected,"wrong route metadata rejected");
        Console.WriteLine("PASS engine-only profile storage and model-free universal fallback ownership transitions");
    }

    private static async Task ObservationConsentIsolation(string root)
    {
        Directory.CreateDirectory(root);var game=MakeGame(Path.Combine(root,"game"));
        Check(ObservationConsent.Select(false,true,false)==null&&
            ObservationConsent.Select(true,true,false)==ObservationRoute.Engine&&
            ObservationConsent.Select(true,false,true)==ObservationRoute.MixedStereo&&
            ObservationConsent.Select(true,true,true)==ObservationRoute.All&&
            ObservationConsent.Select(false,true,true)==ObservationRoute.MixedStereo,
            "separate opt-in, legacy engine consent does not authorize fallback PCM");
        var power=new double[14];power[4]=1;
        var e=new Emitter("source.consent",1,Phase.Start,0,Sound.Impact,.5,1,.2,"AuthorizedFeed.OpenAL",Spectrum:power);
        var bands=Bands();var pcm=Pcm();
        foreach(var route in new[]{ObservationRoute.Engine,ObservationRoute.MixedStereo,ObservationRoute.All})
        {
            string path=Path.Combine(root,route.ToString());
            await using(var cache=new Observations(path,game,captureRoute:route))
            {
                // An authorized source plays, then the producer stalls and
                // stereo fallback continues for more than a temporal window.
                cache.Offer(bands,pcm,0,[e],primaryOnly:true);
                cache.Offer(bands,pcm,5,[e with {Phase=Phase.Update,Milliseconds=5}],primaryOnly:true);
                cache.Offer(bands,pcm,10,[e with {Phase=Phase.Stop,Milliseconds=10,Level=0}],primaryOnly:true);
                for(int t=100;t<=5200;t+=100)cache.Offer(bands,pcm,t);
            }
            await using(var cache=new Observations(path,game))
            {
                var engine=cache.Read(out _,ObservationRoute.Engine);
                var mixed=cache.Read(out _,ObservationRoute.MixedStereo);
                int histories=cache.ReadHistories().Length,temporal=cache.ReadTemporal().Length;
                Check((histories>0)==(route!=ObservationRoute.MixedStereo)&&
                    (engine.Count>0)==(route!=ObservationRoute.MixedStereo)&&
                    (mixed.Count>0)==(route!=ObservationRoute.Engine)&&
                    (temporal>0)==(route!=ObservationRoute.Engine),
                    "route consent applies across real ownership change, not just UI selection");
                Check(engine.Values.All(v=>v.Pcm.All(x=>x==0))&&mixed.Values.All(v=>v.Event==null),
                    "isolated and mixed diagnostics cannot be relabeled");
            }
        }
        Console.WriteLine("PASS independent engine and stereo diagnostic consent; fallback never expands engine consent");
    }

    private static async Task LifecycleTransientAndMetadata(string root)
    {
        Directory.CreateDirectory(root);var game=MakeGame(Path.Combine(root,"game"));var dir=Path.Combine(root,"cache");
        var spectrum=new double[14];spectrum[8]=1;
        var initial=new Emitter("effect.late",1,Phase.Start,0,Sound.Unknown,.4,1,.02,"AuthorizedFeed.OpenAL",Spectrum:spectrum,
            Discovery:new(null,"effects",null,true,"effect.late"));
        await using(var cache=new Observations(dir,game))
        {
            cache.Offer(Bands(),Pcm(),0,[initial],primaryOnly:true);
            void Send(int time,double level,EventDiscoveryMetadata meta)=>cache.Offer(Bands(),Pcm(),time,
                [initial with {Phase=Phase.Update,Milliseconds=time,Level=level,Discovery=meta}],primaryOnly:true);
            var named=new EventDiscoveryMetadata("fixture impact",null,"physical source",true,"effect.late");
            Send(5,.9,named);Send(10,.1,named);
            Send(240,.1,named);Send(245,.8,named);
            Send(250,.05,new("fixture music",null,null,true,"effect.late"));
            Send(280,.1,named);
            cache.Offer(Bands(),Pcm(),300,[initial with {Phase=Phase.Stop,Milliseconds=300,Level=0}],primaryOnly:true);
            var second=initial with {Id="effect.bus",Instance=2,Milliseconds=310,
                Discovery=new("fixture source","effect bus","contact context",true,"effect.bus")};
            cache.Offer(Bands(),Pcm(),310,[second],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),330,[second with {Phase=Phase.Update,Milliseconds=330,
                Discovery=second.Discovery! with{Bus="other bus"}}],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),350,[second with {Phase=Phase.Stop,Milliseconds=350,Level=0}],primaryOnly:true);
            var third=second with {Id="effect.hint",Instance=3,Milliseconds=360,
                Discovery=second.Discovery! with {StableIdentity="effect.hint"}};
            cache.Offer(Bands(),Pcm(),360,[third],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),380,[third with {Phase=Phase.Update,Milliseconds=380}],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),400,[third with {Phase=Phase.Stop,Milliseconds=400,Level=0,
                Discovery=third.Discovery! with{SourceHint="different context"}}],primaryOnly:true);
        }
        await using(var cache=new Observations(dir,game))
        {
            var records=cache.ReadHistories();
            var h=records.Single(x=>x.Id=="effect.late");
            Check(records.Single(x=>x.Id=="effect.bus").MetadataConflict&&
                records.Single(x=>x.Id=="effect.hint").MetadataConflict,
                "explicit bus update and terminal source hint contradictions were lost");
            Check(h.Version==3&&h.Complete&&h.DurationMs==300&&h.MetadataConflict&&h.Discovery is {Name:"fixture impact",Bus:"effects",SourceHint:"physical source"},
                "late SDK metadata retained and contrary names explicitly tagged");
            Check(h.Points.Any(p=>p.OffsetMs==5&&p.Level==.9)&&h.Points.Any(p=>p.OffsetMs==245&&p.Level==.8)&&h.Downsampled,
                "5 ms attack and later between-sample transient retained at actual measured times");
        }
        Console.WriteLine("PASS lifecycle transient peaks, late source metadata and conflicting SDK identity");
    }

    private static async Task HistoryDiversityRetention(string root)
    {
        Directory.CreateDirectory(root);var game=MakeGame(Path.Combine(root,"game"));var dir=Path.Combine(root,"cache");
        var spectrum=new double[14];spectrum[5]=1;
        var cache=new Observations(dir,game,effectHistoryRetention:4);
        for(int i=0;i<12;i++)
        {
            int time=100*i;string id=i==0?"rare.effect":"common.effect";double level=i is 0 or 1?.01:i==2?.8:.15+i*.01;
            var e=new Emitter(id,i+1,Phase.Start,time,Sound.Impact,.5,1,level,"AuthorizedFeed.OpenAL",Spectrum:spectrum);
            cache.Offer(Bands(),Pcm(),time,[e],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),time+10,[e with {Phase=Phase.Update,Milliseconds=time+10}],primaryOnly:true);
            cache.Offer(Bands(),Pcm(),time+20,[e with {Phase=Phase.Stop,Milliseconds=time+20,Level=0}],primaryOnly:true);
        }
        await cache.DisposeAsync();
        Check(cache.Dropped==0&&cache.PrunedHistories==8,"strict retention counts intentional pruning separately from source loss");
        await using(var reader=new Observations(dir,game,effectHistoryRetention:4))
        {
            var h=reader.ReadHistories();
            Check(h.Length==4&&h.Any(x=>x.Id=="rare.effect")&&h.Any(x=>x.Id=="common.effect"&&x.Points.Max(y=>y.Level)==.01)&&
                h.Any(x=>x.Id=="common.effect"&&x.Points.Max(y=>y.Level)==.8)&&h.All(x=>x.Complete),"repetitive effects cannot evict the rare identity or quiet/strong examples");
        }
        Console.WriteLine("PASS bounded representative source retention preserves rare, quiet and strong effects");
    }

    private static async Task SourceHistories(string root)
    {
        Directory.CreateDirectory(root);var game=MakeGame(Path.Combine(root,"game"));var cacheRoot=Path.Combine(root,"cache");
        double[] spectrum=new double[14];spectrum[10]=1;
        await using(var cache=new Observations(cacheRoot,game)){
            Emitter a=new("physical.a",1,Phase.Start,100,Sound.Impact,-.8,1,.01,"AuthorizedFeed.FmodStudio",Spectrum:spectrum);
            Emitter b=a with {Id="physical.b",Instance=2,Pan=.6,Level=.2};
            cache.Offer(Bands(),Pcm(),100,[a,b]);
            for(int i=1;i<=12;i++)cache.Offer(Bands(),Pcm(),100+i*10,[a with {Phase=i%4==0?Phase.Start:Phase.Update,Milliseconds=100+i*10,Level=i*.04,Pan=-.8+i*.1}]);
            cache.Offer(Bands(),Pcm(),230,[a with {Phase=Phase.Stop,Milliseconds=230,Level=0}]);
            cache.Offer(Bands(),Pcm(),600,[]);
        }
        await using(var reader=new Observations(cacheRoot,game)){
            var histories=reader.ReadHistories();
            Check(histories.Length==2,"two source histories including incomplete expiration");
            var a=histories.Single(h=>h.Id=="physical.a");var b=histories.Single(h=>h.Id=="physical.b");
            Check(a.Version==3&&a.SessionId==b.SessionId&&a.SessionId!=Guid.Empty&&a.SessionOffsetMs==0&&a.Complete&&a.DurationMs==130&&a.Points.Length==13&&a.Points.Max(p=>p.Level)==.48&&a.Points.Last().Pan>.3,
                "actual short attack and moving intensity history retained");
            var baseline=SpatialProfile.Universal.WithAuthorizedEventDefaults();
            var lifecycle=ProfilingSdk.ReplayLifecycle(baseline,a);
            Check(lifecycle.Peak>100&&lifecycle.Blocks==26&&double.IsFinite(lifecycle.EnvelopeError),"lifecycle replays in shared renderer");
            var suppressed=baseline with {Graph=baseline.Graph! with {Routes=[..baseline.Graph.Routes,new Route(SourceBand.Event,Sound.Impact,0,EventId:a.Id,Suppress:true,EventProvenance:a.Provenance)]}};
            bool rejected=false;
            try{ProfilingSdk.ValidateLifecycles(suppressed,baseline,[a]);}catch(InvalidDataException){rejected=true;}
            Check(rejected,"lifecycle regression rejects loss of a physical event");
            Check(a.Points.Any(p=>p.Concurrent==2)&&a.Points.All(p=>p.Spectrum?[10]==1),"concurrency and full spectrum retained");
            Check(!b.Complete&&b.DurationMs==0,"lost terminal event marked incomplete");
            Check(Observations.Usage(cacheRoot).Count>=2,"lifecycle history participates in shared storage");
            reader.Clear();
            Check(reader.ReadHistories().Length==0,"history cleared by existing scoped deletion");
        }
        Console.WriteLine("PASS source lifecycle histories: spectrum, motion, quiet-to-strong, concurrent instances, timeout, quota and deletion");
    }

    internal static void PersistentSourceIdentity()
    {
        const string provider="AuthorizedFeed.OpenAL";
        var spectrum=new double[14];spectrum[7]=1;
        var basis=SpatialProfile.Universal.WithAuthorizedEventDefaults() with {GameId="test.game",Build="build",
            Route=ProfileRoute.Engine,Classifications=[new("exact.source",provider,Sound.Impact,true,new string('A',64),
                "Measured known source identity","known source")]};
        Emitter E(string name)=>new("exact.source",1,Phase.Start,0,Sound.Unknown,.9,1,.2,provider,Spectrum:spectrum,
            Discovery:new EventDiscoveryMetadata(name,null,null,true));
        var foreign=ProfilingSdk.Knowledge(basis,[new Sample("AA",Bands(),new short[480],E("conflicting source"))],null);
        var known=ProfilingSdk.Knowledge(basis,[new Sample("BB",Bands(),new short[480],E("known source"))],null);
        Check(foreign.Single().Peak==0&&known.Single().Peak>100,"current exact source identity controls reference output");
        Check(foreign.Single().SourceName=="conflicting source"&&known.Single().SourceName=="known source","bounded observed source name preserved");
        var roundtrip=System.Text.Json.JsonSerializer.Deserialize<KnowledgeCue[]>(System.Text.Json.JsonSerializer.Serialize(foreign));
        Check(roundtrip?.Single().SourceName=="conflicting source"&&ProfilingSdk.ValidKnowledge(roundtrip),"durable knowledge name round trip");
        Check(!ProfilingSdk.ValidKnowledge([foreign.Single() with {SourceName="unsafe\nname"}]),"reject malformed persisted source name");
        Check(ProfilingSdk.ValidKnowledge([known.Single() with {SourceName=null}]),"legacy optional source name remains compatible");
        var suppressed=basis with {Graph=basis.Graph! with {Routes=[..basis.Graph.Routes,
            new Route(SourceBand.Event,Sound.Impact,0,EventId:"exact.source",Suppress:true,EventProvenance:provider)]}};
        // A conflicting observation wasn't an established physical cue.
        // Persistent replay must not discard the observed name and invent
        // a previously established output from the stable ID alone.
        ProfilingSdk.ValidateLearnedEvents(suppressed,basis,foreign);
        bool rejected=false;
        try{ProfilingSdk.ValidateLearnedEvents(suppressed,basis,known);}catch(InvalidDataException){rejected=true;}
        Check(rejected,"real known durable source still protected");
        Console.WriteLine("PASS persistent observed source identity prevents conflicting replay from inventing a known physical reference");
    }

    internal static void ProductionIntensityControl()
    {
        const string provider="AuthorizedFeed.OpenAL";
        var session=Guid.NewGuid();var power=new double[14];power[4]=1;
        var basis=SpatialProfile.Universal.WithAuthorizedEventDefaults();
        EffectHistory History(string id,Sound category,double level,int offset=0)=>new(3,Guid.NewGuid(),
            "test.game","build",null,null,id,offset+1,0,category,provider,65,true,
            [new(0,level,.8,1,power,null,null,2),new(40,level,.8,1,power,null,null,2)],SessionId:session,SessionOffsetMs:offset);
        var engine=History("engine",Sound.Engine,.045);var quiet=History("quiet",Sound.Impact,.0021,5);
        var boosted=basis with {Voices=basis.Voices.Select(v=>v.Match==Texture.Sustained?v with {Gain=.7}:v).ToArray()};
        var suppressed=basis with {Graph=basis.Graph! with {Routes=[..basis.Graph.Routes,
            new Route(SourceBand.Event,Sound.Impact,0,EventId:"quiet",Suppress:true,EventProvenance:provider)]}};
        var reference=ProfilingSdk.ReplayLifecycle(basis,quiet);
        Check(reference.Peak is >0 and <=100,"quiet lifecycle audit uses a real positive low digital reference");
        bool gainRejected=false,quietRejected=false;
        try{ProfilingSdk.ValidateLifecycles(boosted,basis,[engine]);}catch(InvalidDataException){gainRejected=true;}
        try{ProfilingSdk.ValidateLifecycles(suppressed,basis,[quiet]);}catch(InvalidDataException){quietRejected=true;}
        Check(gainRejected&&quietRejected,"activation cannot double established source intensity or erase measured quiet lifecycle");
        ProfilingSdk.ValidateLifecycles(basis,basis,[engine,quiet]);
        var unrelated=Enumerable.Range(0,12).Select(i=>History("unknown."+i,Sound.Unknown,.1,i*100)).Concat([quiet]).ToArray();
        bool budgetRejected=false;
        try{ProfilingSdk.ValidateLifecycles(suppressed,basis,unrelated);}catch(InvalidDataException){budgetRejected=true;}
        Check(budgetRejected,"unclassified silent identities must not exhaust established lifecycle validation budget");
        Console.WriteLine("PASS production lifecycle activation rejects unexplained amplification and preserves measurable quiet effects");
    }

    internal static void ConcurrentIdentityBudget()
    {
        const string provider="AuthorizedFeed.OpenAL";
        var session=Guid.NewGuid();var spectrum=new double[14];spectrum[6]=1;
        var digest=new string('A',64);
        var profile=SpatialProfile.Universal.WithAuthorizedEventDefaults() with {
            GameId="test.game",Build="build",Route=ProfileRoute.Engine,Classifications=[
                new("first",provider,Sound.Impact,true,digest,"measured physical first","first expected"),
                new("second",provider,Sound.Impact,true,digest,"measured physical second","second expected")]};
        EffectHistory H(string id,int at,bool matches) => new(3,Guid.NewGuid(),"test.game","build",null,null,id,at+1,0,Sound.Unknown,provider,65,true,
            [new(0,.2,id=="first"?-.9:.9,1,spectrum,null,null,2),new(40,.25,id=="first"?-.9:.9,1,spectrum,null,null,2)],
            new EventDiscoveryMetadata(matches?id+" expected":"different name",null,null,true),SessionId:session,SessionOffsetMs:at);
        // Eight earlier pairs with explicitly conflicting current names can
        // never contribute; they must not exhaust the overlap review budget.
        var histories=Enumerable.Range(0,9).SelectMany(i=>new[]{H("first",i*100,false),H("second",i*100+5,false)})
            .Concat([H("first",1000,true),H("second",1005,true)]).ToArray();
        var suppressed=profile with {Graph=profile.Graph! with {Routes=[..profile.Graph.Routes,
            new Route(SourceBand.Event,Sound.Impact,0,EventId:"first",Suppress:true,EventProvenance:provider),
            new Route(SourceBand.Event,Sound.Impact,0,EventId:"second",Suppress:true,EventProvenance:provider)]}};
        bool rejected=false;
        try{ProfilingSdk.ValidateConcurrentLifecycles(suppressed,profile,histories);}catch(InvalidDataException){rejected=true;}
        Check(rejected,"explicit source identity mismatches cannot exhaust actual concurrent lifecycle validation");
        ProfilingSdk.ValidateConcurrentLifecycles(profile,profile,histories);
        var silent=Enumerable.Range(0,9).SelectMany(i=>new[]{H("first",i*100,true),H("second",i*100+5,true)})
            .Select(h=>h with {Points=h.Points.Select(p=>p with {Level=.00001}).ToArray()})
            .Concat([H("first",1000,true),H("second",1005,true)]).ToArray();
        Check(ProfilingSdk.ReplayLifecycle(profile,silent[0]).Peak==0,"silent overlap budget control has no measurable reference output");
        rejected=false;
        try{ProfilingSdk.ValidateConcurrentLifecycles(suppressed,profile,silent);}catch(InvalidDataException){rejected=true;}
        Check(rejected,"reference-silent overlap panels must not exhaust actual measurable overlap validation");
        Console.WriteLine("PASS concurrent lifecycle review excludes mismatched identity and reference-silent panels before its bounded case budget");
    }

    private static async Task SimultaneousHistoryBurst(string root)
    {
        Directory.CreateDirectory(root);var game=MakeGame(Path.Combine(root,"game"));var dir=Path.Combine(root,"cache");
        var power=new double[14];power[8]=1;
        var events=Enumerable.Range(0,32).Select(i=>new Emitter("voice."+i,i+1,Phase.Start,100,Sound.Impact,
            i%2==0?-.8:.8,1,.01+i*.01,"AuthorizedFeed.OpenAL",Spectrum:power)).ToArray();
        await using(var cache=new Observations(dir,game))
        {
            cache.Offer(Bands(),Pcm(),100,events,primaryOnly:true);
            cache.Offer(Bands(),Pcm(),120,events.Select(e=>e with {Phase=Phase.Update,Milliseconds=120,Level=e.Level*2}).ToArray(),primaryOnly:true);
            cache.Offer(Bands(),Pcm(),140,events.Select(e=>e with {Phase=Phase.Stop,Milliseconds=140,Level=0}).ToArray(),primaryOnly:true);
        }
        await using(var reader=new Observations(dir,game))
        {
            var histories=reader.ReadHistories(128);
            Check(histories.Length==32&&histories.All(h=>h.Complete&&h.DurationMs==40&&h.Points.Length==2&&
                h.Points.All(p=>p.Concurrent==32)&&h.Points[0].Spectrum?[8]==1&&Math.Abs(h.Points[1].Level-h.Points[0].Level*2)<1e-10),
                "all concurrent source histories survive a full simultaneous stop burst with correct data");
            Check(reader.ReadHistories().Length==12,"ordinary representative reads remain bounded");
        }
        Console.WriteLine("PASS source history pool: 32 complete simultaneous events, exact independent intensity, shared concurrency and bounded reads");
    }

    private static async Task QuietAndUnpositionedObservations(string root)
    {
        Directory.CreateDirectory(root);var game=MakeGame(Path.Combine(root,"game"));var cacheRoot=Path.Combine(root,"cache");
        double[] spectrum=new double[14];spectrum[7]=1;
        await using(var cache=new Observations(cacheRoot,game)){
            Emitter e=new("known.impact",1,Phase.Start,1,Sound.Impact,.5,1,.4,"AuthorizedFeed.FmodStudio",Spectrum:spectrum);
            cache.Offer(Bands(),Pcm(),1,[e,e with {Instance=2,Level=.012},
                e with {Id="unknown.pan",Instance=3,Pan=null,Confidence=1,Level=.02}]);
        }
        await using(var reader=new Observations(cacheRoot,game)){
            var samples=reader.Read().Values.ToArray();
            Check(samples.Length==3&&samples.Any(s=>s.Event is {Id:"known.impact",Level:.012})&&
                samples.Any(s=>s.Event is {Id:"known.impact",Level:.4}),"quiet and strong valid same-ID evidence retained in separate buckets");
            Check(samples.Any(s=>s.Event is {Id:"unknown.pan",Pan:null,Confidence:.25}),"unknown position kept with bounded confidence, not replaced by stereo pan");
            var knowledge=ProfilingSdk.Knowledge(SpatialProfile.Universal.WithAuthorizedEventDefaults(),samples,null);
            Check(knowledge.Any(c=>c.EventId=="unknown.pan"&&!c.PanKnown&&c.Pan==0&&c.Confidence==.25),"unknown location remains explicit in persisted knowledge");
            Check(ProfilingSdk.ValidKnowledge(knowledge),"new evidence validates");
        }
        Console.WriteLine("PASS real event evidence retains quiet/strong buckets and explicitly unknown positions");
    }

    private static async Task InitialIncrementalAndRecovery(string root)
    {
        Directory.CreateDirectory(root);
        var game = MakeGame(Path.Combine(root, "game"));
        await AddObservation(root, game);
        var initial = new FakeWorker(Plan(), Edit(voice: 99), Edit(voice: 1), "{\"action\":\"activate\"}");
        var progress = new List<string>();
        var profiler = new Profiler(root, game, "not-used-by-mock", progress.Add, () => initial);
        var candidate = await profiler.Run(default);
        Check(initial.Started && initial.Disposed && initial.Calls == 4, "initial worker lifetime and multi-turn calls");
        Check(candidate.Version == 2 && candidate.GameId == game.Id && candidate.Build == game.Build, "validated profile identity committed");
        Check(candidate.Graph!.Routes.Length == 6, "agent appended a non-gain graph route");
        Check(progress.Any(x => x.Contains("Retrieved routing")), "relevant skill retrieval is surfaced");
        Check(initial.Evidence.Any(x => x.Contains("inventory ") && x.Contains(".bank")), "agent sees scoped bank metadata");
        Check(initial.Evidence.Any(x => x.Contains("Rejected ") && x.Contains("voice index")), "validation failure is returned to the agent for correction");
        Check(initial.Evidence.Any(x => x.Contains("Independent feedback") && x.Contains("pass attack")), "production replay and independent validation feedback reaches agent");
        Check(File.Exists(Path.Combine(root, game.Id + ".json")), "active profile durably saved");
        Check(File.Exists(Path.Combine(root, game.Id + ".knowledge")), "compact learned decision persisted");
        Check(!File.Exists(Path.Combine(root, game.Id + ".checkpoint")), "successful checkpoint removed");
        Check(!Directory.EnumerateFiles(Path.Combine(root, "cache"), "*.hbobs").Any(), "processed observation removed only after commit");

        // Simulate a crash orphan and verify startup cleanup while retaining useful bounded observations.
        string cacheRoot = Path.Combine(root, "cache");
        string managedPart=Path.Combine(cacheRoot,CachePrefix(game)+"123.hbobs.hbpart");
        File.WriteAllText(managedPart,"partial");
        File.SetLastWriteTimeUtc(managedPart,DateTime.UtcNow.AddHours(-2));
        File.WriteAllText(Path.Combine(cacheRoot, "orphan.hbpart"), "unrelated");
        await AddObservation(root, game, 1);
        Check(!File.Exists(managedPart) && File.Exists(Path.Combine(cacheRoot,"orphan.hbpart")), "startup recovers only managed interrupted observation writes");
        var incremental = new FakeWorker(Plan("acoustics", "spectrum", "inventory"), Edit(index: 5, source: "Air", match: "Impact", voice: 1, threshold: .009), "{\"action\":\"activate\"}");
        await new Profiler(root, game, "not-used-by-mock", _ => { }, () => incremental).Run(default);
        Check(incremental.Evidence[0].Contains("incremental"), "restart recovers initial profiling knowledge");
        Check(incremental.Evidence[0].Contains("previous"), "prior compact learning is supplied after restart");
        Check(incremental.Evidence[0].Contains("\"observations\":1"), "new unresolved observation survives restart for incremental processing");
        Check(incremental.Disposed, "incremental worker is disposed");
        Check(!Directory.EnumerateFiles(cacheRoot, "*.hbobs").Any(), "incremental commit clears processed observation");

        // A new executable build must not inherit stale profile or learned assumptions.
        File.WriteAllText(game.Launch!, "fixture build two changed bytes");
        var updated = Game.Manual(game.Launch!);
        Check(updated.Id == game.Id && updated.Build != game.Build, "fixture models a stable game identity with changed build");
        var changedBuild = new FakeWorker(Plan("providers", "capabilities", "inventory"), Edit(index: 5, source: "Air", match: "Impact", voice: 1), "{\"action\":\"activate\"}");
        await new Profiler(root, updated, "not-used-by-mock", _ => { }, () => changedBuild).Run(default);
        Check(changedBuild.Evidence[0].Contains("initial"), "build mismatch starts a fresh initial workflow");
        Check(changedBuild.Evidence[0].Contains("\"previous\":null"), "build mismatch does not reuse prior knowledge");
        Console.WriteLine("PASS profiler workflow: initial, incremental restart, durable commit, observation cleanup and build invalidation");
    }

    private static async Task FailureCheckpointAndResume(string root)
    {
        Directory.CreateDirectory(root); var game = MakeGame(Path.Combine(root, "game"));
        var stopped = new FakeWorker(Plan(), Edit(voice: 1), "{\"action\":\"stop\"}");
        bool interrupted = false;
        try { await new Profiler(root, game, "unused", _ => { }, () => stopped).Run(default); }
        catch (OperationCanceledException) { interrupted = true; }
        Check(interrupted && stopped.Disposed, "agent stop ends job and releases worker");
        Check(File.Exists(Path.Combine(root, game.Id + ".checkpoint")), "failed candidate checkpoint retained");
        Check(!File.Exists(Path.Combine(root, game.Id + ".json")), "failed candidate cannot replace active profile");
        var resumed = new FakeWorker(Plan(), Edit(index: 5, source: "Air", match: "Impact", voice: 1, threshold: .009), "{\"action\":\"activate\"}");
        await new Profiler(root, game, "unused", _ => { }, () => resumed).Run(default);
        Check(resumed.Evidence[0].Contains("\"resuming\":") && !resumed.Evidence[0].Contains("\"resuming\":null"), "checkpoint is offered to resumed session");
        Check(resumed.Disposed && File.Exists(Path.Combine(root, game.Id + ".json")), "resumed candidate is independently validated and committed");
        Console.WriteLine("PASS profiler recovery: failed candidate retained and resumed safely");
    }

    public static async Task RunRepeatedEditRecovery()
    {
        string root=Directory.CreateTempSubdirectory("hb-repeat-review-").FullName;
        try{await RepeatedEditRecovery(root);}finally{Directory.Delete(root,true);}
    }
    private static async Task RepeatedEditRecovery(string root)
    {
        foreach(bool activate in new[]{false,true})
        {
            string task=Path.Combine(root,activate?"approve":"stop");
            var game=MakeGame(Path.Combine(task,"game"));
            var good=Edit(voice:1);
            var worker=new FakeWorker(Plan(),good,"{\"action\":\"revise\"}",good,good,good,
                activate?"{\"action\":\"activate\"}":"{\"action\":\"stop\"}");
            var messages=new List<string>();
            bool stopped=false;
            try {await new Profiler(task,game,"",messages.Add,()=>worker).Run(default);}
            catch(OperationCanceledException){stopped=true;}
            Check(worker.Disposed&&worker.Calls==7&&messages.Any(x=>x.Contains("Repeated identical rejected edit; request review"))&&
                worker.Evidence.Last().Contains("previously validated candidate"),
                "repeated unchanged generic edit forces an explicit bounded candidate-review decision instead of exhausting every edit");
            var store=new ProfileStore(task);
            Check(activate?(!stopped&&store.Load(game.Id)!=null):(stopped&&store.Load(game.Id)==null&&File.Exists(Path.Combine(task,game.Id+".checkpoint"))),
                "loop recovery does not silently activate a candidate or discard its validated checkpoint");
        }
        Console.WriteLine("PASS repeated unchanged renderer edits recover via explicit review, safe stop or independently validated activation");
    }

    private static async Task PersistentRejectedApproaches(string root)
    {
        foreach(bool changedEvidence in new[]{false,true})
        {
            string taskRoot=Path.Combine(root,changedEvidence?"changed":"same");
            var game=MakeGame(Path.Combine(taskRoot,"game"));
            await AddObservation(taskRoot,game);
            string good=Edit(voice:1),bad=Edit(index:6,voice:99);
            string invalid="{\"tool\":\"batch\",\"edits\":["+good+","+bad+"]}";
            var crashing=new FakeWorker(Plan("routing","resources","spectrum"),invalid);
            try{await new Profiler(taskRoot,game,"",_=>{},()=>crashing).Run(default);throw new Exception("worker crash did not occur");}
            catch(Exception e) when(e.Message=="Unexpected additional model turn"){}
            string file=Path.Combine(taskRoot,game.Id+".checkpoint");
            var saved=Files.Load<Decision>(file);
            Check(saved?.Rejected is [{ Reason:var reason }]&&reason.Contains("voice index"),"crashed worker preserves typed rejection");
            if(changedEvidence)await AddObservation(taskRoot,game,1);
            static string ReverseFields(string json)
            {
                using var parsed=JsonDocument.Parse(json);
                return JsonSerializer.Serialize(parsed.RootElement.EnumerateObject().Reverse().ToDictionary(p=>p.Name,p=>p.Value));
            }
            string reordered="{\"edits\":["+ReverseFields(good)+","+ReverseFields(bad)+"],\"tool\":\"batch\"}";
            var resumed=new FakeWorker(Plan("routing","resources","spectrum"),reordered,Edit(voice:1),"{\"action\":\"activate\"}");
            var messages=new List<string>();
            await new Profiler(taskRoot,game,"",messages.Add,()=>resumed).Run(default);
            Check(resumed.Disposed&&resumed.Calls==4,"resumed worker replays and activates meaningful alternative");
            Check(resumed.Evidence.Any(e=>e.Contains("editsRemaining")&&e.Contains("requestsRemaining")&&e.Contains("contextCharacterLimit")),
                "current bounded budgets are available to the agent");
            if(changedEvidence)
                Check(!messages.Any(x=>x.Contains("Repeated edit under unchanged evidence"))&&messages.Any(x=>x.Contains("voice index")),
                    "new evidence allows a formerly rejected approach to be reconsidered");
            else
                Check(messages.Any(x=>x.Contains("Repeated edit under unchanged evidence"))&&resumed.Evidence.Any(x=>x.Contains("failed-approaches")&&x.Contains("voice index")),
                    "same evidence and reordered fields do not repeat a known rejected approach");
            var committed=Files.Load<Decision>(Path.Combine(taskRoot,game.Id+".knowledge"));
            Check(committed?.Rejected?.Length==(changedEvidence?2:1),"bounded rejection history survives successful commit");
            Check(committed?.HoldoutPassed==true&&committed.HoldoutSeed.HasValue&&
                (changedEvidence?committed.HoldoutSeed!=saved!.HoldoutSeed:committed.HoldoutSeed==saved!.HoldoutSeed),
                "independent activation seed is deterministic per evidence, persisted only as local decision evidence");
            Check(!resumed.Evidence.Any(e=>e.Contains("HoldoutSeed",StringComparison.OrdinalIgnoreCase)),
                "trusted activation seed not exposed in tool context");
        }
        RegressionCorpus.CheckActivationHoldout(SpatialProfile.Universal,SpatialProfile.Universal,1729);
        var degraded=SpatialProfile.Universal with {Graph=ProgramGraph.Universal with {Device=Projection.Swap}};
        try{RegressionCorpus.CheckActivationHoldout(degraded,SpatialProfile.Universal,1729);throw new Exception("hidden holdout accepted wrong direction");}
        catch(InvalidDataException){}
        Console.WriteLine("PASS persistent rejection memory, canonical reordered operation, changed-evidence reconsideration and independent activation holdout");
    }

    private static async Task InterruptedCommitAndRollback(string root)
    {
        Directory.CreateDirectory(root);
        var game = MakeGame(Path.Combine(root, "game"));
        var store = new ProfileStore(root);
        var initial = SpatialProfile.Universal with { GameId = game.Id, Build = game.Build };
        store.Save(game.Id, initial);
        await AddObservation(root, game);
        var worker = new FakeWorker(Plan(), Edit(voice: 1), "{\"action\":\"activate\"}");
        try
        {
            await new Profiler(root, game, "", message =>
            {
                if (message.StartsWith("Profile committed;", StringComparison.Ordinal)) throw new IOException("Simulated process interruption");
            }, () => worker).Run(default);
            throw new Exception("commit interruption was not triggered");
        }
        catch (IOException e) when (e.Message == "Simulated process interruption") { }
        string journal = Path.Combine(root, game.Id + ".commit");
        Check(File.Exists(journal), "interrupted activation retains journal");
        Check(store.Load(game.Id)!.Graph!.Routes.Length == 6, "validated profile remains active");
        string cacheRoot = Path.Combine(root, "cache");
        var previous = Directory.EnumerateFiles(cacheRoot, "*.hbobs").Single();
        File.Delete(previous);
        await AddObservation(root, game);
        Check(File.Exists(previous), "new observation reproduces quantized key");
        await Profiler.RecoverPending(root, game);
        Check(!File.Exists(journal), "pending commit recovers on startup without worker");
        Check(File.Exists(Path.Combine(root, game.Id + ".knowledge")), "recovery restores committed knowledge");
        Check(File.Exists(previous), "recovery preserves replacement observation with same signature");
        store.Save(game.Id, initial);
        var rolledBack = new FakeWorker(Plan(), Edit(voice: 1), "{\"action\":\"activate\"}");
        await new Profiler(root, game, "", _ => { }, () => rolledBack).Run(default);
        Check(rolledBack.Evidence[0].Contains("\"workflow\":\"initial\"") &&
              rolledBack.Evidence[0].Contains("\"previous\":null"), "rolled-back active profile rejects stale knowledge");
        Console.WriteLine("PASS interrupted profile commit, same-key observation preservation and knowledge rollback");
    }

    private static async Task BatchEditing(string root)
    {
        Directory.CreateDirectory(root);
        var game=MakeGame(Path.Combine(root,"game"));
        const string add="""{"tool":"voice-add","texture":"Sustained","gain":0.35,"width":0.9,"carrierHz":68}""";
        string bad="{\"tool\":\"batch\",\"edits\":["+add+","+Edit(index:99,voice:2)+"]}";
        string good="{\"tool\":\"batch\",\"edits\":["+add+","+Edit(index:1,source:"Low",match:"Engine",voice:2,
            attackMs:1,releaseMs:16)+"]}";
        var worker=new FakeWorker(Plan(),bad,good,"{\"action\":\"activate\"}");
        var progress=new List<string>();
        var profile=await new Profiler(root,game,"",progress.Add,()=>worker).Run(default);
        Check(profile.Voices.Length==3&&profile.Graph!.Routes[1].Voice==2,"atomic new voice plus route");
        Check(progress.Any(x=>x.Contains("Rejected")&&x.Contains("existing matching index"))&&worker.Disposed,
            "invalid batch must not partially change candidate");
        Check(Files.Load<Decision>(Path.Combine(root,game.Id+".knowledge"))?.Revisions==4,"each batch operation consumes edit budget");
        Console.WriteLine("PASS typed atomic edit batch, rejected partial change, new independent voice and operation budget");
    }

    private static async Task TemporalEvidence(string root)
    {
        Directory.CreateDirectory(root);
        var game=MakeGame(Path.Combine(root,"game"));
        string cacheRoot=Path.Combine(root,"cache");
        await using(var cache=new Observations(cacheRoot,game))
        {
            for(int block=0;block<=1040;block++)
            {
                double level=block<500?.1:.8;
                var bands=new[]{new Feature(level,.25,.5,.2,level,Sound.Impact),
                    new Feature(.2,-.25,.4,.1,.05,Sound.Impact),new Feature(.1,0,.3,0,.02,Sound.Ambient),
                    new Feature(.05,0,.2,0,.01,Sound.Bright)};
                cache.Offer(bands,new short[480],1000+block*5,fine:Enumerable.Range(0,14).Select(k=>new Feature(k==13?level:.01,0,.7,.5,.02,Sound.Bright)).ToArray());
            }
        }
        await using(var reader=new Observations(cacheRoot,game))
        {
            var summaries=reader.ReadTemporal();
            Check(summaries.Length==1&&summaries[0].Bins.Length>=49,"bounded complete temporal summary survives capture shutdown");
            var full=summaries.OrderByDescending(s=>s.Bins.Length).First();
            var early=full.Bins.First(b=>b.OffsetMs<2000).Bands[0];
            var late=full.Bins.First(b=>b.OffsetMs>=3000).Bands[0];
            Check(early.EnergyMean<.2&&late.EnergyMean>.7&&late.FluxPeak>.7,"summary preserves a deterministic temporal change");
            string temporalFile=Directory.EnumerateFiles(cacheRoot,"*.hbtem").Single();
            string json=File.ReadAllText(temporalFile);
            Check(!json.Contains("\"Pcm\"",StringComparison.OrdinalIgnoreCase)&&full.Fine is {Length:14}&&full.Fine[13].EnergyPeak>.7,
                "temporal artifact contains fine derived summaries and no raw PCM");
            string corrupt=Path.Combine(cacheRoot,CachePrefix(game)+Guid.NewGuid().ToString("N")+".hbtem");
            File.WriteAllText(corrupt,"{\"CaptureId\":\""+Guid.NewGuid()+"\",\"DurationMs\":5000,\"Bins\":[null]}");
            Check(reader.ReadTemporal().Length==1,"malformed null temporal records rejected without throwing");
        }
        var worker=new FakeWorker(Plan(first:"temporal",second:"spectrum"),Edit(voice:1),"{\"action\":\"stop\"}");
        try{await new Profiler(root,game,"",_=>{},()=>worker).Run(default);}
        catch(OperationCanceledException){}
        Check(worker.Evidence.Any(e=>e.Contains("five-second windows")&&e.Contains("energyPeak")),"profiler exposes temporal controls and bucket evidence");
        Check(worker.Disposed,"worker terminates after profiling cancellation with temporal evidence");
        string quota=Path.Combine(root,"zero-quota");
        await using(var noSpace=new Observations(quota,game,1))
            for(int block=0;block<=1000;block++)
                noSpace.Offer(Bands(.2),new short[480],block*5);
        Check(!Directory.EnumerateFiles(quota,"*.hbtem").Any()&&!Directory.EnumerateFiles(quota,"*.hbobs").Any(),"temporal and raw snapshots honor same byte quota");
        string unrelated=Path.Combine(cacheRoot,"unrelated.hbtem");File.WriteAllText(unrelated,"keep");
        for(int run=0;run<9;run++)
        {
            await using var cache=new Observations(cacheRoot,game);
            for(int block=0;block<=1000;block++)cache.Offer(Bands(.02),new short[480],block*5);
        }
        Check(File.Exists(unrelated)&&Directory.EnumerateFiles(cacheRoot,CachePrefix(game)+"*.hbtem").Count()<=8,"managed temporal retention never deletes unrelated file");
        Observations.Usage(cacheRoot,true);
        Check(File.Exists(unrelated),"global cache clear leaves unrelated file");
        Console.WriteLine("PASS opt-in temporal summary: bounded 100 ms derived buckets, no raw PCM, profiler inspection and cancellation lifecycle");
    }

    private static async Task CorruptRecoveryAndLoop(string root)
    {
        Directory.CreateDirectory(root);
        var game=MakeGame(Path.Combine(root,"game"));
        var initial=SpatialProfile.Universal with {GameId=game.Id, Build=game.Build};
        var store=new ProfileStore(root);
        store.Save(game.Id,initial);
        await AddObservation(root,game);
        string cacheRoot=Path.Combine(root,"cache");
        string snapshot=Directory.EnumerateFiles(cacheRoot,"*.hbobs").Single();
        string journal=Path.Combine(root,game.Id+".commit");
        File.WriteAllText(journal,"{bad");
        try {await Profiler.RecoverPending(root,game);throw new Exception("bad journal accepted");}
        catch(InvalidDataException){}
        Check(!File.Exists(journal)&&File.Exists(journal+".invalid")&&File.Exists(snapshot),"corrupt journal quarantined without deleting observations");
        Check(store.Load(game.Id)!.Graph!.Routes.Length==initial.Graph!.Routes.Length,"active profile retained");
        // Same quantized key must be eligible for recovery after corruption.
        File.WriteAllText(snapshot,"{bad");
        await AddObservation(root,game);
        await using(var cache=new Observations(cacheRoot,game))
            Check(cache.Read().Count==1,"corrupt same-key snapshot replaced by valid capture");
        // A malicious/mistaken record whose filename key disagrees with its
        // feature signature cannot be learned or processed as that key.
        string serialized=File.ReadAllText(snapshot).Replace("\"Pan\":0.5","\"Pan\":-0.5");
        File.WriteAllText(snapshot,serialized);
        await using(var cache=new Observations(cacheRoot,game))
            Check(cache.Read().Count==0,"feature/key mismatch rejected");
        await AddObservation(root,game);
        var worker=new FakeWorker(Plan(),"{\"tool\":\"inspect\",\"target\":\"assets\"}",
            "{\"tool\":\"inspect\",\"target\":\"assets\"}",
            "{\"tool\":\"voice\",\"index\":42,\"width\":1,\"carrierHz\":99}",
            "{\"carrierHz\":99,\"width\":1,\"index\":42,\"tool\":\"voice\"}",
            new string('x',5000),Edit(voice:1),"{\"action\":\"activate\"}");
        var messages=new List<string>();
        await new Profiler(root,game,"",messages.Add,()=>worker).Run(default);
        Check(messages.Any(x=>x.Contains("Repeated investigation"))&&messages.Any(x=>x.Contains("Repeated edit"))&&
            messages.Any(x=>x.StartsWith("Malformed tool request")),"loop and oversized-call recovery");
        Check(worker.Disposed && !File.Exists(journal),"valid candidate committed after recovery");
        // A foreign profile cannot be saved under another identity.
        try {store.Save(game.Id,initial with {GameId="foreign"});throw new Exception("foreign profile accepted");}
        catch(InvalidDataException){}
        // A bounded midpoint window catches a preserved-size/time bank edit.
        string bank=Path.Combine(game.Folder!,"midpoint.bank");
        File.WriteAllBytes(bank,new byte[65536]);
        var before=Game.Manual(game.ExecutablePath!);
        DateTime time=File.GetLastWriteTimeUtc(bank);
        using(var file=File.OpenWrite(bank)){file.Position=32768;file.WriteByte(1);}
        File.SetLastWriteTimeUtc(bank,time);
        var after=Game.Manual(game.ExecutablePath!);
        Check(before.Build!=after.Build,"midpoint bank edit invalidates build");
        string unity=Path.Combine(game.Folder!,"fixture_Data","Managed");Directory.CreateDirectory(unity);
        string assembly=Path.Combine(unity,"Assembly-CSharp.dll");File.WriteAllBytes(assembly,new byte[8192]);
        var unityBuild=Game.Manual(game.ExecutablePath!);DateTime assemblyTime=File.GetLastWriteTimeUtc(assembly);
        using(var file=File.OpenWrite(assembly)){file.Position=4096;file.WriteByte(4);}
        File.SetLastWriteTimeUtc(assembly,assemblyTime);
        Check(Game.Manual(game.ExecutablePath!).Build!=unityBuild.Build,"Unity managed game update invalidates unchanged executable identity");
        Console.WriteLine("PASS corrupt transaction/snapshot recovery, signature identity, canonical loop recovery, profile identity and midpoint build fingerprint");
    }

    private static async Task DeclaredSetup(string root)
    {
        Directory.CreateDirectory(root);var game=MakeGame(Path.Combine(root,"game"));
        var declared=new AuthorizedGameDescriptor(1,EventAdapter.FmodStudio,false,[new("fixture.motor",Sound.Engine)],"FixtureEngine 1.0","FMOD 2.02.18");
        string manifest=Path.Combine(game.Folder!,AuthorizedGameDescriptor.FileName);
        Files.Save(manifest,declared);var versioned=Game.Manual(game.ExecutablePath!);
        Check(game.Build!=versioned.Build&&AuthorizedGameDescriptor.Read(versioned)?.MiddlewareVersion=="FMOD 2.02.18","descriptor and exact version participate in game build identity");
        Check(Profiler.Inspect(versioned).DeclaredExporter?.Effects[0].Id=="fixture.motor","offline inventory recognizes declared effect but does not claim runtime");
        var worker=new FakeWorker(Plan("providers","inventory","capabilities"),"{\"tool\":\"declared-event-route\",\"index\":9,\"effect\":0,\"voice\":1,\"minimum\":0.5,\"threshold\":0.008,\"attackMs\":1,\"releaseMs\":18}","{\"action\":\"activate\"}");
        var p=await new Profiler(root,versioned,"",_=>{},()=>worker,new Capabilities(true,false,"fixture",false,EventAdapter.FmodStudio,declared)).Run(default);
        Check(worker.Disposed&&p.Graph!.Routes.Any(r=>r.EventId=="fixture.motor"&&r.EventProvenance=="AuthorizedFeed.FmodStudio"),"initial offline setup uses only declared approved ID and remains usable without model");
        await using(var cache=new Observations(Path.Combine(root,"cache"),versioned)){
            var spectrum=new double[EventSpectrum.Count];spectrum[2]=1;
            cache.Offer(Bands(),new short[480],1001,[new Emitter("fixture.motor",13,Phase.Start,1001,Sound.Engine,.9,1,.18,"AuthorizedFeed.FmodStudio",Spectrum:spectrum)]);
        }
        var adaptive=new FakeWorker(Plan(),"{\"tool\":\"event-suppress\",\"index\":7,\"sample\":0}","{\"tool\":\"observed-route\",\"sample\":0,\"voice\":1,\"minimum\":0.5,\"threshold\":0.006,\"attackMs\":1,\"releaseMs\":18}","{\"action\":\"activate\"}");
        var changed=await new Profiler(root,versioned,"",_=>{},()=>adaptive,new Capabilities(true,false,"fixture",false,EventAdapter.FmodStudio,declared)).Run(default);
        Check(adaptive.Disposed&&adaptive.Calls==4&&changed.Graph!.Routes.Count(r=>r.EventId=="fixture.motor")==1&&
            changed.Graph.Routes.Any(r=>r.EventId=="fixture.motor"&&r.Threshold==.006),"observed identity selects the existing exact route without model-supplied slot");
        Files.Save(manifest,declared with {MiddlewareVersion="FMOD 2.04.00"});
        try{versioned.RequireCurrentBuild();throw new Exception("old engine profile reused across version change");}catch(IOException){}
        Files.Save(manifest,declared with {Effects=[new("../bad",Sound.Engine)]});
        Check(AuthorizedGameDescriptor.Read(versioned)==null,"reject untrusted malformed descriptor");
        // Game-owned opaque resource containers are not recognized by
        // ordinary middleware extension scanning. Explicit bounded
        // declarations must participate in exact build identity.
        string data=Path.Combine(game.Folder!,"resource.dat");File.WriteAllBytes(data,new byte[16384]);
        Files.Save(manifest,declared with {AudioAssets=["resource.dat"]});
        var dataBuild=Game.Manual(game.ExecutablePath!);
        var stamp=File.GetLastWriteTimeUtc(data);
        using(var stream=File.OpenWrite(data)){stream.Position=8192;stream.WriteByte(3);}
        File.SetLastWriteTimeUtc(data,stamp);
        Check(Game.Manual(game.ExecutablePath!).Build!=dataBuild.Build,"explicit opaque audio container content change invalidates build");
        // Unity's apphost/player can be unchanged while its managed game
        // code or packed asset contents change in an otherwise identical build.
        var unityData=Path.Combine(game.Folder!,"Game_Data","Managed");
        Directory.CreateDirectory(unityData);
        string mainAssembly=Path.Combine(unityData,"Assembly-CSharp.dll");
        File.WriteAllBytes(mainAssembly,new byte[16384]);
        var unityBuild=Game.Manual(game.ExecutablePath!);
        var assemblyStamp=File.GetLastWriteTimeUtc(mainAssembly);
        using(var stream=File.OpenWrite(mainAssembly)){stream.Position=8192;stream.WriteByte(7);}
        File.SetLastWriteTimeUtc(mainAssembly,assemblyStamp);
        Check(Game.Manual(game.ExecutablePath!).Build!=unityBuild.Build,"Unity managed game update invalidates unchanged apphost build");
        string adapterFile=Path.Combine(game.Folder!,"private-exporter.bin");File.WriteAllBytes(adapterFile,new byte[16384]);
        Files.Save(manifest,declared with {AdapterAssets=["private-exporter.bin"]});
        var adapterBuild=Game.Manual(game.ExecutablePath!);var adapterStamp=File.GetLastWriteTimeUtc(adapterFile);
        using(var stream=File.OpenWrite(adapterFile)){stream.Position=8192;stream.WriteByte(9);}
        File.SetLastWriteTimeUtc(adapterFile,adapterStamp);
        Check(Game.Manual(game.ExecutablePath!).Build!=adapterBuild.Build,"scoped exporter binary update invalidates profile even with unchanged game executable and descriptor");
        Files.Save(manifest,declared with {AdapterAssets=["../outside.bin"]});
        Check(AuthorizedGameDescriptor.Read(versioned)==null,"declared adapter asset cannot escape selected installation");
        Files.Save(manifest,declared with {AudioAssets=["../outside.dat"]});
        Check(AuthorizedGameDescriptor.Read(versioned)==null,"declared audio container traversal is rejected");
        Files.Save(manifest,declared with {Effects=[],CompleteEffects=false});
        Check(AuthorizedGameDescriptor.Read(versioned) is {Effects.Length:0,CompleteEffects:false},"discovery-only adapter need not preclassify any effect");
        Files.Save(manifest,declared with {Effects=[],CompleteEffects=true});
        Check(AuthorizedGameDescriptor.Read(versioned)==null,"empty preclassified list cannot claim complete effect coverage");
        Console.WriteLine("PASS authorized exporter declaration, version identity, offline adaptive setup, and invalid declaration rejection");
    }

    private static async Task AdaptiveInvestigation(string root)
    {
        Directory.CreateDirectory(root);
        var game = MakeGame(Path.Combine(root, "game"));
        // Optional corrupt metadata must not discard the active profile or
        // require an actual model to recover.
        File.WriteAllText(Path.Combine(root, game.Id + ".knowledge"), "{bad");
        File.WriteAllText(Path.Combine(root, game.Id + ".checkpoint"), "{bad");
        await using (var cache = new Observations(Path.Combine(root, "cache"), game))
        {
            var spectrum=new double[EventSpectrum.Count]; spectrum[7]=1;
            var e = new Emitter("engine.alpha", 12, Phase.Start, 1, Sound.Engine, 1, 1, .4, "AuthorizedFeed.FmodStudio",Spectrum:spectrum);
            cache.Offer(Bands(), new short[480], 1, [e]);
        }
        var worker = new FakeWorker(Plan(), "{\"tool\":\"inspect\",\"target\":\"compare\"}",
            "{\"tool\":\"reference\",\"topic\":\"integration\"}",
            "{\"tool\":\"inspect\",\"target\":\"assets\"}",
            "{\"tool\":\"event-route\",\"index\":9,\"sample\":0,\"voice\":1,\"minimum\":0.5,\"threshold\":0.01,\"attackMs\":1,\"releaseMs\":18}",
            "{\"action\":\"revise\"}",
            "{\"tool\":\"inspect\",\"target\":\"compare\"}",
            "{\"tool\":\"fine-steering\",\"enabled\":\"off\"}",
            "{\"tool\":\"voice\",\"index\":1,\"width\":0.9,\"carrierHz\":68}",
            "{\"action\":\"activate\"}");
        var messages = new List<string>();
        var p = await new Profiler(root, game, "", messages.Add, () => worker,
            new Capabilities(true, false, "fixture", false, EventAdapter.FmodStudio)).Run(default);
        Check(worker.Disposed && worker.Calls == 10, "adaptive investigation, edit, revise, inspect and activate all executed");
        Check(messages.Any(x => x.Contains("Ignoring invalid optional")), "corrupt optional state recovered conservatively");
        Check(p.Graph!.Routes.Any(r => r.EventId == "engine.alpha" && r.EventProvenance == "AuthorizedFeed.FmodStudio"),
            "observed event ID and declared provider scoped in actual candidate");
        var saved=Files.Load<Decision>(Path.Combine(root,game.Id+".knowledge"));
        Check(saved?.Cues is [{EventId:"engine.alpha",Provenance:"AuthorizedFeed.FmodStudio", Spectrum:{Length:14}}] && saved.Cues[0].Spectrum![7]==1 &&
            !Directory.EnumerateFiles(Path.Combine(root,"cache"),"*.hbobs").Any(),"derived evidence retained after exact PCM cleanup");
        // Remove output for every engine metadata mapping. The older authored
        // cue still must be protected even after its PCM observation is deleted.
        var degraded=p with {Graph=p.Graph with {Routes=p.Graph.Routes.Select(r=>r.Source==SourceBand.Event && r.Match==Sound.Engine?
            r with {Threshold=1}:r).ToArray()}};
        try {ProfilingSdk.ValidateLearnedEvents(degraded,p,saved!.Cues);throw new Exception("prior learned event lost");}
        catch(InvalidDataException){}
        Check(p.Graph.FineSteering && p.Voices[1].Width == .9 && worker.Evidence.Any(x => x.Contains("tool:compare")) && worker.Evidence.Any(x=>x.Contains("Spectrum")) &&
              messages.Any(x => x.Contains("Lost previously working effect: overlap")), "regressed steering edit rejected and alternative accepted");
        var engine = new SpatialEngine(p);
        var pcm = new short[480];
        engine.Render(new short[480], pcm, [new Emitter("engine.alpha", 1, Phase.Start, 0, Sound.Engine,1,1,.4,"AuthorizedFeed.Wwise")], 0);
        // A generic category fallback may still render a valid explicitly
        // selected source; the specific route cannot claim Wwise identity.
        Check(p.Graph.Routes.Where(r => r.EventId == "engine.alpha").All(r => r.EventProvenance == "AuthorizedFeed.FmodStudio"),
            "specific route does not become a cross-provider claim");
        Console.WriteLine("PASS adaptive typed investigations, event-specific configuration, provider binding, revalidation and corrupt-state recovery");
    }

    internal static async Task ExternalLaunchQuiescence()
    {
        using var gate=new PlayGate();gate.Observe(false);
        var entered=new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        var cancelled=new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        var unloaded=new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        bool workerExited=false;
        var job=gate.Profile(async token=>{
            entered.SetResult();
            try{await Task.Delay(Timeout.Infinite,token);}catch(OperationCanceledException){cancelled.SetResult();}
            // Simulate the inference process's asynchronous disposal after
            // cancellation. The old Observe(true) returned at this point,
            // so StartLibrary could activate the game before worker exit.
            await unloaded.Task;workerExited=true;
        });
        await entered.Task.WaitAsync(TimeSpan.FromSeconds(3));
        var quiesce=gate.ObserveAndQuiesce();
        await cancelled.Task.WaitAsync(TimeSpan.FromSeconds(3));
        Check(!workerExited&&!quiesce.IsCompleted&&gate.Busy&&gate.Profiling,
            "external launch does not start output during worker shutdown");
        unloaded.SetResult();
        await quiesce.WaitAsync(TimeSpan.FromSeconds(3));await job;
        Check(workerExited&&!gate.Profiling&&gate.Busy,"external launch waits for actual unloading while keeping setup excluded");
        Console.WriteLine("PASS external-game detection awaits cancelled profiling worker teardown before activation");
    }

    private static async Task CancellationAndGate(string root)
    {
        Directory.CreateDirectory(root); var game = MakeGame(Path.Combine(root, "game"));
        var blocked = new BlockingWorker(); using var cancel = new CancellationTokenSource();
        var job = new Profiler(root, game, "unused", _ => { }, () => blocked).Run(cancel.Token);
        await blocked.Entered.Task.WaitAsync(TimeSpan.FromSeconds(3));
        cancel.Cancel(); bool wasCancelled = false;
        try { await job; } catch (OperationCanceledException) { wasCancelled = true; }
        Check(wasCancelled && blocked.Disposed, "cancellation terminates the worker and cleans it up");
        Check(!File.Exists(Path.Combine(root, game.Id + ".json")), "cancellation leaves no active profile");

        using var gate = new PlayGate(); gate.Observe(false);
        var entered = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        Task gated = gate.Profile(async token => { entered.SetResult(); await Task.Delay(Timeout.Infinite, token); });
        await entered.Task.WaitAsync(TimeSpan.FromSeconds(3));
        // Trying to play must reject, not abort the running setup.
        try { await gate.RequireLaunchReady(); throw new Exception("Unexpected launch while profiling"); }
        catch (ProfilingInProgressException) { }
        Check(!gated.IsCompleted && gate.Profiling, "launch rejection does not cancel profiling");
        await gate.Barrier();
        try { await gated; } catch (OperationCanceledException) { }
        Check(gate.Busy, "launch barrier remains closed after cancellation");
        await gate.RequireLaunchReady();
        Check(!gate.Profiling && gate.Busy, "play becomes available after worker cleanup and reserves foreground session");
        gate.Observe(true);
        Check(gate.Busy, "active game keeps profiling excluded");
        Console.WriteLine("PASS profiler lifecycle: cancellation and controlled launch barrier");
        await ExternalLaunchQuiescence();
        await PlayGateMaintenanceTests.Run();
    }

    private sealed class BlockingWorker : IProfilerWorker
    {
        public TaskCompletionSource Entered { get; } = new(TaskCreationOptions.RunContinuationsAsynchronously);
        public bool Disposed;
        public long PeakBytes => 0;
        public Task Start(string directory, CancellationToken token) => Task.CompletedTask;
        public async Task<string> Ask(string system, string evidence, object schema, CancellationToken token)
        { Entered.SetResult(); await Task.Delay(Timeout.Infinite, token); return "{}"; }
        public ValueTask DisposeAsync() { Disposed = true; return ValueTask.CompletedTask; }
    }

    private static void ObservationQuotas(string root)
    {
        Directory.CreateDirectory(root); var game = MakeGame(Path.Combine(root, "game"));
        string cache = Path.Combine(root, "cache");
        Directory.CreateDirectory(cache);
        string managed=Path.Combine(cache,CachePrefix(game)+"456.hbobs."+Guid.NewGuid().ToString("N")+".hbpart");
        File.WriteAllText(managed,"partial");
        File.SetLastWriteTimeUtc(managed,DateTime.UtcNow.AddHours(-2));
        string recent=Path.Combine(cache,CachePrefix(game)+"789.hbobs."+Guid.NewGuid().ToString("N")+".hbpart");
        string otherPart=Path.Combine(cache,new string('B',64)+"-456.hbobs."+Guid.NewGuid().ToString("N")+".hbpart");
        File.WriteAllText(recent,"in progress"); File.WriteAllText(otherPart,"other game");
        File.SetLastWriteTimeUtc(otherPart,DateTime.UtcNow.AddHours(-2));
        File.WriteAllText(Path.Combine(cache, "interrupted.hbpart"), "unrelated");
        usingQuota(cache, game);
        Check(!File.Exists(managed) && File.Exists(recent) && File.Exists(otherPart) &&
            File.Exists(Path.Combine(cache,"interrupted.hbpart")), "only stale managed writes from the same game are cleaned");
        Check(Directory.EnumerateFiles(cache, "*.hbobs").Sum(f => new FileInfo(f).Length) <= 128, "global cache limit rejects writes beyond quota");
        var other = game with { Build = game.Build + "-other" };
        var reader = new Observations(cache, other);
        Check(reader.Read().Count == 0, "observations are scoped by game build");
        Emitter cue = new("cue", 7, Phase.Start, 99, Sound.Impact, 1, 1, .45, "Minetest.devtest.cue-v2", Listener: new(1,2,3));
        reader.Offer(new Feature[4], new short[480], 100, [cue with { Id = "conversation" }]);
        reader.Offer(new Feature[4], new short[480], 101, [cue]);
        reader.DisposeAsync().AsTask().GetAwaiter().GetResult();
        var saved = reader.Read().Values.Single();
        Check(saved.Event is { Id: "cue", Listener: null, Milliseconds: 0 }, "event snapshot strips listener and rebases time");
        Check(ProfilingSdk.Replay(SpatialProfile.Universal, [saved]).Peak > 0, "event replay produces output on silent PCM");
        string snapshot=Directory.EnumerateFiles(cache,"*.hbobs").Single();
        string unrelated=Path.Combine(cache,Path.GetFileName(snapshot)[..65]+"unrelated.hbobs");
        File.WriteAllText(unrelated,"not-managed");
        reader.Clear();
        Check(!File.Exists(snapshot) && File.Exists(unrelated),"clear removes only valid managed snapshot names");
        Check(Observations.Usage(cache,true).Count==0 && File.Exists(unrelated) && !File.Exists(otherPart) &&
            File.Exists(recent),"explicit global clear removes stale managed parts, preserves active and unrelated files");
        reader.Offer(Bands(),Pcm(2345),5000);
        Check(reader.Read().Count==0,"disposed collection rejects further captures");
        Console.WriteLine("PASS profiler observations: crash cleanup, quota, scoped deletion and build isolation");
        static void usingQuota(string path, Game target)
        {
            var cacheWriter = new Observations(path, target, 128);
            for (int i = 0; i < 20; i++) cacheWriter.Offer(Bands(.2, .2 + i * .03), Pcm((short)(1000 + i)), i * 1000L + 1);
            cacheWriter.DisposeAsync().AsTask().GetAwaiter().GetResult();
        }
    }

    private static string CachePrefix(Game game)=>Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(game.Id+"|"+game.Build)))+"-";

    private static async Task ObservationConcurrency(string root)
    {
        Directory.CreateDirectory(root);
        var game=MakeGame(Path.Combine(root,"game"));
        string captures=Path.Combine(root,"captures");
        await using(var observations=new Observations(captures,game))
        {
            Parallel.For(0,16,i=>observations.Offer(Bands(.2,-.8+i*.1),Pcm((short)(1000+i)),1000));
            await observations.DisposeAsync();
            Check(observations.Read().Count==1,"concurrent callbacks respect one snapshot per second");
        }
        if(OperatingSystem.IsLinux())
        {
            string denied=Path.Combine(root,"permission");
            await using var observations=new Observations(denied,game);
            var previous=File.GetUnixFileMode(denied);
            try
            {
                File.SetUnixFileMode(denied,UnixFileMode.UserRead|UnixFileMode.UserExecute);
                observations.Offer(Bands(),Pcm(),1000);
                await observations.DisposeAsync();
                Check(observations.Dropped==1 && !Directory.EnumerateFiles(denied,"*.hbobs").Any(),
                    "permission error drops capture without partial observation");
            }
            finally{File.SetUnixFileMode(denied,previous);}
        }
        string executable=Environment.ProcessPath??throw new InvalidOperationException("No process executable");
        var start=new ProcessStartInfo(executable){UseShellExecute=false,RedirectStandardOutput=true};
        if(Path.GetFileNameWithoutExtension(executable).Equals("dotnet",StringComparison.OrdinalIgnoreCase))
            start.ArgumentList.Add(typeof(ProfilerTests).Assembly.Location);
        start.ArgumentList.Add("hold-observation-cache");start.ArgumentList.Add(root);
        using var child=Process.Start(start)??throw new IOException("Could not start cache contention fixture");
        try
        {
            Check(await child.StandardOutput.ReadLineAsync().WaitAsync(TimeSpan.FromSeconds(10))=="READY","child process acquired cache lock");
            try{Observations.Usage(root);throw new Exception("Cache lock failed to exclude a second process");}
            catch(IOException e){Check(e.Message.Contains("busy"),"bounded lock contention is actionable");}
            child.Kill();await child.WaitForExitAsync();
            Check(Observations.Usage(root).Count==0,"abandoned cache mutex recovered");
            Console.WriteLine("PASS actual cross-process observation cache contention and crashed-lock recovery");
        }
        finally{if(!child.HasExited){child.Kill();await child.WaitForExitAsync();}}
    }

    public static void HoldObservationCache(string root)
    {
        string identity=Path.GetFullPath(root);
        if(OperatingSystem.IsWindows())identity=identity.ToUpperInvariant();
        using var mutex=new Mutex(false,"HapticBridge.ObservationCache."+Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(identity))));
        if(!mutex.WaitOne(TimeSpan.FromSeconds(2)))throw new IOException("fixture lock unavailable");
        Console.WriteLine("READY");Console.Out.Flush();
        try{Thread.Sleep(15000);}finally{mutex.ReleaseMutex();}
    }

    private sealed class HoldingWorker : IProfilerWorker
    {
        public long PeakBytes=>0;
        public Task Start(string directory,CancellationToken token)
        {Console.WriteLine("READY");Console.Out.Flush();return Task.CompletedTask;}
        public async Task<string> Ask(string system,string evidence,object schema,CancellationToken token)
        {await Task.Delay(Timeout.Infinite,token);return "{}";}
        public ValueTask DisposeAsync()=>ValueTask.CompletedTask;
    }
    public static async Task HoldProfileJob(string root,string executable)
    {
        await new Profiler(root,Game.Manual(executable),"",_=>{},()=>new HoldingWorker()).Run(default);
    }
    private static async Task ConcurrentProfileJob(string root)
    {
        Directory.CreateDirectory(root);
        var game=MakeGame(Path.Combine(root,"game"));
        var store=new ProfileStore(root);
        var original=SpatialProfile.Universal with { GameId=game.Id,Build=game.Build };
        store.Save(game.Id,original);
        string exe=Environment.ProcessPath??throw new InvalidOperationException("No process executable");
        var start=new ProcessStartInfo(exe){UseShellExecute=false,RedirectStandardOutput=true};
        if(Path.GetFileNameWithoutExtension(exe).Equals("dotnet",StringComparison.OrdinalIgnoreCase))
            start.ArgumentList.Add(typeof(ProfilerTests).Assembly.Location);
        foreach(string arg in new[]{"hold-profile-job",root,game.ExecutablePath!})start.ArgumentList.Add(arg);
        using var child=Process.Start(start)??throw new IOException("Could not start profile contention fixture");
        var rejected=new FakeWorker();
        string journal=Path.Combine(root,game.Id+".commit");
        try
        {
            Check(await child.StandardOutput.ReadLineAsync().WaitAsync(TimeSpan.FromSeconds(10))=="READY","real child profiler holds job lease");
            try{await new Profiler(root,game,"",_=>{},()=>rejected).Run(default);throw new Exception("concurrent profiler accepted");}
            catch(IOException e){Check(e.Message.Contains("owns this profile"),"second profiler rejected before running worker");}
            Check(!rejected.Started,"second worker not initialized");
            try{store.Forget(game.Id);throw new Exception("concurrent forget accepted");}
            catch(IOException){}
            File.WriteAllText(journal,"{bad");
            try{await Profiler.RecoverPending(root,game);throw new Exception("concurrent recovery accepted");}
            catch(IOException){}
            Check(File.Exists(journal)&&store.Load(game.Id)?.GameId==game.Id,"active job files preserved");
            child.Kill();await child.WaitForExitAsync();
            try{await Profiler.RecoverPending(root,game);throw new Exception("corrupt journal unexpectedly valid");}
            catch(InvalidDataException){}
            Check(!File.Exists(journal)&&File.Exists(journal+".invalid"),"crashed-job lease released and recovery quarantined journal");
            Check(store.Load(game.Id)?.GameId==game.Id,"active profile retained after job crash");
            if(OperatingSystem.IsLinux())
            {
                string lease=Path.Combine(root,game.Id+".profile-job.lock");
                string sentinel=Path.Combine(root,"outside-lease.txt");
                File.WriteAllText(sentinel,"preserve");
                File.Delete(lease);File.CreateSymbolicLink(lease,sentinel);
                try{await new Profiler(root,game,"",_=>{},()=>rejected).Run(default);throw new Exception("linked lease accepted");}
                catch(IOException){}
                Check(File.ReadAllText(sentinel)=="preserve"&&!rejected.Started,"linked lease rejected without touching target");
                File.Delete(lease);
            }
            Console.WriteLine("PASS actual cross-process profiling lease excludes duplicate job, deletion and recovery; crash releases lease");
        }
        finally{if(!child.HasExited){child.Kill();await child.WaitForExitAsync();}}
    }

    private static async Task ManualProfileChangeInvalidatesCandidate(string root)
    {
        var game=MakeGame(Path.Combine(root,"game"));var store=new ProfileStore(root);
        var original=SpatialProfile.Universal with {GameId=game.Id,Build=game.Build};
        store.Save(game.Id,original);await AddObservation(root,game);
        var replacement=original with {Strength=.42};
        var worker=new FakeWorker(Plan(),Edit(voice:1),"{\"action\":\"activate\"}");
        worker.BeforeAnswer=answer=>
        {
            if(answer.Contains("\"activate\""))new ProfileStore(root).Save(game.Id,replacement);
        };
        try{await new Profiler(root,game,"",_=>{},()=>worker).Run(default);throw new Exception("stale candidate activated");}
        catch(IOException e){Check(e.Message.Contains("Active profile changed"),"stale candidate rejected after concurrent explicit save");}
        Check(worker.Disposed&&store.Load(game.Id)?.Strength==.42&&!File.Exists(Path.Combine(root,game.Id+".commit")),
            "manual profile retained, no stale journal written");
        await using var cache=new Observations(Path.Combine(root,"cache"),game);
        Check(cache.Read().Count==1,"candidate rejection retained exact observation");
        Console.WriteLine("PASS concurrent explicit profile save invalidates candidate and retains observations");
    }

    private static async Task ManualProfileChangeAfterCommit(string root)
    {
        var game=MakeGame(Path.Combine(root,"game"));var store=new ProfileStore(root);
        var original=SpatialProfile.Universal with {GameId=game.Id,Build=game.Build};
        store.Save(game.Id,original);await AddObservation(root,game);
        var worker=new FakeWorker(Plan(),Edit(voice:1),"{\"action\":\"activate\"}");
        try
        {
            await new Profiler(root,game,"",message=>
            {
                if(message.StartsWith("Profile committed;",StringComparison.Ordinal))
                    new ProfileStore(root).Save(game.Id,original with {Strength=.43});
            },()=>worker).Run(default);
            throw new Exception("overwritten candidate incorrectly reported activation");
        }
        catch(IOException e){Check(e.Message.Contains("before finalization"),"concurrent explicit save detected after commit");}
        Check(worker.Disposed&&store.Load(game.Id)?.Strength==.43&&!File.Exists(Path.Combine(root,game.Id+".commit"))&&
            !File.Exists(Path.Combine(root,game.Id+".knowledge")),"newer profile retained without stale learning");
        await using var cache=new Observations(Path.Combine(root,"cache"),game);
        Check(cache.Read().Count==1,"overwritten candidate retained observation");
        Console.WriteLine("PASS post-commit manual save invalidates finalization and success claim");
    }

    private static void ProcessDetection(string root)
    {
        Directory.CreateDirectory(root);
        if (!OperatingSystem.IsLinux()) { Console.WriteLine("SKIP Linux executable process fixture on this OS"); return; }
        string exe = Path.Combine(root, "fixture.exe"); File.Copy("/bin/sleep", exe);
        File.SetUnixFileMode(exe, File.GetUnixFileMode("/bin/sleep"));
        using var process = Process.Start(new ProcessStartInfo(exe, "4") { UseShellExecute = false })!;
        var game = Game.Manual(exe); var watch = new ProcessWatch(); long start = Environment.TickCount64; Game? seen = null;
        while (Environment.TickCount64 - start < 2000 && seen == null) { seen = watch.Scan([game]); if (seen == null) Thread.Sleep(20); }
        long delay = Environment.TickCount64 - start;
        if (!process.HasExited) process.Kill(); process.WaitForExit();
        Check(seen?.Id == game.Id, "externally launched process is matched to scoped manual game");
        Check(delay < 2000, "external launch detection delay is bounded and measured");
        string secondExe = Path.Combine(root, "second.exe"); File.Copy("/bin/sleep", secondExe);
        File.SetUnixFileMode(secondExe, File.GetUnixFileMode("/bin/sleep"));
        game = Game.Manual(exe);
        var second = Game.Manual(secondExe);
        using var one = Process.Start(new ProcessStartInfo(exe, "4") { UseShellExecute = false })!;
        using var two = Process.Start(new ProcessStartInfo(secondExe, "4") { UseShellExecute = false })!;
        try
        {
            watch = new ProcessWatch();
            Game? ambiguous = null;
            long bothStarted = Environment.TickCount64;
            do { ambiguous = watch.Scan([game, second]); if (watch.ActiveGameCount < 2) Thread.Sleep(20); }
            while (watch.ActiveGameCount < 2 && Environment.TickCount64 - bothStarted < 2000);
            Check(ambiguous == null && watch.ActiveGameCount == 2 && watch.SelectedPid == null, "multiple distinct games cannot be attributed to an arbitrary source");
            // Identical broad roots from different launchers do not become an
            // arbitrary first match; an explicit known executable disambiguates.
            var broadA=new Game("steam-81","Broad A","steam://rungameid/81","1"){Folder=root};
            var broadB=new Game("steam-82","Broad B","steam://rungameid/82","1"){Folder=root};
            Check(watch.Scan([broadA,broadB])==null && watch.ActiveGameCount==2,"overlapping launcher roots are ambiguous");
            Check(watch.Scan([game,broadA])==null && watch.ActiveGameCount==2,"known executable and different active broad root remain distinct");
            // End the second fixture and verify explicit priority in the same root.
            if(!two.HasExited)two.Kill();two.WaitForExit();
            Check(watch.Scan([broadA,game])?.Id==game.Id && watch.ActiveGameCount==1,"exact path wins over broad root");
            string duplicateRoot=Path.Combine(root,"duplicate-store");
            Directory.CreateDirectory(duplicateRoot);
            File.Copy(exe,Path.Combine(duplicateRoot,"fixture.exe"));
            string manifests=Path.Combine(root,"manifests");Directory.CreateDirectory(manifests);
            foreach(var (folder,name) in new[]{(root,"a"),(duplicateRoot,"b")})
                File.WriteAllText(Path.Combine(manifests,name+".item"),JsonSerializer.Serialize(new
                {AppName="duplicate",DisplayName="Duplicate",InstallLocation=folder,LaunchExecutable="fixture.exe",AppVersionString="1"}));
            var unresolved=Catalog.Epic(manifests).Single();
            game=Game.Manual(exe);
            Check(watch.Scan([unresolved])==null&&watch.AmbiguousSession,"unresolved store install blocks automatic attribution");
            Check(watch.Scan([unresolved,game])?.Id==game.Id&&!watch.AmbiguousSession,
                "explicit manual registration resolves active ambiguous store folder");
            using(var same=Process.Start(new ProcessStartInfo(exe,"4"){UseShellExecute=false})!)
            {
                try
                {
                    long wait=Environment.TickCount64+2000;
                    while(Environment.TickCount64<wait){watch.Scan([game]);if(watch.AmbiguousSession)break;Thread.Sleep(20);}
                    Check(watch.ActiveGameCount==1&&watch.AmbiguousSession&&watch.SelectedPid==null,
                        "multiple instances of one game do not pick arbitrary process root");
                }
                finally{if(!same.HasExited)same.Kill();same.WaitForExit();}
            }
            Check(watch.Scan([game])?.Id==game.Id&&!watch.AmbiguousSession,"one remaining instance recovers attribution");
            watch.Scan([broadA,broadB]);
            using var gate = new PlayGate(); gate.Observe(watch.ActiveGameCount > 0);
            Check(gate.Busy, "ambiguous multiple games still exclude profiling");
        }
        finally
        {
            if (!one.HasExited) one.Kill();
            if (!two.HasExited) two.Kill();
            one.WaitForExit(); two.WaitForExit();
        }
        // A game-owned launcher with a child outside its registered folder
        // is one process tree. Process loopback should use its proven root.
        string launch=Path.Combine(root,"launcher.exe");
        File.Copy("/bin/sh",launch);File.SetUnixFileMode(launch,File.GetUnixFileMode("/bin/sh"));
        var launcher=Game.Manual(launch);
        var launchInfo=new ProcessStartInfo(launch){UseShellExecute=false};
        launchInfo.ArgumentList.Add("-c");launchInfo.ArgumentList.Add("sleep 4 & wait");
        using(var parent=Process.Start(launchInfo)!)
        {
            try
            {
                watch=new ProcessWatch();long until=Environment.TickCount64+2000;
                while(Environment.TickCount64<until)
                {if(watch.Scan([launcher])?.Id==launcher.Id)break;Thread.Sleep(20);}
                Thread.Sleep(60);
                Check(watch.Scan([launcher])?.Id==launcher.Id&&watch.SelectedPid==parent.Id&&!watch.AmbiguousSession,
                    "launcher plus descendants uses proven common root");
            }
            finally{if(!parent.HasExited)parent.Kill(true);parent.WaitForExit();}
        }
        Console.WriteLine($"PASS profiler process fixture: external launch detection {delay} ms, ambiguous multi-game and same-game roots, explicit resolution and child ancestry");
    }
}
