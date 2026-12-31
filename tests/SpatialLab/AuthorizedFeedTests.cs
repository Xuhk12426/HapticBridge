using System.Numerics;
using System.Text.Json;
using HapticBridge.Core.Spatial;

internal static class AuthorizedFeedTests
{
    private static void Require(bool value, string message)
    { if (!value) throw new Exception("Authorized event feed: " + message); }

    private sealed class OnceFeed(Emitter e) : ILiveEventFeed
    {
        private bool sent;
        public ReadOnlySpan<Emitter> Drain()
        {
            if (sent) return [];
            sent = true;
            return new[] { e };
        }
    }
    private sealed class PressureFeed : LiveEventFeed
    {
        protected override bool Decode(string text,long sequence,long observedAt,out Emitter emitter)
        {emitter=default;return false;}
        public void Push(Emitter emitter)=>Enqueue(emitter);
    }

    private static async Task Rolling(string path,SpatialProfile profile)
    {
        using var stop=new CancellationTokenSource();
        var feed=new AuthorizedEventFeed(EventAdapter.Generic);
        var follow=feed.Follow(path,stop.Token); // consumer can start first
        var publisher=new AuthorizedEventPublisher(path,EventAdapter.Generic,1024,rolling:true);
        var renderer=new SpatialEngine(profile);short[] input=new short[480],output=new short[480];
        bool resumed=false;
        try
        {
            using(var voice=publisher.CreateVoice("engine.roll",Sound.Engine))
            {
                for(int i=0;i<55;i++)
                {
                    Require(voice.Update(.4,1,pan:1),"rolling fixture callback accepted");
                    await Task.Delay(24);
                    var records=feed.Drain().ToArray();
                    renderer.Render(input,output,records,Environment.TickCount64);
                    if(records.Any(e=>e.Generation>0&&e.Phase==Phase.Start)&&DiagnosticLab.Peaks(output).Right>0)resumed=true;
                }
            }
            await publisher.DisposeAsync();
            for(int i=0;i<130;i++)
            {
                await Task.Delay(5);
                renderer.Render(input,output,feed.Drain(),Environment.TickCount64);
            }
            Require(publisher.Rollovers>=3&&!publisher.Full&&new FileInfo(path).Length<=1024,"long rolling publisher stays bounded");
            Require(feed.Reconnects>=2&&resumed&&output.All(v=>v==0),"actual rolling receiver reconnects, heartbeat resumes, stop/release clears");
            Console.WriteLine($"PASS rolling C# publisher: {publisher.Rollovers} rotations, {feed.Reconnects} reconnects, {feed.Counts.Received} events, {feed.Counts.Rejected} rejected");
        }
        finally
        {
            stop.Cancel();try{await follow;}catch(OperationCanceledException){}
            await publisher.DisposeAsync();
        }
    }

