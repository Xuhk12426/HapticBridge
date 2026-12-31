using System.Diagnostics;
using HapticBridge.Core.Spatial;

if(args is ["asset-natural-description-liquid",var naturalPackage,var naturalArchive,var naturalStaging,var naturalReport,var naturalCount,var naturalManifestSha,var naturalFamilyGate,var naturalFamilyGateSha,var naturalScope,var naturalScopeSha]){
    await LiquidNaturalDescriptionDiagnostic.Run(naturalPackage,naturalArchive,naturalStaging,naturalReport,int.Parse(naturalCount),naturalManifestSha,naturalFamilyGate,naturalFamilyGateSha,naturalScope,naturalScopeSha);return;}
if(args is ["legacy-collector-settlement-tests"]){await ResearchCollectorSettlementTests.Run();return;}
if(args is ["legacy-offline-profiler-policy-tests"]){await OpenAL123OfflineProfilerTests.Run();return;}
if(args is ["asset-content-protocol-tests"]){await AssetContentProtocolTests.Run();return;}
if(args is [var contentMode,var contentPackage,var contentArchive,var contentStaging,var contentReport,var contentCount,var contentManifestSha,var contentFamilyGate,var contentFamilyGateSha]&&contentMode is ("asset-content-relevance-liquid" or "asset-content-relevance-qwen")){
    await AssetContentRelevanceQualification.Run(contentPackage,contentArchive,contentStaging,contentReport,contentMode=="asset-content-relevance-qwen",int.Parse(contentCount),contentManifestSha,contentFamilyGate,contentFamilyGateSha);return;}
if(args is [var assetMode,var assetPackage,var assetArchive,var assetStaging,var assetReport,var assetCount,var assetManifestSha]&&assetMode is ("asset-relevance-liquid" or "asset-relevance-qwen")){
    await AssetRelevanceQualification.Run(assetPackage,assetArchive,assetStaging,assetReport,assetMode=="asset-relevance-qwen",int.Parse(assetCount),assetManifestSha);return;}
if(args is ["wwise-generated-metadata",..var wwise]){WwiseGeneratedMetadataTests.Run(wwise.FirstOrDefault());return;}
if(args is ["typed-context"]){await ProfilerTests.RunTypedContext();return;}
if(args is ["persistent-source-identity"]){ProfilerTests.PersistentSourceIdentity();return;}
if(args is ["external-launch-quiescence"]){await ProfilerTests.ExternalLaunchQuiescence();return;}
if(args is ["maintenance-gate"]){await PlayGateMaintenanceTests.Run();return;}
if(args is ["production-intensity-control"]){ProfilerTests.ProductionIntensityControl();return;}
if(args is ["concurrent-identity-budget"]){ProfilerTests.ConcurrentIdentityBudget();return;}
if(args is ["independent-amplitude-control"]){GameProfileHoldout.IndependentAmplitudeControl();return;}
if(args is ["event-phase-isolation"]){GameProfileHoldout.EventPhaseIsolationControl();return;}
if(args is ["repeated-edit-recovery"]){await ProfilerTests.RunRepeatedEditRecovery();return;}
if(args is ["classification-review-scope"]){await ProfilerTests.RunClassificationReviewScope();return;}
if(args is ["discovery-prompt-budget"]){await ProfilerTests.RunDiscoveryPromptBudget();return;}
if(args is ["discovery-lifecycle-evidence"]){await ProfilerTests.RunDiscoveryLifecycleEvidence();return;}
if(args is ["discovery-scheduling"]){await ProfilerTests.RunDiscoveryScheduling();return;}
if(args is ["abstention-review"]){await ProfilerTests.RunAbstentionReview();return;}
if(args is ["runtime-game-observe-research123",var legacyFeed,var legacyExe,var legacyLibrary,var legacyRoot,var legacySeconds,var legacyReport,var legacyReceipt,var legacyGrantSha]){
    var game=Game.Manual(Path.GetFullPath(legacyExe));var legacy=OpenAL123ResearchScope.Open(game,Path.GetFullPath(legacyLibrary),Path.GetDirectoryName(Path.GetFullPath(legacyFeed))!,legacyGrantSha);
    await AuthorizedGameLive.Run(legacyFeed,EventAdapter.OpenAL,int.Parse(legacySeconds),legacyReport,false,game,legacyRoot,runtime:legacy.Runtime,discoveryOnly:true,researchCollectorReceipt:legacyReceipt,legacyResearch:legacy);return;}
