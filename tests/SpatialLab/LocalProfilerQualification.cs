using System.Diagnostics;
using System.Formats.Tar;
using System.IO.Compression;
using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text.Json;
using HapticBridge.Core.Spatial;

// Offline, test-only Linux worker for the exact same pinned Qwen GGUF and
// llama.cpp release as production. No inference enters the renderer. The
// shipping LocalWorker's Windows package pins and process job are unchanged.
internal sealed class LinuxQualificationWorker(string archive) : IProfilerWorker
{
    private const string ArchiveDigest="20BC773E5520FD593DF1CD7F51D9845F4B7E565296FBDA940DB739727358BA83";
    private readonly HttpClient client=new(new HttpClientHandler{UseProxy=false,AllowAutoRedirect=false})
    {Timeout=TimeSpan.FromMinutes(5),MaxResponseContentBufferSize=65536};
    private Process? process;
    private string? staging;
    public long PeakBytes {get;private set;}
    public int Turns {get;private set;}
    public long LoadMilliseconds {get;private set;}
    public List<double> TurnMilliseconds {get;}=[];
    // Use the exact production response parser; this receipt holds only
    // measured numeric timing/usage, never the request or answer.
    public ProfilerWorkerMetrics? LastMetrics {get;private set;}
    public List<ProfilerWorkerMetrics?> ResponseMetrics {get;}=[];
    public bool Exited {get;private set;}
    private void Sample(){if(process is {HasExited:false} active){active.Refresh();PeakBytes=Math.Max(PeakBytes,active.PeakWorkingSet64);}}
    private static async Task Verify(string file,string digest,CancellationToken token){
        if(new FileInfo(file) is not {Exists:true,LinkTarget:null})throw new IOException("Pinned qualification asset unavailable.");
        await using var input=File.OpenRead(file);if(Convert.ToHexString(await SHA256.HashDataAsync(input,token))!=digest)throw new InvalidDataException("Qualification asset hash mismatch.");
    }
    public async Task Start(string directory,CancellationToken stop)
    {
        if(!OperatingSystem.IsLinux()||!Environment.Is64BitProcess)throw new PlatformNotSupportedException("Linux qualification lab only.");
        var watch=Stopwatch.StartNew();string model=Path.GetFullPath(Path.Combine(directory,LocalWorker.Model));
        await Verify(model,LocalWorker.Digest,stop);await Verify(archive,ArchiveDigest,stop);
        staging=Directory.CreateTempSubdirectory("hb-qualified-llama-").FullName;
        using(var input=File.OpenRead(archive))using(var gz=new GZipStream(input,CompressionMode.Decompress))TarFile.ExtractToDirectory(gz,staging,overwriteFiles:false);
        string exe=Path.Combine(staging,"llama-b13368","llama-server");
        if(!File.Exists(exe))throw new IOException("Unexpected pinned archive layout.");
        int port;using(var socket=new TcpListener(IPAddress.Loopback,0)){socket.Start();port=((IPEndPoint)socket.LocalEndpoint).Port;}
        string key=Convert.ToHexString(RandomNumberGenerator.GetBytes(32));client.BaseAddress=new($"http://127.0.0.1:{port}/");client.DefaultRequestHeaders.Authorization=new("Bearer",key);
        var launch=new ProcessStartInfo(exe){UseShellExecute=false,WorkingDirectory=Path.GetDirectoryName(exe)!,RedirectStandardError=true,RedirectStandardOutput=true};
        foreach(var variable in launch.Environment.Keys.ToArray())if(variable.StartsWith("LLAMA_",StringComparison.OrdinalIgnoreCase)||variable.StartsWith("GGML_",StringComparison.OrdinalIgnoreCase)||variable=="LD_PRELOAD")launch.Environment.Remove(variable);
        launch.Environment["LLAMA_API_KEY"]=key;launch.Environment["LD_LIBRARY_PATH"]=launch.WorkingDirectory;
        foreach(var argument in new[]{"-m",model,"--host","127.0.0.1","--port",port.ToString(),"--log-disable","--no-webui","--no-warmup","--reasoning","off","-c","16384","-np","1","-t",Math.Clamp(Environment.ProcessorCount-1,2,8).ToString()})launch.ArgumentList.Add(argument);
        process=Process.Start(launch)??throw new IOException("Cannot start pinned Linux llama-server.");process.BeginErrorReadLine();process.BeginOutputReadLine();
        for(int i=0;i<600;i++){
            stop.ThrowIfCancellationRequested();if(process.HasExited)throw new IOException($"Pinned Linux llama-server exited {process.ExitCode}.");Sample();
            try{using var response=await client.GetAsync("health",stop);if(response.IsSuccessStatusCode){LoadMilliseconds=watch.ElapsedMilliseconds;return;}}catch(HttpRequestException){}
            await Task.Delay(200,stop);
        }
        throw new TimeoutException("Linux model load timed out.");
    }
    public async Task<string> Ask(string system,string evidence,object schema,CancellationToken stop){
        LastMetrics=null;
        var timer=Stopwatch.StartNew();
        var answer=await LocalWorker.AskCompletion(client,system,evidence,schema,stop,m=>LastMetrics=m);
        Sample();Turns++;TurnMilliseconds.Add(timer.Elapsed.TotalMilliseconds);ResponseMetrics.Add(LastMetrics);
        return answer;
    }
    public async ValueTask DisposeAsync(){
        client.Dispose();var running=Interlocked.Exchange(ref process,null);
        try{if(running!=null){if(!running.HasExited)running.Kill(true);await running.WaitForExitAsync().WaitAsync(TimeSpan.FromSeconds(10));Exited=running.HasExited;running.Dispose();}else Exited=true;}
        finally{if(Exited&&staging!=null)Directory.Delete(staging,true);}
    }
}

