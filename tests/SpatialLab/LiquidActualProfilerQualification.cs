using System.Diagnostics;
using System.Security.Cryptography;
using System.Text.Json;
using HapticBridge.Core.Spatial;

// Explicit command after the independent acquisition/environment gate.
// The host caller owns the separate sealed evaluation labels. This command
// consumes only measured observations and authorized private semantic WAVs.
internal static class LiquidActualProfilerQualification
{
    public static async Task Run(string root,Game game,RuntimeSourceIdentity runtime,string package,string archive,string staging,
        string audioRoot,string grantSha,int expectedWaves,string report,bool fixedResearchEvidencePlan=false,bool nativeQaMcq=false,bool metadataComparator=false,OpenAL123ResearchScope? legacy=null)
    {
        game.RequireCurrentBuild();
        void CheckLegacy()
        {
            if(legacy==null)return;
            if(!fixedResearchEvidencePlan||!nativeQaMcq||metadataComparator||runtime!=legacy.Runtime||Path.GetFullPath(audioRoot)!=legacy.DirectoryPath)
                throw new InvalidDataException("Legacy native model job requires exact fresh isolated two-stage research scope");
            legacy.RequireProfilerPaths(root,staging,report,game,runtime);
        }
        CheckLegacy(); // before reading cache or constructing model worker
        if(metadataComparator&&!nativeQaMcq)throw new InvalidDataException("Metadata comparator requires shared QA/MCQ criteria.");
        if(nativeQaMcq&&!fixedResearchEvidencePlan)throw new InvalidDataException("Native QA/MCQ research requires the explicit shared fixed evidence plan.");
        if(runtime.Adapter!=EventAdapter.OpenAL)throw new InvalidDataException("Actual native capture proof issuer currently supports only the verified OpenAL route");
        ResearchCollectorReceipt.RequireResearchRootMarker(root,game,runtime);
        ResearchCollectorReceipt.RequirePrivateDirectory(staging);
        ResearchCollectorReceipt.RequirePrivateDirectory(audioRoot);
        if(Path.GetFullPath(root)==Path.GetFullPath(audioRoot)||Path.GetFullPath(root)==Path.GetFullPath(staging)||
            !(metadataComparator?new[]{"e0ba6d93ca504dd78b6fbe3850a9e461.proof.json","53b65828387d4bcc8ce533af8713cd101.proof.json"}:new[]{"liquid-profiler-result.json"}).Any(name=>Path.GetFullPath(report)==Path.Combine(Path.GetFullPath(audioRoot),name)))
            throw new InvalidDataException("Separate research profile/staging roots and retention-scoped private result required");
        if(legacy==null)_=LocalProfilerQualification.ResolveDescriptor(game,Profiler.Inspect(game).DeclaredExporter,runtime);
        else if(Profiler.Inspect(game).DeclaredExporter!=null)throw new InvalidDataException("Legacy private runtime cannot use a developer exporter");
        if(expectedWaves is <1 or >16||File.Exists(report))throw new InvalidDataException("Fresh report and exact preregistered source count required");
        var parent=Files.PlainDirectory(Path.GetDirectoryName(Path.GetFullPath(report))!);
        if(!OperatingSystem.IsLinux()||(File.GetUnixFileMode(parent)&(UnixFileMode.GroupRead|UnixFileMode.GroupWrite|UnixFileMode.GroupExecute|UnixFileMode.OtherRead|UnixFileMode.OtherWrite|UnixFileMode.OtherExecute))!=0)
            throw new IOException("Actual native research report parent must be private Linux directory");
        var resolver=new ResearchAudioResolver(audioRoot,grantSha,requireActual:true);
        EffectHistory[] histories;
        await using(var cache=legacy==null?new Observations(Path.Combine(root,"cache"),game,captureRoute:ObservationRoute.Engine,runtime:runtime):new Observations(Path.Combine(root,"cache"),game,runtime,legacy))
            histories=cache.ReadHistories(128);
        var sources=histories.Where(h=>h.Category==Sound.Unknown&&h.Complete&&DiscoveryEvidenceGate.HasPositiveSpectrum(h))
            .GroupBy(h=>(h.Id,h.Provenance)).Select(g=>new ProfilerResearchSource(g.Key.Id,g.Key.Id,g.Key.Provenance,"preflight-only",false,false,
                Array.AsReadOnly(g.Select(h=>new ProfilerResearchInstance(h.CaptureId,h.SessionId,h.Instance,h.Generation,Convert.ToHexString(SHA256.HashData(JsonSerializer.SerializeToUtf8Bytes(h,SpatialProfile.Options))))).ToArray()),
                JsonSerializer.SerializeToElement(new{}))).ToArray();
        var preflight=new ProfilerResearchTurn(ProfilerResearchPhase.Classify,game.Id,game.Build,runtime.AdapterFingerprint,sources,"","",JsonSerializer.SerializeToElement(new{}));
        if(resolver.GrantedCount(preflight)!=expectedWaves||sources.Sum(s=>resolver.ResolveAll(preflight,s).Length)!=expectedWaves)
            throw new InvalidDataException("Independent preregistered input count does not match exact retained eligible source captures; model not started");
        CheckLegacy();resolver.Revalidate(preflight);
        var transport=new LiquidPinnedResearchTransport(archive,staging,nativeQaMcq,metadataComparator);var worker=new LiquidResearchWorker(transport,resolver,nativeQaMcq,metadataComparator);
        var store=new ProfileStore(root);var previous=store.Load(game.Id);var clock=Stopwatch.StartNew();
        SpatialProfile? candidate=null;Profiler? executedProfiler=null;string? failure=null;bool persisted=false;
        var telemetry=new List<ProfilerProgressMetrics>();
        using var stop=new CancellationTokenSource(TimeSpan.FromMinutes(20));
        ConsoleCancelEventHandler cancel=(_,e)=>{e.Cancel=true;stop.Cancel();};
        Console.CancelKeyPress+=cancel;
        try
        {
            executedProfiler=legacy==null?new Profiler(root,game,package,_=>{},()=>worker,new Capabilities(true,false,"research renderer (digital only)",false,RuntimeAdapter:runtime),
                observationRoute:ObservationRoute.Engine,metrics:m=>telemetry.Add(m),fixedResearchEvidencePlan:fixedResearchEvidencePlan):
                Profiler.CreateLegacyResearch(root,game,package,_=>{},()=>worker,legacy,m=>telemetry.Add(m));
            candidate=await executedProfiler.Run(stop.Token);
            CheckLegacy();resolver.Revalidate(preflight);
            var current=store.Load(game.Id);
            persisted=current!=null&&ProfileStore.Fingerprint(current)==ProfileStore.Fingerprint(candidate)&&current.Build==game.Build;
            if(!persisted||!transport.Exited)throw new InvalidDataException("Profile commit or worker shutdown did not verify");
        }
        catch(Exception e)
        {
            failure=e.GetType().Name;
            if(legacy!=null)
            {
                if(executedProfiler?.LegacyCommittedFingerprint is {} committed)
                    store.DiscardFreshResearchResult(game.Id,committed,legacy);
                persisted=false;
            }
        }
        finally{Console.CancelKeyPress-=cancel;}
        // Research outputs are private, not automatically published.
        // No raw waveform, prompt, reasoning trace or test labels.
        var reportBytes=JsonSerializer.SerializeToUtf8Bytes(new{game.Id,game.Build,Runtime=runtime,GrantSha256=grantSha,
            ModelSha256=metadataComparator?LocalWorker.Digest:"9A773289BD321ED879CD3A76545F6ACA506E403851A45FB315420AEE45625BE2",
            ArchiveSha256="20BC773E5520FD593DF1CD7F51D9845F4B7E565296FBDA940DB739727358BA83",PlanningMode=fixedResearchEvidencePlan?"fixed research evidence":"model",NativeDecisionMode=metadataComparator?"metadata-only QA and exact MCQ":nativeQaMcq?"natural QA and exact MCQ":"six-field native control",MatchedAuthorizedSources=expectedWaves,ObservedHistories=histories.Length,PreviousProfile=ProfileStore.Fingerprint(previous),
            ActiveProfile=ProfileStore.Fingerprint(store.Load(game.Id)),persisted,Failure=failure,WorkerExited=transport.Exited,
            transport.LoadMilliseconds,transport.PeakBytes,JobMilliseconds=clock.ElapsedMilliseconds,worker.Audit,worker.NativeResponses,Telemetry=telemetry,
            Scope=legacy==null?"actual research profile job only; digital controller-provider and independent heldout semantic qualification remain separate":
                "legacy 1.23.1 isolated offline research only; no product Runtime.Matches or digital ownership"},new JsonSerializerOptions{WriteIndented=true});
        try{ResearchCollectorReceipt.WritePrivateChecked(report,reportBytes,()=>{CheckLegacy();resolver.Revalidate(preflight);});}
        catch{if(legacy!=null&&executedProfiler?.LegacyCommittedFingerprint is {} committed)store.DiscardFreshResearchResult(game.Id,committed,legacy);throw;}
        if(failure!=null)throw new InvalidDataException("Actual native research job failed; see private qualification receipt ("+failure+")");
    }
}
