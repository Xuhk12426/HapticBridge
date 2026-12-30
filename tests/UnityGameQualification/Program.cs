using System.Diagnostics;
using System.Net;
using System.Security.Cryptography;
using System.Text.Json;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Core.Spatial;

// Independent production decoder/renderer control for compiled legacy producer.
if(args is ["producer-loss-lifecycle",var fixture]){VerifyProducerLifecycle(fixture);return 0;}

// Existing stock game via an exact installed authorized direct-feed package.
// Linux qualification only: no Windows handoff/WASAPI/physical hardware claim.
if(args is not [var runDir,var secondsText,var executable,var profileRoot,var mode] || mode is not ("observe" or "panel" or "heldout"))
    throw new ArgumentException("runDir timeoutSeconds executable profileRoot observe|panel|heldout");
string run=Path.GetFullPath(runDir),path=Path.Combine(run,"events.jsonl");
if(File.Exists(path)||File.Exists(Path.Combine(run,"livecheck-ready")))throw new InvalidDataException("Fresh live feed required.");
int seconds=int.Parse(secondsText);if(seconds is <30 or >925)throw new ArgumentOutOfRangeException(nameof(seconds));
var game=Game.Manual(Path.GetFullPath(executable));game.RequireCurrentBuild();
if(!UnityObserverPackageCatalog.ApprovedInstalled(game))throw new InvalidDataException("Exact production direct-feed package required.");
var identity=RuntimeSourceIdentity.TryDeclaredUnity(game,AuthorizedGameDescriptor.Read(game))??throw new InvalidDataException("Exact Unity runtime unavailable.");
if(identity.Adapter!=EventAdapter.Generic||!identity.Matches(game))throw new InvalidDataException("Runtime identity mismatch");
if(mode=="observe"&&Directory.Exists(profileRoot)&&Directory.EnumerateFileSystemEntries(profileRoot).Any())throw new InvalidDataException("Initial observation root must be empty, no prior profile or evidence.");
var store=new ProfileStore(profileRoot);bool heldout=mode=="heldout";
var saved=store.Load(game.Id);string frozen=Fingerprint(saved);
if(mode=="panel"&&saved!=null)throw new InvalidDataException("Seal independent panel before model inference.");
if(heldout&&!identity.HasPlayableProfile(game,saved))throw new InvalidDataException("No validated renderable exact-build/runtime profile.");
var chosen=(heldout?saved!:SpatialProfile.Universal).WithAuthorizedEventDefaults();
if(chosen.Graph==null)throw new InvalidDataException("No deterministic graph");
if(heldout)chosen=chosen with {Graph=chosen.Graph with {PreferAuthorizedEffects=true,StereoFallback=true}}; // MainWindow.Games activation
var renderer=new SpatialSessionRenderer(chosen,heldout?SpatialProfile.Universal with {Strength=chosen.Strength}:null);
string? nonce=heldout?File.ReadAllText(Path.Combine(run,"session-nonce")).Trim():null;
var feed=new AuthorizedEventFeed(EventAdapter.Generic,heldout?EngineFeedPolicy.PartialIsolated:EngineFeedPolicy.ObserveOnly,nonce);
using var deadline=new CancellationTokenSource(TimeSpan.FromSeconds(seconds));
var follow=feed.FollowNew(path,deadline.Token);
var observations=mode=="observe"?new Observations(Path.Combine(profileRoot,"cache"),game,captureRoute:ObservationRoute.Engine,runtime:identity):null;
var output=new short[480];var records=new List<object>();int omittedRecords=0;
var starts=new HashSet<(string,long,long)>();var stops=new HashSet<(string,long,long)>();
int positive=0,positioned=0,owned=0,ownedActive=0,unownedActive=0,lastPeak=0,leftActive=0,rightActive=0;
var routeReceipts=new List<object>();var testedRoutes=new HashSet<string>();int passedRoutes=0;bool timedOut=false;
var clock=new EventClock(feed,(input,events,now,engineOwned)=>{
    renderer.Render(input,output,events,now,engineOwned);
    observations?.Offer(renderer.Features,input,now,events,renderer.FineFeatures,engineOwned);
    var peaks=DiagnosticLab.Peaks(output);lastPeak=Math.Max(peaks.Left,peaks.Right);
    if(engineOwned){owned++;if(lastPeak>0)ownedActive++;}else if(lastPeak>0)unownedActive++;
    if(peaks.Left>0)leftActive++;if(peaks.Right>0)rightActive++;
    foreach(var e in events)
    {
        if(records.Count>=20_000){omittedRecords++;continue;}
        var id=(e.Id,e.Instance,e.Generation);
        if(e.Phase==Phase.Start)starts.Add(id);if(e.Phase==Phase.Stop)stops.Add(id);
        if(e.Level>0&&EventSpectrum.Valid(e.Spectrum)){positive++;if(e.Position!=null)positioned++;}
        var delta=e.Position is {} p&&e.Listener is {} l?p-l:(System.Numerics.Vector3?)null;
        records.Add(new {e.Id,e.Instance,e.Generation,Phase=e.Phase.ToString(),Category=e.Category.ToString(),e.Provenance,e.Level,e.Pan,e.Confidence,e.Spectrum,e.Discovery,
            RelativePosition=delta is {} v?new[]{v.X,v.Y,v.Z}:null,Units=delta.HasValue?e.Units:null,LeftPeak=peaks.Left,RightPeak=peaks.Right,EngineOwned=engineOwned,Receipt=e.Milliseconds,Render=now,UtcMilliseconds=DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()});
    }
},tailMilliseconds:EventClock.TailFor(chosen),preferEffects:heldout,reset:renderer.Discontinuity);
var ticking=clock.Run(deadline.Token);
// Independent second follower feeds the actual TLS/Java digital provider, so
// the recorder and provider cannot drain each other's event queue.
WirelessHapticServer? server=null;AuthorizedEventFeed? wireless=null;Task? wirelessFollow=null;Process? client=null;
try
{
    if(heldout)
    {
        wireless=new AuthorizedEventFeed(EventAdapter.Generic,EngineFeedPolicy.PartialIsolated,nonce);
        wirelessFollow=wireless.FollowNew(path,deadline.Token);
        server=new WirelessHapticServer(IPAddress.Loopback,0,(_,stop)=>Task.Delay(Timeout.Infinite,stop)){
            SpatialSettings=chosen,Integrated=wireless,AcquireControllerSession=_=>Task.FromResult(new WirelessHapticServer.ControllerSession(()=>Task.CompletedTask))};
        _=server.StartPrimaryAsync(_=>{},()=>true);
    }
    File.WriteAllText(Path.Combine(run,"livecheck-ready"),"ready");Console.WriteLine($"{mode}: {game.Id} / {game.Build}, {identity.AdapterFingerprint}");
    long? gameEndedAt=null;
    while(!deadline.IsCancellationRequested&&!ticking.IsCompleted)
    {
        if(File.Exists(Path.Combine(run,"game-exit")))gameEndedAt??=Environment.TickCount64;
        if(server!=null&&client==null&&File.Exists(Path.Combine(run,"provider-request")))
        {
            string route=File.ReadAllText(Path.Combine(run,"provider-request")).Trim();File.Delete(Path.Combine(run,"provider-request"));
            if(route is not("E" or "F-PRO" or "G-PRO")||!testedRoutes.Add(route))throw new InvalidDataException("Unapproved or repeated digital provider route");
            string java=Environment.GetEnvironmentVariable("HB_INTEROP_JAVA")??throw new InvalidDataException("Java host missing"),classes=Environment.GetEnvironmentVariable("HB_INTEROP_CLASSES")??throw new InvalidDataException("Java classes missing");
            var launch=new ProcessStartInfo(java){UseShellExecute=false,RedirectStandardOutput=true,RedirectStandardError=true};
            foreach(var arg in new[]{"-cp",classes,"dev.hapticbridge.mobile.WirelessInterop","spatial-live",server.BoundPort.ToString(),server.Fingerprint,server.PairingToken,route,"game"})launch.ArgumentList.Add(arg);
            client=Process.Start(launch)??throw new IOException("Java client failed to launch");
            var stdout=client.StandardOutput.ReadToEndAsync(deadline.Token);var stderr=client.StandardError.ReadToEndAsync(deadline.Token);
            await client.WaitForExitAsync(deadline.Token);
            string result=await stdout,errors=await stderr;
            if(client.ExitCode==0&&result.Contains("SPATIAL_LIVE_OK "+route+" ",StringComparison.Ordinal))passedRoutes++;
            routeReceipts.Add(new{route,Exit=client.ExitCode,Stdout=result,Stderr=errors});
            File.WriteAllText(Path.Combine(run,"provider-result-"+route+".json"),JsonSerializer.Serialize(routeReceipts.Last()));client.Dispose();client=null;
        }
        if(gameEndedAt is {} end&&Environment.TickCount64-end>Math.Max(3500,EventClock.TailFor(chosen)+1000))break;
        await Task.Delay(20,deadline.Token);
    }
}
catch(OperationCanceledException)when(deadline.IsCancellationRequested){timedOut=true;}
finally
{
    if(client!=null){if(!client.HasExited){client.Kill(true);await client.WaitForExitAsync();}client.Dispose();}
    if(server!=null)await server.DisposeAsync();
    deadline.Cancel();try{await ticking;}catch(OperationCanceledException){}try{await follow;}catch(OperationCanceledException){}
    if(wirelessFollow!=null)try{await wirelessFollow;}catch(OperationCanceledException){}
    if(observations!=null)await observations.DisposeAsync();
}
game.RequireCurrentBuild();if(Fingerprint(store.Load(game.Id))!=frozen)throw new InvalidDataException("Profile changed during game run.");
int samples=0,histories=0;string[] storedIds=[];
if(observations!=null){await using var cache=new Observations(Path.Combine(profileRoot,"cache"),game,captureRoute:ObservationRoute.Engine,runtime:identity);var s=cache.Read(out _,ObservationRoute.Engine);var h=cache.ReadHistories(128);samples=s.Count;histories=h.Length;storedIds=s.Values.Where(x=>x.Event!=null).Select(x=>x.Event!.Value.Id).Concat(h.Select(x=>x.Id)).Distinct().Order().ToArray();}
var summary=new{Mode=mode,game.Id,game.Build,Identity=identity,StoredProfile=frozen,EffectiveProfile=Fingerprint(chosen),
    GameExit=File.Exists(Path.Combine(run,"game-exit"))?File.ReadAllText(Path.Combine(run,"game-exit")).Trim():null,
    FeedSha256=File.Exists(path)?Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(path))):null,positive,positioned,Starts=starts.Count,Stops=stops.Count,Closed=starts.Intersect(stops).Count(),OrphanStops=stops.Except(starts).Count(),
    owned,ownedActive,unownedActive,leftActive,rightActive,lastPeak,FinalSilence=lastPeak==0,feed.Counts.Received,feed.Counts.Rejected,feed.Counts.Dropped,feed.SequenceGaps,feed.StaleEvents,feed.Coalesced,
    ObservationDrops=observations?.Dropped,PrunedHistories=observations?.PrunedHistories,samples,histories,storedIds,Routes=routeReceipts,passedRoutes,timedOut,omittedRecords,Records=records,
    Note="Actual stock game capture, exact identity and profile. UTC is receipt context only. Digital Java USB writer simulation, not physical hardware, full coverage or Windows automatic handoff."};