internal static class LocalProfilerQualification
{
    public static void VerifyRollback(string root,string executable,string report)
    {
        var game=Game.Manual(Path.GetFullPath(executable));game.RequireCurrentBuild();
        var store=new ProfileStore(root);
        var saved=store.Load(game.Id)??throw new InvalidDataException("No saved profile");
        var previous=store.Load(game.Id,true)??throw new InvalidDataException("No preceding profile");
        if(saved.Build!=game.Build||previous.Build!=game.Build||saved.GameId!=game.Id||previous.GameId!=game.Id)
            throw new InvalidDataException("Profile rollback build/identity mismatch");
        string currentDigest=ProfileStore.Fingerprint(saved),previousDigest=ProfileStore.Fingerprint(previous);
        if(currentDigest==previousDigest)throw new InvalidDataException("Rollback fixture has no meaningful prior state.");
        var knowledge=Files.Load<Decision>(Path.Combine(root,game.Id+".knowledge"));
        bool rollback=false,oldKnowledgeIncompatible=false,restored=false;
        try
        {
            // Same atomic store backup replacement used by the real UI.
            // This command is run on a private copy of the real profile.
            store.Save(game.Id,previous);
            rollback=ProfileStore.Fingerprint(store.Load(game.Id))==previousDigest&&
                ProfileStore.Fingerprint(store.Load(game.Id,true))==currentDigest;
            oldKnowledgeIncompatible=knowledge==null||ProfileStore.Fingerprint(knowledge.Candidate)!=ProfileStore.Fingerprint(store.Load(game.Id));
            if(!rollback||!oldKnowledgeIncompatible)throw new InvalidDataException("Rollback failed to restore exact prior profile or invalidate new learned knowledge.");
        }
        finally
        {
            store.Save(game.Id,saved);
            restored=ProfileStore.Fingerprint(store.Load(game.Id))==currentDigest&&ProfileStore.Fingerprint(store.Load(game.Id,true))==previousDigest;
            if(!restored)throw new InvalidDataException("Reapply failed.");
        }
        File.WriteAllText(report,JsonSerializer.Serialize(new{game.Build,Current=currentDigest,Previous=previousDigest,Rollback=rollback,
            OldKnowledgeIncompatible=oldKnowledgeIncompatible,Reapplied=restored,ModelRequired=false,
            Note="Actual saved game profiles in private copy, same atomic ProfileStore as Restore previous UI. No worker/model inference."},new JsonSerializerOptions{WriteIndented=true}));
        Console.WriteLine("PASS actual offline profile rollback, incompatible knowledge exclusion and exact reapply");
    }