    private static async Task PrimaryHeartbeat()
    {
        string folder=Path.Combine(Path.GetTempPath(),"hb-effects-"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(folder);
        string path=Path.Combine(folder,"effects.jsonl");using var stop=new CancellationTokenSource();
        var feed=new AuthorizedEventFeed(EventAdapter.FmodStudio);var follow=feed.Follow(path,stop.Token);
        var writer=new AuthorizedEventPublisher(path,EventAdapter.FmodStudio,rolling:true);
        int supplied=-1,resets=0;bool owned=true;short[] nuisance=Enumerable.Repeat((short)12000,480).ToArray();
        var clock=new EventClock(feed,(pcm,_,_,engineOwned)=>{supplied=pcm[0];owned=engineOwned;},preferEffects:true,reset:()=>resets++);
        try
        {
            clock.Submit(nuisance,Environment.TickCount64);Require(supplied==12000&&!owned,"unavailable primary uses stereo fallback");
            using var voice=writer.CreateVoice("measured",Sound.Impact);
            Require(voice.Update(.2,1,0),"metadata observation queued");
            Require(!voice.Update(.2,1,0,ownershipMarker:true),"metadata cannot qualify measured ownership");
            await Task.Delay(100);
            Require(!feed.EffectsAlive(Environment.TickCount64),"metadata-only observation cannot grant lease");
            var spectrum=new double[14];spectrum[5]=1;
            Require(!writer.TryPublish("stale",99,Phase.Start,Sound.Impact,.2,1,0,spectrum:spectrum,ownershipMarker:true,capturedAt:Environment.TickCount64-101),
                "stale measurement cannot renew ownership");
            Require(voice.Update(.2,1,0,spectrum:spectrum,ownershipMarker:true),"atomic measured ownership and spectrum queued");
            for(int i=0;i<100&&!feed.EffectsAlive(Environment.TickCount64);i++)await Task.Delay(10);
            Require(feed.EffectsAlive(Environment.TickCount64),"actual measured stream signals primary availability");
            var rows=File.ReadAllLines(path);
            var h=Array.FindIndex(rows,l=>l.Contains("HapticBridgeEffectsAlive"));
            Require(h>=0&&h+1<rows.Length&&rows[h+1].Contains("\"Spectrum\"")&&rows[h+1].Contains("\"Phase\":\"Start\""),"measured marker and authoritative Start serialized together");
            clock.Submit(nuisance,Environment.TickCount64);Require(supplied==0&&owned&&resets==1,"healthy effects path rejects unrelated mixer PCM");
            await writer.DisposeAsync();await Task.Delay(800);
            clock.Submit(nuisance,Environment.TickCount64);Require(supplied==12000&&!owned&&resets==2,"stalled exporter returns to fallback and clears old state");
            Console.WriteLine("PASS measured primary effects heartbeat: metadata rejected, spectral Start paired, mixer rejected while healthy, fallback on expiry");
        }
        finally{stop.Cancel();try{await follow;}catch(OperationCanceledException){}await writer.DisposeAsync();Directory.Delete(folder,true);}
    }

    private static async Task FreshLaunch()
    {
        var root=Directory.CreateTempSubdirectory("hb-fresh-launch-");
        using var stop=new CancellationTokenSource();
        var path=Path.Combine(root.FullName,"fresh.jsonl");
        var first=new AuthorizedEventFeed(EventAdapter.Generic);
        var follow=first.FollowNew(path,stop.Token);
        try
        {
            // The publisher wins the scheduling race before the follower's
            // first asynchronous open, exactly as a fast game can on launch.
            string row=JsonSerializer.Serialize(new EventPacket(1,EventAdapter.Generic,1,"early.impact",1,Phase.Start,
                Sound.Impact,.6,1,-1),SpatialProfile.Options);
            File.WriteAllText(path,row+"\n");
            for(int i=0;i<100&&first.Counts.Received==0;i++)await Task.Delay(10);
            Require(first.Counts.Received==1&&first.Drain().ToArray() is [{Id:"early.impact"}],"new generated log retains first physical event");
            var existing=new AuthorizedEventFeed(EventAdapter.Generic);
            try{_ = existing.FollowNew(path,stop.Token);throw new Exception("fresh API accepted existing log");}catch(IOException){}
            var old=existing.Follow(path,stop.Token);
            try{
                await Task.Delay(120);
                Require(existing.Counts.Received==0,"ordinary attachment cannot replay old haptics");
                string next=JsonSerializer.Serialize(new EventPacket(1,EventAdapter.Generic,2,"later.impact",2,Phase.Start,
                    Sound.Impact,.5,1,1),SpatialProfile.Options);
                File.AppendAllText(path,next+"\n");
                for(int i=0;i<100&&existing.Counts.Received==0;i++)await Task.Delay(10);
                Require(existing.Drain().ToArray() is [{Id:"later.impact"}],"ordinary attachment follows only new events");
            }finally{stop.Cancel();try{await old;}catch(OperationCanceledException){}}
        }
        finally{stop.Cancel();try{await follow;}catch(OperationCanceledException){}root.Delete(true);}
        Console.WriteLine("PASS fresh launch reader retains initial cue; old log attachment cannot replay historical audio");
    }

    public static async Task Run()
    {
        await FeedLifecycleOrderingTests.Run();
        await FreshLaunch();
        await PartialRuntimeOwnershipTests.Run();
        await FeedGenerationEvidenceTests.Run();
        await PrimaryHeartbeat();
        var packet = new EventPacket(1, EventAdapter.FmodStudio, 1, "vehicle.engine", 7, Phase.Start,
            Sound.Engine, .4, 1, Source: [2,0,0], Listener: [0,0,0], ListenerRight: [1,0,0]);
        string Json(EventPacket p) => JsonSerializer.Serialize(p, SpatialProfile.Options);
        Require(AuthorizedEventFeed.TryDecodePacket(Json(packet), EventAdapter.FmodStudio, 10, out var e, out var seq) &&
            e.Pan == 1 && e.Milliseconds == 10 && seq == 1 && e.Position == new System.Numerics.Vector3(2,0,0) && e.Listener == System.Numerics.Vector3.Zero && e.Units=="engine-unit" && e.Provenance == "AuthorizedFeed.FmodStudio",
            "normalize actual positions and retain bounded transient engine coordinates for opt-in relative history");
        foreach (var bad in new[] { packet with { Adapter = EventAdapter.Wwise }, packet with { Version = 2 },
            packet with { Instance = -1 }, packet with { Pan = .5 }, packet with { ListenerRight = [0,0,0] },
            packet with { Id = "../bad" }, packet with { Level = 2 }, packet with { Sequence = 0 } })
            Require(!AuthorizedEventFeed.TryDecodePacket(Json(bad), EventAdapter.FmodStudio, 10, out _, out _), "reject malformed/incorrect source");
        Require(!AuthorizedEventFeed.TryDecodePacket(Json(packet).Replace("\"Version\":1", "\"Version\":1,\"Version\":1"),
            EventAdapter.FmodStudio, 0, out _, out _), "duplicate member rejection");
        Require(!AuthorizedEventFeed.TryDecodePacket(new string('x', 2049), EventAdapter.FmodStudio, 0, out _, out _), "oversized record");

        // V2 wire format carries the measured spectrum of the isolated effect,
        // not a classification of the mixed game audio.
        var lowPower = new double[EventSpectrum.Count]; lowPower[0]=1;
        var highPower = new double[EventSpectrum.Count]; highPower[^1]=1;
        var sp=packet with { Version=2, Category=Sound.Impact, Id="effect.test", Level=.04, Spectrum=lowPower };
        Require(AuthorizedEventFeed.TryDecodePacket(Json(sp),EventAdapter.FmodStudio,0,out var lowEv,out _) && lowEv.Spectrum![0]==1,"spectral packet accepted");
        foreach (var bad in new[]{sp with {Version=1},sp with {Spectrum=[1]},sp with {Spectrum=new double[14]},sp with {Phase=Phase.Stop}})
            Require(!AuthorizedEventFeed.TryDecodePacket(Json(bad),EventAdapter.FmodStudio,0,out _,out _),"reject invalid spectral packet");
        var baseProfile=SpatialProfile.Universal.WithAuthorizedEventDefaults();
        var primary=baseProfile with {Graph=baseProfile.Graph! with {StereoFallback=false}};
        (double rms,double other,int crossings) Measure(Emitter ev, bool nuisance, bool simultaneous=false, int secondSide=1)
        {
            var engine=new SpatialEngine(primary);short[] i=new short[480],o=new short[480];double power=0,other=0;int crossings=0;short previous=0;
            for(int block=0;block<200;block++)
            {
                if(nuisance)for(int n=0;n<240;n++)i[2*n]=i[2*n+1]=(short)(18000*Math.Sin(Math.Tau*700*(block*240+n)/48000));
                var e=ev with {Milliseconds=block*5,Phase=block==0?Phase.Start:Phase.Update};
                engine.Render(i,o,simultaneous?[e,e with {Instance=e.Instance+1,Pan=secondSide}]:[e],block*5);
                if(block<40)continue;
                for(int n=0;n<240;n++) {short x=o[2*n+1];power+=(double)x*x;other+=(double)o[2*n]*o[2*n];if(previous<0&&x>=0)crossings++;previous=x;}
            }
            return(Math.Sqrt(power/(160*240)),Math.Sqrt(other/(160*240)),crossings);
        }
        foreach(var category in new[]{Sound.Impact,Sound.Engine,Sound.Bright,Sound.Dig})
        {
            var unknown=Measure(lowEv with {Category=category,Pan=null,Confidence=.25},false);
            var weakPosition=Measure(lowEv with {Category=category,Pan=1,Confidence=.1},false);
            var knownCenter=Measure(lowEv with {Category=category,Pan=0,Confidence=1},false);
            Require(unknown.rms>10&&unknown.rms==unknown.other&&unknown==knownCenter&&weakPosition==knownCenter,
                "authorized physical event retains centered strength when position unavailable: "+category);
        }
        foreach(var category in new[]{Sound.Dialogue,Sound.Music,Sound.Ambient,Sound.Unknown})
        {
            var skipped=Measure(lowEv with {Category=category,Pan=null,Confidence=.25},false);
            Require(skipped.rms==0&&skipped.other==0,"nuisance cannot become physical just because position is unknown: "+category);
        }
        Console.WriteLine("PASS exact authorized categories, unknown/low-confidence centered output, nuisance silence");
        var low=Measure(lowEv,false);var high=Measure(lowEv with {Spectrum=highPower},false);
        var primaryOffDetail=primary with {Graph=primary.Graph! with {HighDetail=false}};
        var enabledRenderer=new SpatialEngine(primary);var disabledRenderer=new SpatialEngine(primaryOffDetail);
        short[] primarySilence=new short[480],withDetail=new short[480],withoutDetail=new short[480];
        for(int i=0;i<20;i++)
        {
            var sample=lowEv with {Spectrum=highPower,Milliseconds=i*5,Phase=i==0?Phase.Start:Phase.Update};
            enabledRenderer.Render(primarySilence,withDetail,[sample],i*5);
            disabledRenderer.Render(primarySilence,withoutDetail,[sample],i*5);
            Require(withDetail.SequenceEqual(withoutDetail),"stereo detail preference cannot accidentally remove real engine spectrum");
        }
        var nuisance=Measure(lowEv with {Spectrum=highPower},true);
        Require(low.rms>100&&Math.Abs(low.rms/high.rms-1)<.03&&high.other==0&&low.other==0,"equal isolated spectral power preserves intensity and side");
        Require(low.crossings is >=27 and <=29 && high.crossings is >=175 and <=177,"measured spectral extremes map to distinct 35/220 Hz carriers");
        Require(high==nuisance,"effects-only path ignores unrelated captured audio exactly");
        var broad=Measure(lowEv with {Spectrum=Enumerable.Repeat(1d/EventSpectrum.Count,EventSpectrum.Count).ToArray()},false);
        Require(Math.Abs(broad.rms/low.rms-1)<.03&&broad.other==0,"full-spectrum power does not amplify average level simply because more bands are active");
        var combinedSpectrum=Measure(lowEv,false,true);var opposing=Measure(lowEv,false,true,-1);
        Require(Math.Abs(combinedSpectrum.rms/low.rms-Math.Sqrt(2))<.03&&combinedSpectrum.other==0,"same-route independent emitters combine in power rather than coherent amplification");
        Require(Math.Abs(opposing.rms/low.rms-1)<.03&&Math.Abs(opposing.other/low.rms-1)<.03,"opposing simultaneous sources retain independent grips");
        // The optimized phase recurrence must agree with the independent
        // per-sample sine and exact default attack envelope, without changing
        // waveform amplitude, frequency, phase or the controller side.
        var exact=new SpatialEngine(primary);short[] exactOut=new short[480],zeroInput=new short[480];double amp=0,phase=0;
        int maxError=0;
        for(int block=0;block<200;block++)
        {
            exact.Render(zeroInput,exactOut,[lowEv with {Phase=block==0?Phase.Start:Phase.Update,Milliseconds=block*5}],block*5);
            for(int n=0;n<240;n++)
            {
                amp+=(.2-amp)/48;short reference=(short)(Math.Sin(phase)*primary.Strength*16000*amp);
                maxError=Math.Max(maxError,Math.Abs(reference-exactOut[2*n+1]));phase=(phase+Math.Tau*35/48000)%Math.Tau;
            }
        }
        Require(maxError<=1,"optimized carrier equals independent per-sample sine within one PCM count");
        Console.WriteLine($"PASS primary isolated spectral events: 35/220 Hz, RMS {low.rms:F2}/{high.rms:F2}, zero opposite grip, unrelated audio invariant; broadband RMS {broad.rms:F2}, direct sine max error {maxError} PCM");

        var profile = SpatialProfile.Universal.WithAuthorizedEventDefaults();
        // A burst of motion updates cannot crowd out the queued Start.
        var pressure=new PressureFeed();
        pressure.Push(e);
        for(int i=1;i<=200;i++)pressure.Push(e with {Phase=Phase.Update,Milliseconds=i+10,Pan=i/100d-1});
        pressure.Push(e with {Instance=8,Pan=-1,Milliseconds=211});
        var batch=pressure.Drain().ToArray();
        Require(batch is [{Phase:Phase.Start,Instance:7,Pan:1},{Phase:Phase.Start,Instance:8,Pan:-1}] &&
            pressure.Coalesced==200 && pressure.Counts.Dropped==0,"coalesce motion without orphaned starts");
        var burstEngine=new SpatialEngine(profile);
        short[] silent=new short[480], burstOut=new short[480];
        burstEngine.Render(silent,burstOut,batch,211);
        Require(DiagnosticLab.Peaks(burstOut) is {Left:>0,Right:>0},"two coalesced voices render independently");
        // Real Celeste FMOD trace: a positive jump Start, tiny tail and Stop
        // were read together. Old coalescing replaced the peak with zero,
        // and the renderer applied Stop before emitting a single sample.
        var transient = new PressureFeed();
        var jump = e with {Id="player.jump",Instance=17,Category=Sound.Impact,Pan=-1,Level=.2175,Milliseconds=100};
        transient.Push(jump);
        transient.Push(jump with {Phase=Phase.Update,Level=.0075,Milliseconds=102});
        transient.Push(jump with {Phase=Phase.Update,Level=0,Milliseconds=104});
        // The independent cue genuinely starts before the first terminal.
        // A Start following that terminal is sequential, covered separately.
        transient.Push(jump with {Instance=18,Pan=1,Milliseconds=104});
        transient.Push(jump with {Phase=Phase.Stop,Level=0,Milliseconds=104});
        var shortEngine=new SpatialEngine(profile);
        var firstBlock=transient.Drain().ToArray();
        Require(firstBlock is [{Instance:17,Phase:Phase.Start,Level:.2175,Milliseconds:100},{Instance:18,Phase:Phase.Start}],"preserve measured transient peak and independent voice");
        shortEngine.Render(silent,burstOut,firstBlock,104);
        Require(DiagnosticLab.Peaks(burstOut) is {Left:>0,Right:>0},"short coalesced game impact reaches both channels");
        var secondBlock=transient.Drain().ToArray();
        Require(secondBlock is [{Instance:17,Phase:Phase.Stop}],"defer matching transient Stop for one block only");
        shortEngine.Render(silent,burstOut,secondBlock,109);
        for(int i=0;i<700;i++)shortEngine.Render(silent,burstOut,[],114+i*5);
        Require(burstOut.All(x=>x==0),"queued transient still obeys stop/expiry");
        Console.WriteLine("PASS coalesced real-game transient preserves measured peak, immediate next-block Stop and concurrent cue");
        // Pressure preserves the Stop of an already rendered event. Unrelated
        // orphan updates may be discarded but must never start new effects.
        for(int i=10;i<74;i++)pressure.Push(e with {Instance=i,Phase=Phase.Update});
        pressure.Push(e with {Instance=7,Phase=Phase.Stop,Milliseconds=216,Level=0});
        var drainedA=pressure.Drain().ToArray();var drainedB=pressure.Drain().ToArray();
        Require(drainedA.Length==32 && drainedB.Length==32 && drainedB.Any(x=>x.Instance==7&&x.Phase==Phase.Stop)
            && pressure.Counts.Dropped==1,"stop prioritized at hard queue bound");
        // More than the old 16 active emitter slots; multiple independent voices
        // must not silently lose the later right-side source.
        var crowd=new SpatialEngine(profile);
        var simultaneous=Enumerable.Range(10,32).Select(i=>e with {Instance=i,Pan=i==41?1:-1,Level=.02,Milliseconds=0}).ToArray();
        crowd.Render(silent,burstOut,simultaneous,0);
        Require(DiagnosticLab.Peaks(burstOut).Right>0,"32 concurrently active sources");
        var invalid=new SpatialEngine(profile);
        invalid.Render(silent,burstOut,[e with {Instance=0,Milliseconds=0}],0);
        Require(burstOut.All(x=>x==0),"invalid direct emitter cannot start an effect");

        var engine = new SpatialEngine(profile);
        short[] input = new short[480], output = new short[480];
        engine.Render(input, output, [e with { Phase = Phase.Update }], 10);
        Require(output.All(v => v == 0), "orphan update must not start effect");
        engine.Render(input, output, [e], 10);
        var directional = DiagnosticLab.Peaks(output);
        Require(directional.Right > 0 && directional.Right > directional.Left * 5, "normalized game event goes through production graph");
        for (int i = 0; i < 120; i++) engine.Render(input, output, [], 15+i*5);
        Require(DiagnosticLab.Peaks(output).Right == 0, "stale instance expires");
        engine = new(profile);
        engine.Render(input, output, [e with { Category = Sound.Dialogue }], 10);
        Require(output.All(v => v == 0), "dialogue metadata does not create haptics");
        engine.Render(input, output, [e with { Category = Sound.Unknown }], 10);
        Require(output.All(v => v == 0), "unknown metadata does not create haptics");

        // Silent capture must keep ticking until the longest authorized route
        // release has elapsed, not stop abruptly after a fixed 350 ms.
        var tailProfile = SpatialProfile.Universal with { Graph = new([new(SourceBand.Event, Sound.Impact, 0, ReleaseMs:250, EventId:"cue")]) };
        var tailEngine = new SpatialEngine(tailProfile);
        var once = new OnceFeed(new Emitter("cue", 1, Phase.Start, 0, Sound.Impact, 1, 1, .4, "fixture"));
        int count = 0, peakAt500 = 0, final = 0;
        var clock = new EventClock(once, (pcm, events, now) =>
        {
            count++; tailEngine.Render(pcm, output, events, now);
            final = DiagnosticLab.Peaks(output).Right;
            if (now == 500) peakAt500 = final;
        }, EventClock.TailFor(tailProfile));
        for (int now = 0; now <= 3250; now += 5) clock.Tick(now);
        Require(peakAt500 > 0 && final == 0 && count > 100, "long release tail reaches silence without truncation");
        using (var queue = new PcmFrameQueue(2))
        {
            Array.Fill(input,(short)1); queue.TryWrite(input);
            Array.Fill(input,(short)2); queue.TryWrite(input);
            Array.Fill(input,(short)3); queue.TryWrite(input);
            Require(queue.TryRead(out var first) && first![0] == 2, "bounded pooled PCM drops oldest only");
            PcmFrameQueue.Release(first!);
            Require(queue.TryRead(out var last) && last![479] == 3, "pooled PCM copies capture and preserves order");
            PcmFrameQueue.Release(last!);
            Require(!queue.TryRead(out _), "pooled queue empty after release");
        }
        Array.Clear(input);
        var root = Directory.CreateTempSubdirectory("hb-authorized-feed-");
        try
        {
            string path = Path.Combine(root.FullName, "sdk-events.jsonl");
            await using (var publisher = new AuthorizedEventPublisher(path, EventAdapter.Wwise))
            {
                try { await using var other = new AuthorizedEventPublisher(path, EventAdapter.Generic); throw new Exception("existing log overwritten"); }
                catch (IOException) { }
                Require(!publisher.TryPublish("invalid", 2, Phase.Start, Sound.Impact, 1, 1,
                    source: new(float.NaN,0,0), listener: Vector3.Zero, listenerRight: Vector3.UnitX),
                    "invalid vector is rejected without faulting queue");
                using var stop = new CancellationTokenSource();
                var feed = new AuthorizedEventFeed(EventAdapter.Wwise);
                Task follow = feed.Follow(path, stop.Token);
                await Task.Delay(100);
                Require(publisher.TryPublish("footstep", 12, Phase.Start, Sound.Impact, .4, 1,
                    source: new(-2,0,0), listener: Vector3.Zero, listenerRight: Vector3.UnitX), "queue developer callback");
                Emitter[] drained = [];
                for (int i = 0; i < 100 && drained.Length == 0; i++)
                { await Task.Delay(10); drained = feed.Drain().ToArray(); }
                Require(drained is [{ Id: "footstep", Pan: -1 }], "actual publisher and consumer through bounded tail");
                var renderer = new SpatialEngine(profile);
                renderer.Render(input, output, drained, Environment.TickCount64);
                Require(DiagnosticLab.Peaks(output) is { Left: > 0, Right: 0 }, "production render from exporter");
                Require(publisher.TryPublish("footstep", 12, Phase.Stop, Sound.Impact, 0, 1, 0), "queue stop");
                await Task.Delay(40);
                stop.Cancel();
                try { await follow; } catch (OperationCanceledException) { }
                Require(feed.Counts.Received >= 1 && publisher.Dropped == 1, "bounded status counters");
            }
            string bounded = Path.Combine(root.FullName, "bounded.jsonl");
            var limited = new AuthorizedEventPublisher(bounded, EventAdapter.Generic, 1024);
            for (int i = 1; i <= 64; i++) limited.TryPublish("test", i, Phase.Start, Sound.Impact, .4, 1, 0);
            await limited.DisposeAsync();
            Require(new FileInfo(bounded).Length <= 1024 && limited.Full && limited.Dropped > 0, "publisher file quota");
            await Rolling(Path.Combine(root.FullName,"rolling.jsonl"),profile);
            // File contents are controlled exporter records, not evidence that a
            // commercial game provided them. The generic host does not install a hook.
            Require(File.ReadAllLines(path).Length == 2, "publisher drains queued messages");
            var samples = new Observations(Path.Combine(root.FullName, "cache"), new Game("fixture", "Fixture", null, "1"));
            var features = new Feature[4];
            long now = Environment.TickCount64;
            samples.Offer(features, input, now, [e with { Id = "engine.a", Milliseconds = now }]);
            samples.Offer(features, input, now+1001, [e with { Id = "engine.b", Milliseconds = now+1001 }]);
            await samples.DisposeAsync();
            Require(samples.Read().Count == 2, "separate event IDs do not collide in observation signatures");
        }
        finally { root.Delete(true); }
        Console.WriteLine("PASS authorized JSONL publisher/consumer, coordinates, lifecycle, bounds, privacy and production rendering (SDK fixture only)");
    }
}