File.WriteAllText(Path.Combine(run,"livecheck.json"),JsonSerializer.Serialize(summary,new JsonSerializerOptions{WriteIndented=true}));
if(summary.GameExit!="0"||timedOut||omittedRecords!=0||positive==0||feed.Counts.Rejected!=0||feed.Counts.Dropped!=0||feed.SequenceGaps!=0||starts.Except(stops).Any()||stops.Except(starts).Any()||mode=="observe"&&(samples==0||histories==0)||heldout&&(ownedActive==0||unownedActive!=0||lastPeak!=0||passedRoutes!=3))return 1;
return 0;
static string Fingerprint(SpatialProfile? profile)=>Convert.ToHexString(SHA256.HashData(JsonSerializer.SerializeToUtf8Bytes(profile,SpatialProfile.Options)));

static void VerifyProducerLifecycle(string folder)
{
    var old=File.ReadAllLines(Path.Combine(folder,"age.jsonl"));
    if(old.Any(line=>line.Contains("\"Version\":" )||line.Contains("HapticBridgeRuntimeHealth")))throw new InvalidDataException("Expired unpublished source or stale health survived");
    var actual=File.ReadAllLines(Path.Combine(folder,"recover.jsonl"));
    var records=actual.Where(x=>x.Contains("\"Version\":" )).ToArray();
    if(records.Length!=2||!AuthorizedEventFeed.TryDecodePacket(records[0],EventAdapter.Generic,0,out var start,out long first)||
        !AuthorizedEventFeed.TryDecodePacket(records[1],EventAdapter.Generic,5,out var stop,out long second)||first!=1||second!=2||
        start.Phase!=Phase.Start||stop.Phase!=Phase.Stop||start.Instance!=stop.Instance||start.Id!=stop.Id||start.Level!=.3||
        start.Category!=Sound.Unknown||start.Spectrum is not {Length:14}||start.Spectrum[5]!=1||start.Pan!=0||
        actual.Count(x=>x.Contains("HapticBridgeRuntimeHealth"))!=1||Array.FindIndex(actual,x=>x.Contains("HapticBridgeRuntimeHealth"))<=Array.IndexOf(actual,records[0]))
        throw new InvalidDataException("Production decoder did not reproduce recovered genuine Start/Stop.");
    var basis=SpatialProfile.Universal.WithAuthorizedEventDefaults();
    var renderer=new SpatialSessionRenderer(basis with{GameId="producer-fixture",Build="producer-fixture-build",Route=ProfileRoute.Engine,Classifications=[new(start.Id,start.Provenance,Sound.Impact,true,new string('A',64),"Controlled independent measured fixture")],Graph=basis.Graph! with{PreferAuthorizedEffects=true}},SpatialProfile.Universal);
    short[] zero=new short[480],outPcm=new short[480];
    renderer.Render(zero,outPcm,[start],0,true);var peak=DiagnosticLab.Peaks(outPcm);
    if(peak.Left<=0||peak.Right<=0)throw new InvalidDataException("Recovered physical fixture did not reach both digital grips");
    renderer.Render(zero,outPcm,[stop],5,true);
    for(int i=0;i<700;i++)renderer.Render(zero,outPcm,[],10+i*5,true);
    if(outPcm.Any(x=>x!=0))throw new InvalidDataException("Recovered lifecycle left stale vibration");
    Console.WriteLine($"PASS actual producer bytes through production decoder / shared renderer: source {start.Id}, peak {peak.Left}/{peak.Right}, final zero; fixture not actual gameplay.");
}