if(args is ["issue-liquid-openal123-research-grant",var legacyIssuerExe,var legacyIssuerLibrary,var legacyCapture,var legacyIntegritySha,var legacyOriginalGrantSha,var legacyCollector,var legacyCollectorSha]){
    var game=Game.Manual(Path.GetFullPath(legacyIssuerExe));var legacy=OpenAL123ResearchScope.Open(game,Path.GetFullPath(legacyIssuerLibrary),Path.GetFullPath(legacyCapture),legacyOriginalGrantSha);
    Console.WriteLine(OpenALResearchGrantIssuer.Issue(game,legacy.Runtime,legacyCapture,legacyIntegritySha,legacyOriginalGrantSha,legacyCollector,legacyCollectorSha,legacy));return;}
if(args is ["verify-openal123-research-scope",var negativeExe,var negativeLibrary,var negativeScope,var negativeGrant]){
    OpenAL123ResearchScopeChecks.Run(negativeExe,negativeLibrary,negativeScope,negativeGrant);return;}
if(args is ["runtime-game-observe-research",var rawFeed,var rawExe,var rawLibrary,var rawRoot,var rawSeconds,var rawReport,var collectorReceipt]){
    var game=Game.Manual(Path.GetFullPath(rawExe));var runtime=RuntimeSourceIdentity.OpenALQualification(game,Path.GetFullPath(rawLibrary));
    await AuthorizedGameLive.Run(rawFeed,EventAdapter.OpenAL,int.Parse(rawSeconds),rawReport,false,game,rawRoot,runtime:runtime,discoveryOnly:true,researchCollectorReceipt:collectorReceipt);return;}
if(args is ["runtime-game-observe",var feedPath,var exePath,var libraryPath,var rootPath,var secondsPath,var reportPath]) {
    var game=Game.Manual(Path.GetFullPath(exePath));var runtime=RuntimeSourceIdentity.OpenALQualification(game,Path.GetFullPath(libraryPath));
    await AuthorizedGameLive.Run(feedPath,EventAdapter.OpenAL,int.Parse(secondsPath),reportPath,false,game,rootPath,runtime:runtime,discoveryOnly:true);return; }
if(args is ["runtime-game-profile",var activeFeed,var activeExe,var activeLib,var activeRoot,var activeSeconds,var activeReport]) {
    var game=Game.Manual(Path.GetFullPath(activeExe));var runtime=RuntimeSourceIdentity.OpenALQualification(game,Path.GetFullPath(activeLib));
    var profile=new ProfileStore(activeRoot).Load(game.Id)??throw new InvalidDataException("No saved runtime profile");
    if(profile.Build!=game.Build||profile.RuntimeAdapterFingerprint!=runtime.AdapterFingerprint)throw new InvalidDataException("Incompatible runtime profile");
    await AuthorizedGameLive.Run(activeFeed,EventAdapter.OpenAL,int.Parse(activeSeconds),activeReport,false,game,activeRoot,profile,runtime);return; }
if(args is [var runtimeProfilerMode,var runtimeRoot,var runtimeExe,var runtimeLibrary,var runtimePackage,var runtimeArchive,var runtimeReport]&&runtimeProfilerMode is ("qualify-runtime-profiler" or "qualify-runtime-profiler-fixed-plan")) {
    var game=Game.Manual(Path.GetFullPath(runtimeExe));var runtime=RuntimeSourceIdentity.OpenALQualification(game,Path.GetFullPath(runtimeLibrary));
    await LocalProfilerQualification.Run(runtimeRoot,runtimeExe,runtimePackage,runtimeArchive,runtimeReport,runtime,runtimeProfilerMode=="qualify-runtime-profiler-fixed-plan");return; }