    internal static AuthorizedGameDescriptor? ResolveDescriptor(Game game,AuthorizedGameDescriptor? declaration,RuntimeSourceIdentity? runtime)
    {
        if(runtime!=null)
        {
            if(!runtime.Matches(game))throw new InvalidDataException("Runtime identity/build mismatch.");
            if(runtime.Adapter==EventAdapter.Generic)
            {
                if(declaration is not {IntegrationKind:"ReusableRuntime"}||!UnityObserverPackageCatalog.ApprovedInstalled(game)||
                    RuntimeSourceIdentity.TryDeclaredUnity(game,declaration)!=runtime)
                    throw new InvalidDataException("Unity runtime requires the exact installed reusable package.");
                return null;
            }
            if(declaration!=null)throw new InvalidDataException("Runtime qualification cannot be supplied by a developer exporter.");
            return null;
        }
        if(declaration==null||declaration.IntegrationKind=="ReusableRuntime")throw new InvalidDataException("No explicitly enabled developer exporter.");
        return declaration;
    }
    // Actual installed exact candidate; negative controls change in-memory
    // claims only, not the installation, and do not run any model or game.
    public static void VerifyUnityBinding(string executable)
    {
        var game=Game.Manual(Path.GetFullPath(executable));game.RequireCurrentBuild();
        var descriptor=AuthorizedGameDescriptor.Read(game)??throw new InvalidDataException("Descriptor absent");
        var runtime=RuntimeSourceIdentity.TryDeclaredUnity(game,descriptor)??throw new InvalidDataException("Runtime absent");
        if(ResolveDescriptor(game,descriptor,runtime)!=null)throw new InvalidDataException("Exact runtime mistaken for developer exporter");
        void Reject(AuthorizedGameDescriptor? d,RuntimeSourceIdentity? r)
        {try{ResolveDescriptor(game,d,r);}catch(InvalidDataException){return;}throw new InvalidDataException("Invalid qualification binding accepted");}
        Reject(descriptor with {IntegrationKind="DeveloperExporter"},runtime);
        Reject(descriptor,runtime with {AdapterFingerprint=new string(runtime.AdapterFingerprint[0]=='A'?'B':'A',64)});
        Reject(descriptor,runtime with {GameBuild="wrong-build"});Reject(descriptor with {CompleteEffects=true},runtime);
        Reject(descriptor,null);Reject(null,runtime);
        Console.WriteLine(JsonSerializer.Serialize(new{game.Id,game.Build,Runtime=runtime,Passed="Exact installed reusable identity and six negative controls"}));
    }

