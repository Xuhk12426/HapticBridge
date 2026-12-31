using System.Diagnostics;
using System.Text.Json;
using HapticBridge.Core.Spatial;

// Attach before an explicitly authorized producer starts. Actual file follower,
// event-clock scheduler and production renderer; no vendor/game mock.
internal static class AuthorizedGameLive
{
    internal static bool ResearchCollectorAcceptance(int rejected,int dropped,long gaps,long stale,int observationDrops,bool finalSilence,int instances,int spectral,
        int nonzero,int heartbeatBlocks,int ownedNonzero)=>rejected==0&&dropped==0&&gaps==0&&stale==0&&observationDrops==0&&finalSilence&&instances>0&&spectral>0&&
        nonzero==0&&heartbeatBlocks==0&&ownedNonzero==0;
    public static async Task Run(string path, EventAdapter adapter, int seconds, string report, bool primary=false, Game? game=null, string? profileRoot=null, SpatialProfile? profile=null,RuntimeSourceIdentity? runtime=null,bool discoveryOnly=false,string? researchCollectorReceipt=null,OpenAL123ResearchScope? legacyResearch=null)
    {
        if(seconds<1||seconds>(legacyResearch!=null?300:120))throw new ArgumentOutOfRangeException(nameof(seconds));
        DateTimeOffset? settlementDeadline=null;
        TimeSpan settlementBudget=TimeSpan.Zero;
        Stopwatch? settlementElapsed=null;
        if(legacyResearch!=null)
        {
            if(!discoveryOnly||primary||profile!=null||researchCollectorReceipt==null||game==null||runtime==null)throw new InvalidDataException("Legacy research scope may only collect fresh ObserveOnly histories");
            if(profileRoot==null)throw new InvalidDataException("Legacy research profile root missing");
            legacyResearch.RequireBeforeLaunch(game,runtime,path);legacyResearch.RequireOutputPaths(profileRoot,report,researchCollectorReceipt);
            settlementElapsed=Stopwatch.StartNew();
            settlementDeadline=legacyResearch.CollectorSettlementDeadline(seconds);
            settlementBudget=settlementDeadline.Value-DateTimeOffset.UtcNow;
            if(settlementBudget>TimeSpan.FromSeconds(seconds+60))settlementBudget=TimeSpan.FromSeconds(seconds+60);
        }
        if(researchCollectorReceipt!=null)
        {
            if(!discoveryOnly||adapter!=EventAdapter.OpenAL||runtime==null||game==null||profileRoot==null||
                File.Exists(researchCollectorReceipt)||Directory.Exists(Path.Combine(profileRoot,"cache"))&&Directory.EnumerateFileSystemEntries(Path.Combine(profileRoot,"cache")).Any())
                throw new InvalidDataException("Collector proof requires fresh scoped OpenAL observation-only capture");
            // The outer retention watcher can purge concurrently with marker publication.
            // Revalidate the exact fresh launch grant both sides of durable CreateNew;
            // a revoked/expired scope cannot recreate a model-ready marker after purge.
            ResearchCollectorReceipt.CreateResearchRootMarker(profileRoot,game,runtime,
                legacyResearch==null?null:()=>legacyResearch.RequireBeforeLaunch(game,runtime,path));
        }
        // Start an independent monotonic timer from the remaining absolute
        // trusted time. UTC rollback cannot extend it; UTC forward jumps are
        // also rejected inside the settlement watcher.
        var remaining=settlementDeadline is {} deadline?deadline-DateTimeOffset.UtcNow:TimeSpan.FromSeconds(seconds);
        if(settlementElapsed!=null&&settlementBudget-settlementElapsed.Elapsed<remaining)remaining=settlementBudget-settlementElapsed.Elapsed;
        if(remaining<=TimeSpan.Zero)throw new InvalidDataException("Legacy observation collector settlement expired before arm");
        using var stop = new CancellationTokenSource(remaining);
        var feed = researchCollectorReceipt!=null?new AuthorizedEventFeed(adapter,EngineFeedPolicy.ObserveOnly):new AuthorizedEventFeed(adapter);
        var follow = File.Exists(path) ? feed.Follow(path, stop.Token) : feed.FollowNew(path, stop.Token);
        var chosen=profile??SpatialProfile.Universal.WithAuthorizedEventDefaults();
        if(primary&&chosen.Graph is {} graph)chosen=chosen with {Graph=graph with {PreferAuthorizedEffects=true,StereoFallback=true}};
        var renderer = new SpatialSessionRenderer(chosen,primary?SpatialProfile.Universal with {Strength=chosen.Strength}:null);
        await using var observations = game!=null && profileRoot!=null ? (legacyResearch==null?new Observations(Path.Combine(profileRoot,"cache"),game,captureRoute:ObservationRoute.Engine,runtime:runtime):new Observations(Path.Combine(profileRoot,"cache"),game,runtime!,legacyResearch)) : null;
        short[] output = new short[480];
        var active = new Dictionary<(string Id,long Instance,long Generation,string Provenance), Emitter>();
        var seen = new HashSet<(string Id,long Instance,long Generation,string Provenance)>();
        var records = new List<object>();
        int nonzero = 0, leftDominant = 0, rightDominant = 0, concurrent = 0, starts = 0, updates = 0, stops = 0;
        int blocks = 0, finalPeak = 0, spectral=0, heartbeatBlocks=0,ownedNonzero=0,unownedNonzero=0,unownedRecords=0;
        var clock = new EventClock(feed, (input, events, now,engineOwned) =>
        {
            if(engineOwned)heartbeatBlocks++;else unownedRecords+=events.Length;
            foreach (var e in events)
            {
                if(e.Spectrum!=null)spectral++;
                var key=(e.Id,e.Instance,e.Generation,e.Provenance);
                if(e.Phase == Phase.Start) { starts++; seen.Add(key); active[key]=e; }
                else if(e.Phase == Phase.Update) { updates++; if(active.ContainsKey(key))active[key]=e; }
                else { stops++; active.Remove(key); }
            }
            foreach(var key in active.Where(v => now - v.Value.Milliseconds > 100).Select(v=>v.Key).ToArray())active.Remove(key);
            concurrent=Math.Max(concurrent, active.Count);
            renderer.Render(input, output, events, now,engineOwned);
            observations?.Offer(renderer.Features,input,now,events,renderer.FineFeatures,engineOwned);
            var peaks=DiagnosticLab.Peaks(output);
            finalPeak=Math.Max(peaks.Left,peaks.Right);
            if(finalPeak>0){nonzero++;if(engineOwned)ownedNonzero++;else unownedNonzero++;}
            if(peaks.Left>peaks.Right)leftDominant++;
            if(peaks.Right>peaks.Left)rightDominant++;
            blocks++;
            foreach (var e in events)
                if(records.Count<20000){
                    var delta=e.Position is {} p&&e.Listener is {} l?p-l:(System.Numerics.Vector3?)null;
                    records.Add(new {e.Id,e.Instance,e.Generation,Phase=e.Phase.ToString(),Category=e.Category.ToString(),e.Provenance,e.Level,e.Pan,e.Confidence,e.Spectrum,e.Discovery,
                        RelativePosition=delta is {} v?new[]{v.X,v.Y,v.Z}:null,Units=delta.HasValue?e.Units:null,LeftPeak=peaks.Left,RightPeak=peaks.Right,Live=active.Count,EngineOwned=engineOwned,Receipt=e.Milliseconds,Render=now});
                }
        }, preferEffects: primary, reset: renderer.Discontinuity);
        // ObserveOnly may continue through the bounded host settlement
        // grace, never through a raw capture extension. A timed-out watcher
        // cannot be rescued by a receipt appearing after cancellation.
        var exitWatch=legacyResearch==null?null:ResearchCollectorSettlement.Await(
            settlementDeadline!.Value,stop,legacyResearch.RequireLiveGrant,
            ()=>legacyResearch.SettledNormalExitCount(allowPublishing:true),()=>feed.Counts.Received);
        Console.WriteLine("Authorized game follower ready");
        int? settledCount=null;
        try
        {
            await clock.Run(stop.Token);
            if(exitWatch!=null)settledCount=await exitWatch;
        }
        finally
        {
            stop.Cancel();
            try { await follow; } catch (OperationCanceledException) { }
        }
        if(legacyResearch!=null&&(settledCount!=feed.Counts.Received||legacyResearch.SettledNormalExitCount()!=settledCount))
            throw new InvalidDataException("Legacy collector did not consume the settled actual normal-exit feed within trusted deadline");
        // Verify that the last game event cannot hold an actuator indefinitely.
        var zero=new short[480];
        for(int i=0;i<700;i++) renderer.Render(zero,output,[],Environment.TickCount64+i*5,primary);
        bool finalSilence=output.All(x=>x==0);
        var result=new { Adapter=adapter.ToString(),ProfileFingerprint=profile==null?null:ProfileStore.Fingerprint(profile),
            CollectingEngineObservations=observations!=null,RuntimeAdapter=runtime,DiscoveryOnly=discoveryOnly,DistinctInstances=seen.Count,Starts=starts,Updates=updates,Stops=stops,
            Concurrent=concurrent,Primary=primary,SpectralRecords=spectral,HeartbeatBlocks=heartbeatBlocks,EngineOwnedNonzeroBlocks=ownedNonzero,UnownedNonzeroBlocks=unownedNonzero,UnownedSourceRecords=unownedRecords,RenderedBlocks=blocks,NonzeroBlocks=nonzero,LeftDominant=leftDominant,RightDominant=rightDominant,
            FinalSilence=finalSilence,LastLivePeak=finalPeak,feed.Counts.Received,feed.Counts.Rejected,feed.Counts.Dropped,feed.SequenceGaps,
            feed.StaleEvents,Records=records };
        if(legacyResearch==null)File.WriteAllText(report,JsonSerializer.Serialize(result,new JsonSerializerOptions{WriteIndented=true}));
        else ResearchCollectorReceipt.WritePrivateChecked(report,JsonSerializer.SerializeToUtf8Bytes(result,new JsonSerializerOptions{WriteIndented=true}),()=>legacyResearch.RequireCurrent(game!,runtime!,path));
        if(researchCollectorReceipt!=null)
        {
            if(observations==null||!ResearchCollectorAcceptance(feed.Counts.Rejected,feed.Counts.Dropped,feed.SequenceGaps,feed.StaleEvents,
                observations.Dropped,finalSilence,seen.Count,spectral,nonzero,heartbeatBlocks,ownedNonzero))
                throw new InvalidDataException("Lossy observer cannot issue a research collector join receipt");
            await observations.DisposeAsync();
            if(observations.Dropped!=0)throw new InvalidDataException("Observation settlement lost data");
            if(legacyResearch!=null&&legacyResearch.SettledNormalExitCount()!=feed.Counts.Received)
                throw new InvalidDataException("Legacy collector did not consume the settled actual normal-exit feed");
            await ResearchCollectorReceipt.Create(game!,runtime!,path,profileRoot!,researchCollectorReceipt,feed.Counts.Received,legacyResearch);
        }
        Console.WriteLine($"{adapter} live: {seen.Count} instances, {nonzero} nonzero blocks, concurrency {concurrent}, final silence={finalSilence}");
        if(seen.Count==0||(discoveryOnly?nonzero!=0||spectral==0:nonzero==0)||!finalSilence||feed.Counts.Rejected!=0 || primary&&(spectral==0||heartbeatBlocks==0||ownedNonzero==0||unownedNonzero!=0))throw new InvalidDataException("Live gameplay acquisition/renderer acceptance failed");
    }
}