if(args is ["runtime-unity-install-candidate",var approvedGame,var approvedArchive]){
    var game=Game.Manual(Path.GetFullPath(approvedGame));
    var pin=UnityObserverPackageCatalog.Find(RuntimeAdapterDiscovery.Inspect(game))??throw new InvalidDataException("No exact package candidate");
    Console.WriteLine(System.Text.Json.JsonSerializer.Serialize(UnityObserverPackage.Install(game,Path.GetFullPath(approvedArchive),pin.ArchiveSha256)));
    var refreshed=Game.Manual(Path.GetFullPath(approvedGame));
    if(!UnityObserverPackageCatalog.ApprovedInstalled(refreshed))throw new InvalidDataException("Installed bytes failed exact package pin");
    return;}
if(args is ["runtime-unity-remove-candidate",var removeGame]){
    UnityObserverPackage.Remove(Game.Manual(Path.GetFullPath(removeGame)));return;}
if(args is ["qualify-unity-binding-test",var unityBindingGame]){LocalProfilerQualification.VerifyUnityBinding(unityBindingGame);return;}
if(args is ["qualify-unity-runtime-profiler",var unityRoot,var unityGame,var unityPackage,var unityArchive,var unityReport]) {
    var game=Game.Manual(Path.GetFullPath(unityGame));
    if(!UnityObserverPackageCatalog.ApprovedInstalled(game))throw new InvalidDataException("Exact direct-feed Unity package required");
    var runtime=RuntimeSourceIdentity.TryDeclaredUnity(game,AuthorizedGameDescriptor.Read(game))??throw new InvalidDataException("Compatible reusable Unity runtime unavailable");
    await LocalProfilerQualification.Run(unityRoot,unityGame,unityPackage,unityArchive,unityReport,runtime);return; }
if(args is ["runtime-unity-binding",var unityExe]) {
    var game=Game.Manual(Path.GetFullPath(unityExe));
    var manifest=AuthorizedGameDescriptor.Read(game);
    var identity=RuntimeSourceIdentity.TryDeclaredUnity(game,manifest);
    if(identity==null||!identity.Matches(game))throw new InvalidDataException("No exact compatible installed runtime package");
    Console.WriteLine(System.Text.Json.JsonSerializer.Serialize(identity,SpatialProfile.Options));return; }
if(args is ["runtime-evidence-tests"]){RuntimeEvidenceTests.Run();return;}
if(args is ["runtime-next-launch"]){await RuntimeNextLaunchTests.Run();return;}
if(args is ["runtime-asset-references",var referenceExe,var trace]) {
    var game=Game.Manual(Path.GetFullPath(referenceExe));
    var ids=File.ReadLines(trace).Where(line=>AuthorizedEventFeed.TryDecodePacket(line,EventAdapter.OpenAL,0,out _,out _))
        .Select(line=>{AuthorizedEventFeed.TryDecodePacket(line,EventAdapter.OpenAL,0,out var item,out _);return item.Id;}).Distinct();
    Console.WriteLine(System.Text.Json.JsonSerializer.Serialize(RuntimeAssetEvidence.FindOpenAlWavReferences(game,ids),SpatialProfile.Options));return; }
if(args is ["runtime-dependencies",var exe]) { Console.WriteLine(System.Text.Json.JsonSerializer.Serialize(RuntimeAdapterDiscovery.Inspect(Game.Manual(Path.GetFullPath(exe))),SpatialProfile.Options));return; }
if(args is ["prior-build-source-hint"]){await ProfilerTests.RunPriorBuildSourceHint();return;}
if(args is ["intentional-ui-cue"]){IntentionalUiCueTests.Run();return;}
if(args is ["nuisance-capacity"]){ProfilerTests.NuisanceVoiceCapacity();return;}
if(args is ["profiler-telemetry"]){await ProfilerTelemetryTests.Run();return;}
if(args is ["issue-liquid-openal-research-grant",var issuerExe,var issuerLibrary,var issuerCapture,var issuerIntegritySha,var issuerOriginalGrantSha,var issuerCollector,var issuerCollectorSha]){
    var game=Game.Manual(Path.GetFullPath(issuerExe));var runtime=RuntimeSourceIdentity.OpenALQualification(game,Path.GetFullPath(issuerLibrary));
    Console.WriteLine(OpenALResearchGrantIssuer.Issue(game,runtime,issuerCapture,issuerIntegritySha,issuerOriginalGrantSha,issuerCollector,issuerCollectorSha));return;}