    public static async Task Run(string root,string executable,string package,string archive,string report,RuntimeSourceIdentity? runtime=null,bool fixedResearchEvidencePlan=false)
    {
        var startedAtUtc=DateTimeOffset.UtcNow;
        var game=Game.Manual(Path.GetFullPath(executable));game.RequireCurrentBuild();
        var inventory=Profiler.Inspect(game);var declaration=inventory.DeclaredExporter;
        declaration=ResolveDescriptor(game,declaration,runtime);
        string? engineName=runtime?.EngineVersion??declaration?.EngineVersion;string? middlewareName=runtime?.RuntimeVersion??declaration?.MiddlewareVersion;
        var store=new ProfileStore(root);var previous=store.Load(game.Id);
        var cacheRoot=Path.Combine(root,"cache");Dictionary<string,Sample> samples;EffectHistory[] histories;
        await using(var cache=new Observations(cacheRoot,game,runtime:runtime)){
            samples=cache.Read(out _,ObservationRoute.Engine);
            histories=cache.ReadHistories(128);
        }
        if(!samples.Values.Any(s=>s.Event?.Spectrum!=null)&&!histories.Any(h=>h.Complete&&h.Points.Any(p=>p.Spectrum!=null)))
            throw new InvalidDataException("Real source spectral observations missing; collect an actual game session first.");
        Console.WriteLine($"Actual game {game.Title}; {engineName??"engine unknown"}, {middlewareName}; {samples.Count} real snapshots / {histories.Length} lifecycle histories.");
        var worker=new LinuxQualificationWorker(Path.GetFullPath(archive));var timer=Stopwatch.StartNew();
        var progress=new List<string>();string? failure=null;SpatialProfile? candidate=null;bool persisted=false;
        var workerProgress=new List<ProfilerProgressMetrics>();
        void ReportMetrics(ProfilerProgressMetrics item)
        {
            // Retain actual stage, request/awaiting state, source selection
            // counts and response timing. A duplicate report that changes
            // only elapsed time or peak working set need not bloat the trace.
            if(workerProgress.LastOrDefault() is {} previous&&
                (previous with {Elapsed=item.Elapsed,PeakWorkingSetBytes=item.PeakWorkingSetBytes})==item)return;
            workerProgress.Add(item);
            Console.WriteLine("Profiler numeric telemetry: "+JsonSerializer.Serialize(item));
        }
        try{
            candidate=await new Profiler(root,game,package,message=>{Console.WriteLine(message);progress.Add(message);},()=>worker,
                new Capabilities(true,false,"digital qualified renderer (no physical controller)",false,declaration?.Adapter,declaration,runtime),observationRoute:ObservationRoute.Engine,metrics:ReportMetrics,fixedResearchEvidencePlan:fixedResearchEvidencePlan).Run(default);
            var reread=store.Load(game.Id);persisted=reread!=null&&ProfileStore.Fingerprint(candidate)==ProfileStore.Fingerprint(reread)&&reread.Build==game.Build;
            if(!persisted||!worker.Exited)throw new InvalidDataException("Profile commit or worker termination not verified.");
        }catch(Exception e){failure=e.GetType().Name+": "+e.Message;Console.Error.WriteLine(failure);}
        // Preserve exact failure evidence, no fake fallback or hardcoded candidate.
        var active=store.Load(game.Id);var prior=previous?.Version==2&&previous.Build==game.Build?previous.WithAuthorizedEventDefaults():SpatialProfile.Universal.WithAuthorizedEventDefaults();
        var before=ProfilingSdk.Replay(prior,samples.Values);
        var after=candidate!=null?ProfilingSdk.Replay(candidate,samples.Values):null;
        File.WriteAllText(report,JsonSerializer.Serialize(new{game.Title,game.Build,Engine=engineName,Middleware=middlewareName,RuntimeAdapter=runtime,Model=LocalWorker.Model,PlanningMode=fixedResearchEvidencePlan?"fixed research evidence":"model",
            ModelHash=LocalWorker.Digest,Runtime="llama.cpp b13368 Linux CPU (pinned archive)",InitialObservations=samples.Count,InitialHistories=histories.Length,CompleteHistories=histories.Count(h=>h.Complete),EventIds=samples.Values.Where(s=>s.Event!=null).Select(s=>s.Event!.Value.Id).Concat(histories.Select(h=>h.Id)).Distinct().Order().ToArray(),PreviousProfileFingerprint=ProfileStore.Fingerprint(previous),
            worker.Turns,worker.LoadMilliseconds,worker.TurnMilliseconds,worker.PeakBytes,worker.Exited,persisted,ElapsedMilliseconds=timer.ElapsedMilliseconds,
            ResponseMetrics=worker.ResponseMetrics,ResponsesWithRate=worker.ResponseMetrics.Count(m=>m?.CompletionTokensPerSecond!=null),
            ResponsesWithPromptTokens=worker.ResponseMetrics.Count(m=>m?.PromptTokens!=null),
            ResponsesWithCompletionTokens=worker.ResponseMetrics.Count(m=>m?.CompletionTokens!=null),
            ResponsesWithPromptProcessingTime=worker.ResponseMetrics.Count(m=>m?.PromptProcessingTime!=null),
            ResponsesWithGenerationTime=worker.ResponseMetrics.Count(m=>m?.GenerationTime!=null),WorkerProgress=workerProgress,
            StartedAtUtc=startedAtUtc,FinishedAtUtc=DateTimeOffset.UtcNow,CandidateFingerprint=candidate==null?null:ProfileStore.Fingerprint(candidate),Failure=failure,PreviousPreserved=failure==null||ProfileStore.Fingerprint(previous)==ProfileStore.Fingerprint(active),Before=before,After=after,Candidate=candidate,Progress=progress},new JsonSerializerOptions{WriteIndented=true}));
        if(failure!=null)throw new InvalidDataException("Actual model qualification failed; see report.");
    }
}