if(args is ["qualify-liquid-openal123-runtime-profiler-fixed-plan-qa",var legacyProfileRoot,var legacyProfileExe,var legacyProfileLibrary,var legacyProfilePackage,var legacyProfileArchive,var legacyProfileStaging,var legacyProfileAudio,var legacyOriginalGrant,var legacyDerivedGrant,var legacyCount,var legacyProfileReport]){
    var game=Game.Manual(Path.GetFullPath(legacyProfileExe));var legacy=OpenAL123ResearchScope.Open(game,Path.GetFullPath(legacyProfileLibrary),Path.GetFullPath(legacyProfileAudio),legacyOriginalGrant);
    await LiquidActualProfilerQualification.Run(legacyProfileRoot,game,legacy.Runtime,legacyProfilePackage,legacyProfileArchive,legacyProfileStaging,legacyProfileAudio,legacyDerivedGrant,int.Parse(legacyCount),legacyProfileReport,true,true,false,legacy);return;}
if(args is [var liquidProfilerMode,var liquidRoot,var liquidExe,var liquidLibrary,var liquidPackage,var liquidArchive,var liquidStaging,var liquidAudio,var liquidGrant,var liquidCount,var liquidReport]&&liquidProfilerMode is ("qualify-liquid-runtime-profiler" or "qualify-liquid-runtime-profiler-fixed-plan" or "qualify-liquid-runtime-profiler-fixed-plan-qa" or "qualify-qwen-runtime-profiler-fixed-plan-qa")){
    var game=Game.Manual(Path.GetFullPath(liquidExe));var runtime=RuntimeSourceIdentity.OpenALQualification(game,Path.GetFullPath(liquidLibrary));
    await LiquidActualProfilerQualification.Run(liquidRoot,game,runtime,liquidPackage,liquidArchive,liquidStaging,liquidAudio,liquidGrant,int.Parse(liquidCount),liquidReport,liquidProfilerMode!="qualify-liquid-runtime-profiler",liquidProfilerMode is "qualify-liquid-runtime-profiler-fixed-plan-qa" or "qualify-qwen-runtime-profiler-fixed-plan-qa",liquidProfilerMode=="qualify-qwen-runtime-profiler-fixed-plan-qa");return;}
if(args is ["liquid-profiler-research"]){await LiquidProfilerResearchTests.Run();return;}
if(args is ["managed-source-reference"]){await ManagedSourceReferenceTests.Run();return;}
if(args is ["discovery-contract"]){await ProfilerTests.RunDiscoveryContract();return;}
if(args is ["authorized-quiet-threshold",var quietTrace,var quietReport]){GameProfileHoldout.RunQuietThresholdComparison(quietTrace,quietReport);return;}
if(args is ["observation-churn",var churnSeconds,var churnReport]){await ObservationBenchmark.RunChurn(churnReport,int.Parse(churnSeconds));return;}
if(args is ["observation-benchmark",var observationBenchmark]){await ObservationBenchmark.Run(observationBenchmark);return;}
if(args is ["discovery-checkpoint-holdout",var pendingRoot,var pendingExe,var pendingTrace,var pendingTruth,var pendingReport,..var pendingObserved]){GameProfileHoldout.RunDiscovery(pendingRoot,pendingExe,pendingTrace,pendingTruth,pendingReport,pendingObserved,checkpointOnly:true);return;}
if(args is ["discovery-concurrent-holdout",var concurrentRoot,var concurrentExe,var concurrentTrace,var concurrentTruth,var concurrentReport]){GameProfileHoldout.RunConcurrentDiscovery(concurrentRoot,concurrentExe,concurrentTrace,concurrentTruth,concurrentReport);return;}
if(args is ["discovery-profile-holdout",var discoveryRoot,var discoveryExe,var discoveryTrace,var discoveryTruth,var discoveryReport,..var observedTraces]){GameProfileHoldout.RunDiscovery(discoveryRoot,discoveryExe,discoveryTrace,discoveryTruth,discoveryReport,observedTraces);return;}
if(args is [var profileAction,var profileFeed,var profileAdapter,var profileDuration,var profileReport,var profileExe,var actualProfileRoot]&&
    profileAction is "authorized-game-profile" or "authorized-game-profile-observe"){
    var g=Game.Manual(Path.GetFullPath(profileExe));g.RequireCurrentBuild();
    var profile=new ProfileStore(actualProfileRoot).Load(g.Id)??throw new InvalidDataException("No saved profile");
    if(profile.Build!=g.Build)throw new InvalidDataException("Profile build mismatch");
    bool collect=profileAction=="authorized-game-profile-observe";
    await AuthorizedGameLive.Run(profileFeed,Enum.Parse<EventAdapter>(profileAdapter),int.Parse(profileDuration),profileReport,true,
        collect?g:null,collect?actualProfileRoot:null,profile.WithAuthorizedEventDefaults());return;
}
if(args is ["game-profile-holdout",var holdoutRoot,var holdoutExe,var holdoutTrace,var holdoutReport]) { GameProfileHoldout.Run(holdoutRoot,holdoutExe,holdoutTrace,holdoutReport);return; }
if(args is ["hold-profile-job",var profileRoot,var executable]) { await ProfilerTests.HoldProfileJob(profileRoot,executable);return; }
if(args is ["hold-observation-cache",var cacheRoot]) { ProfilerTests.HoldObservationCache(cacheRoot);return; }
if(args is ["authorized-game-audio",var recordedWave,var audioReport]) { AuthorizedGameAudio.Run(recordedWave,audioReport);return; }
if(args is ["primary-spectrum-benchmark",var primaryBenchmark]) { PrimarySpectrumBenchmark.Run(primaryBenchmark);return; }
if(args is ["authorized-game-observe",var observationPath,var observationAdapter,var observationSeconds,var observationReport,var observationExe,var observationRoot]) {
    var game=Game.Manual(Path.GetFullPath(observationExe));
    await AuthorizedGameLive.Run(observationPath,Enum.Parse<EventAdapter>(observationAdapter),int.Parse(observationSeconds),observationReport,true,game,observationRoot);return; }
if(args is ["qualify-profile-rollback",var rollbackRoot,var rollbackGame,var rollbackReport]){LocalProfilerQualification.VerifyRollback(rollbackRoot,rollbackGame,rollbackReport);return;}
if(args is ["qualify-local-profiler",var qualifierRoot,var qualifierGame,var qualifierPackage,var qualifierArchive,var qualifierReport]) {
    await LocalProfilerQualification.Run(qualifierRoot,qualifierGame,qualifierPackage,qualifierArchive,qualifierReport);return; }
if(args is ["authorized-game-primary",var primaryPath,var primaryAdapter,var primaryDuration,var primaryReport]) { await AuthorizedGameLive.Run(primaryPath,Enum.Parse<EventAdapter>(primaryAdapter),int.Parse(primaryDuration),primaryReport,true);return; }
if(args is ["authorized-game-live",var eventPath,var adapterName,var duration,var resultPath]) { await AuthorizedGameLive.Run(eventPath,Enum.Parse<EventAdapter>(adapterName),int.Parse(duration),resultPath);return; }
if(args is ["source-snapshot-health",var sourceHealthDirectory]){NativeFeedInteropTests.RunSnapshotHealth(sourceHealthDirectory);return;}
if(args is ["legacy-spectrum",var legacyPath]) { NativeFeedInteropTests.RunLegacySpectrum(legacyPath);return; }
if(args is ["unreal-spectrum",var unrealPath]) { NativeFeedInteropTests.RunUnrealSpectrum(unrealPath);return; }
if(args is ["wwise-source-health",var wwiseHealthPath]){await NativeFeedInteropTests.RunWwiseHealth(wwiseHealthPath);return;}
if(args is ["wwise-source-publisher",var wwisePublisherPath]) {NativeFeedInteropTests.RunWwisePublisher(wwisePublisherPath);return;}
if(args is ["wwise-spectrum",var wwisePath]) { NativeFeedInteropTests.RunWwiseSpectrum(wwisePath);return; }
if(args is ["fmodex-snapshot",var fmodexPath]){NativeFeedInteropTests.RunFmodExSnapshot(fmodexPath);return;}
if(args is ["openal-snapshot",var snapshotPath]) { NativeFeedInteropTests.RunOpenALSnapshot(snapshotPath);return; }
if(args is ["openal-feed",var openAlPath]) { NativeFeedInteropTests.RunOpenAL(openAlPath);return; }
if(args is ["rolling-native",var rollingExecutable,var rollingDirectory]) { await NativeFeedInteropTests.RunRolling(rollingExecutable,rollingDirectory);return; }
if(args is ["native-feed",var nativePath]) { NativeFeedInteropTests.Run(nativePath);return; }
if(args is ["partial-runtime-interop",var dotnetPath,var legacyProducer]){await PartialRuntimeOwnershipTests.RunLegacyInterop(dotnetPath,legacyProducer);return;}
if(args is ["authorized-feed"]) { await AuthorizedFeedTests.Run();return; }
if(args is ["corrective"]) { await CorrectiveTests.Run();
await ManagedSourceReferenceTests.Run();return; }
if(args is ["overlap-audit"]) { OverlapAudit.Run();return; }
if(args is ["dsp-audit"]) { DspAuditTests.Run();return; }
if(args is ["full-spectrum-audit"]) { FullSpectrumAudit.Run();return; }
if(args is ["full-spectrum-verify"]) { FullSpectrumAudit.Verify();return; }
if(args is ["full-spectrum-mixtures"]) { FullSpectrumAudit.Mixtures();return; }
if(args is ["full-spectrum-export",var spectralDirectory]) { FullSpectrumAudit.Export(spectralDirectory);return; }
if(args is ["stem-audit",var stemDirectory]) { StemAudit.Run(stemDirectory);return; }
if(args is ["envelope-audit"]) { EnvelopeAudit.Run();return; }
if(args is ["kemar-audit",var kemarDirectory]) { KemarAudit.Run(kemarDirectory);return; }
if(args is ["transport-audit"]) { await TransportAuditTests.Run();return; }
if(args is ["natural-matrix",var matrixDirectory]) { NaturalAuditTests.Run(matrixDirectory,true);return; }
if(args is ["natural-audit",var naturalDirectory]) { NaturalAuditTests.Run(naturalDirectory);return; }
if(args is ["verify-runtime",var package]) { await LocalWorker.VerifyEngine(package,default);Console.WriteLine("PASS pinned runtime archive contents (not executed)");return; }
if(args is ["openal"]) { await OpenAlFixture.Run();return; }
if(args is ["openal-render",var labRoot]) { await OpenAlFixture.Render(labRoot);return; }
if(args is ["live",var logPath]) { await LiveTest.Listen(logPath);return; }
if (args is ["devtest", var operation, var worldPath])
{
    Console.WriteLine(DigAdapter.Manage(worldPath, operation));
    return;
}
if (args is ["dig", var message])
{
    var pcm = new short[480];
    new SpatialEngine(SpatialProfile.Default).RenderDig(message, pcm);
    Console.WriteLine($"L {pcm.Where((_,i)=>i%2==0).Max()} R {pcm.Where((_,i)=>i%2==1).Max()}");
    return;
}
if (args is ["replay", var action]) { ReplayTool.Run(action); return; }
static void Check(bool condition, string message) { if (!condition) throw new Exception(message); }
static short[] Tone(double hz, double leftGain, double rightGain, int offset = 0) {
    var x = new short[480];
    for (int i=0;i<240;i++) { double t=(offset+i)/48000d; x[2*i]=(short)(Math.Sin(2*Math.PI*hz*t)*leftGain*24000); x[2*i+1]=(short)(Math.Sin(2*Math.PI*hz*t)*rightGain*24000); }
    return x;
}
static SpatialEvent Run(SpatialEngine e, short[] x, short[] y) => e.Render(x,y);
var output = new short[480];
var silence = new SpatialEngine(SpatialProfile.Default);
var ev = Run(silence, new short[480], output);
Check(ev.Kind == Texture.Silence && ev.Confidence == 0, "silence classification");
Check(output.All(v=>v==0), "silence output");

var bass = new SpatialEngine(SpatialProfile.Default);
ev = Run(bass, Tone(70, .9, .08), output);
for(int n=1;n<24;n++) ev=Run(bass,Tone(70,.9,.08,n*240),output);
Check(ev.Pan < -.5, $"bass left pan {ev.Pan}");
Check(ev.Confidence > .1, "bass confidence");

var treble = new SpatialEngine(SpatialProfile.Default);
ev = Run(treble, Tone(1800,.05,.95), output);
Check(ev.Kind == Texture.MidHigh, $"treble classification {ev.Kind}");

var limiter = new SpatialEngine(new SpatialProfile(1,1,[new(Texture.Sustained,1,1,125)]));
for(int n=0;n<100;n++) { ev=Run(limiter,Tone(75,1,1,n*240),output); Check(output.All(v=>v>=-16000 && v<=16000),"output limiter"); }

var bench = new SpatialEngine(SpatialProfile.Default);
var input = Tone(90,.65,.4); var warm = new short[480];
for(int i=0;i<500;i++) bench.Render(input,warm);
long before=GC.GetAllocatedBytesForCurrentThread(); var sw=Stopwatch.StartNew();
for(int i=0;i<10000;i++) bench.Render(input,warm);
sw.Stop(); long allocated=GC.GetAllocatedBytesForCurrentThread()-before;
Console.WriteLine($"PASS assertions: silence, bass localization, treble classification, output bounds");
Console.WriteLine($"Benchmark 10,000 blocks: {sw.Elapsed.TotalMilliseconds:F2} ms, {sw.Elapsed.TotalMicroseconds/10000:F2} us/block, {allocated} allocated bytes");
Console.WriteLine($"Equivalent realtime budget: 5,000 us/block; utilization {sw.Elapsed.TotalMicroseconds/10000/5000*100:F3}%");

LibraryTests.Run();
SteeringTests.Run();
FullSpectrumAudit.Verify();
AdditionalTests.Run();
await ProfilerTests.Run();
await BoundaryTests.Run();
await LiveAdapterTests.Run();
await AuthorizedFeedTests.Run();
IntentionalUiCueTests.Run();
await CorrectiveTests.Run();
var mix = new SpatialEngine(SpatialProfile.Default);
double baseline = 0;
for (int n = 0; n < 20; n++)
{
    var block = Tone(80, .45, 0, n * 240);
    var bright = Tone(2600, 0, .9, n * 240);
    for (int i = 1; i < block.Length; i += 2) block[i] = bright[i];
    baseline += block.Select((x,i) => (i%2 == 0 ? -1d : 1d)*x*x).Sum();
    ev = mix.Render(block, output);
}
Console.WriteLine($"Competing treble: broadband balance sign {Math.Sign(baseline)}, bass pan {ev.Pan:F3}");
Check(baseline > 0 && ev.Pan < -.6, "bass against treble");

var evidence = new SessionEvidence("desktop");
for (int i=0; i<2000; i++) evidence.Observe(new(i*240, Texture.Sustained, 0, 1, .15, 0, 1));
var original = SpatialProfile.Default;
var tuned = ProfileLab.Tune(original, evidence);
var next = ProfileLab.Tune(tuned, evidence);
var score = ProfileLab.Replay(original);
var after = ProfileLab.Replay(next);
Check(after.Tail < score.Tail && after.Attack >= .95 * score.Attack, "incremental tuning");
Console.WriteLine($"Replay attack {score.Attack:F1} -> {after.Attack:F1}, tail {score.Tail:F1} -> {after.Tail:F1}");

var world = Directory.CreateTempSubdirectory();
try
{
    var mods = world.CreateSubdirectory("worldmods");
    File.WriteAllText(Path.Combine(world.FullName, "world.mt"), "gameid = devtest");
    DigAdapter.Manage(world.FullName, "install");
    DigAdapter.Manage(world.FullName, "verify");
    var marker = Path.Combine(mods.FullName, "hapticbridge", "user.txt");
    File.WriteAllText(marker, "unrelated");
    try { DigAdapter.Manage(world.FullName, "remove"); throw new Exception("Removed modified mod"); }
    catch (IOException) { Check(File.Exists(marker), "mod conflict"); }
    File.Delete(marker);
    DigAdapter.Manage(world.FullName, "remove");
    Check(!mods.EnumerateFileSystemInfos().Any(), "clean removal");
    new SpatialEngine(original).RenderDig("HB_DIG_V1 1.00000", output);
    Check(output.Where((_,i)=>i%2==0).All(x=>x==0) && output.Max()>0, "right dig");
    Console.WriteLine("PASS devtest install, conflict, restoration and right impact");
}
finally { world.Delete(true); }
