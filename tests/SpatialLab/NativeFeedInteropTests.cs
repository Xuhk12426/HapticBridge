using HapticBridge.Core.Spatial;
using System.Diagnostics;

// Replays records emitted by the independent C++ writer through the actual
// decoder and spatial renderer. This is native producer interoperability,
// not an FMOD or Wwise SDK test.
internal static class NativeFeedInteropTests
{
    private static void Require(bool condition,string reason)
    { if(!condition) throw new InvalidDataException("Native exporter: "+reason); }
    public static void RunSnapshotHealth(string directory)
    {
        string heartbeat="{\"HapticBridgeEffectsAlive\":1}";
        var metadata=File.ReadAllLines(Path.Combine(directory,"metadata.jsonl"));
        Require(!metadata.Contains(heartbeat)&&!metadata.Any(l=>l.Contains("\"Version\"")),
            "unmeasured metadata never claims primary ownership");
        var measured=File.ReadAllLines(Path.Combine(directory,"measured.jsonl"));
        var records=measured.Where(l=>l.Contains("\"Version\"")).ToArray();
        Require(records.Length==3&&measured.Count(l=>l==heartbeat)==1&&
            Array.IndexOf(measured,heartbeat)<Array.IndexOf(measured,records[0]),"measured first heartbeat before actual Start; no invalid renewal");
        var events=new Emitter[3];
        for(int i=0;i<3;i++)Require(AuthorizedEventFeed.TryDecodePacket(records[i],EventAdapter.OpenAL,i*5,out events[i],out _),"native source health wire");
        Require(events[0].Level>0&&events[0].Spectrum!=null&&events[0].Phase==Phase.Start&&
            events[1].Level==0&&events[1].Spectrum==null&&events[2].Phase==Phase.Stop,
            "measured silence update and invalid source retirement");
        var renderer=new SpatialSessionRenderer(SpatialProfile.Universal.WithAuthorizedEventDefaults(),SpatialProfile.Universal);
        short[] original=new short[480],output=new short[480];
        renderer.Render(original,output,[events[0]],0,true);
        Require(DiagnosticLab.Peaks(output) is {Left:0,Right:>0},"actual positive source renders right only");
        renderer.Render(original,output,[events[1]],5,true);
        renderer.Render(original,output,[events[2]],10,true);
        for(int i=0;i<700;i++)renderer.Render(original,output,[],15+i*5,true);
        Require(output.All(x=>x==0),"silent/invalid source leaves no vibration");
        Console.WriteLine("PASS native snapshot health trace through production decoder, ownership and renderer");
    }
    public static void RunOpenAL(string directory)
    {
        var lines=File.ReadAllLines(Path.Combine(directory,"OpenAL.jsonl"));
        Require(lines.Length==7,"actual OpenAL record count");
        var engine=new SpatialEngine(SpatialProfile.Universal.WithAuthorizedEventDefaults());
        short[] zero=new short[480],output=new short[480];
        double?[] directions=[-1,1,-1,null,1,null,null];
        Phase[] phases=[Phase.Start,Phase.Update,Phase.Update,Phase.Stop,Phase.Start,Phase.Update,Phase.Stop];
        long first=0, resumed=0;
        for(int i=0;i<lines.Length;i++)
        {
            long now=i*20+10;
            Require(AuthorizedEventFeed.TryDecodePacket(lines[i],EventAdapter.OpenAL,now,out var e,out long seq)&&seq==i+1,
                "production decode of OpenAL SDK record");
            Require(e.Pan==directions[i]&&(e.Phase==phases[i] || phases[i]==Phase.Update&&e.Phase==Phase.Start),"actual runtime lifecycle/direction");
            if(i==0)first=e.Instance;
            if(i<4)Require(e.Instance==first,"stable first playback identity");
            if(i==4){resumed=e.Instance;Require(resumed!=first,"new playback identity after pause");}
            if(i>4)Require(e.Instance==resumed,"stable resumed identity");
            if(i==5)Require(e.Confidence<=.25,"nonspatial source low confidence");
            engine.Render(zero,output,[e],now);
            var peaks=DiagnosticLab.Peaks(output);
            if(i==0)Require(peaks.Left>0&&peaks.Right==0,"left actual metadata render");
            if(i==1)Require(peaks.Right>peaks.Left,"movement actual metadata render");
            if(i==2)Require(peaks.Left>peaks.Right,"listener rotation actual metadata render");
        }
        for(int i=0;i<150;i++)engine.Render(zero,output,[],200+i*5);
        Require(output.All(x=>x==0),"actual stop leaves no persistent haptic");
        Console.WriteLine("PASS OpenAL SDK-generated events through production decoder and renderer; controlled null driver only");
    }
    public static void RunLegacySpectrum(string path)
    {
        var lines=File.ReadAllLines(path);Require(lines.Contains("{\"HapticBridgeEffectsAlive\":1}"),"portable managed heartbeat");
        var records=lines.Where(l=>l.Contains("\"Version\"")).ToArray();Require(records.Length==2,"portable legacy exporter records");
        var p=SpatialProfile.Universal.WithAuthorizedEventDefaults();var renderer=new SpatialEngine(p with {Graph=p.Graph! with {StereoFallback=false}});
        short[] zero=new short[480],output=new short[480];
        Require(AuthorizedEventFeed.TryDecodePacket(records[0],EventAdapter.Generic,0,out var ev,out _)&&ev.Spectrum![11]==1&&ev.Spectrum[0]==0,"legacy publisher spectra copied and production decoded");
        renderer.Render(zero,output,[ev],0);Require(DiagnosticLab.Peaks(output) is {Left:0,Right:>0},"legacy exporter effect reaches correct grip");
        Require(AuthorizedEventFeed.TryDecodePacket(records[1],EventAdapter.Generic,5,out var end,out _),"legacy stop decoded");renderer.Render(zero,output,[end],5);
        for(int i=0;i<700;i++)renderer.Render(zero,output,[],10+i*5);
        Require(output.All(x=>x==0),"legacy effect released");Console.WriteLine("PASS legacy managed spectral wire → production renderer, no Unity game SDK claim");
    }
    public static void RunUnrealSpectrum(string directory)
    {
        var rows=File.ReadAllLines(Path.Combine(directory,"UnrealSource.jsonl"));
        Require(rows.Length==2,"one source and exact Stop");
        var p=SpatialProfile.Universal.WithAuthorizedEventDefaults();var renderer=new SpatialEngine(p with {Graph=p.Graph! with {StereoFallback=false}});
        short[] input=new short[480],output=new short[480];
        Require(AuthorizedEventFeed.TryDecodePacket(rows[0],EventAdapter.Generic,0,out var ev,out _)&&ev.Spectrum![11]>.9&&ev.Pan==1,"source-specific spectrum and spatial metadata");
        renderer.Render(input,output,[ev],0);Require(DiagnosticLab.Peaks(output) is {Left:0,Right:>0},"actual production rendered source");
        Require(AuthorizedEventFeed.TryDecodePacket(rows[1],EventAdapter.Generic,5,out var stop,out _),"source lifecycle stop");
        renderer.Render(input,output,[stop],5);for(int i=0;i<700;i++)renderer.Render(input,output,[],10+i*5);
        Require(output.All(x=>x==0),"source ends silent");
        Console.WriteLine("PASS source tap fixture → actual production full-spectrum renderer, no Unreal runtime claim");
    }
    public static void RunWwiseSpectrum(string directory)
    {
        var lines=File.ReadAllLines(Path.Combine(directory,"WwiseSpectrum.jsonl"));
        Require(lines.Length==2,"SDK-neutral Wwise spectral trace");
        var p=SpatialProfile.Universal.WithAuthorizedEventDefaults();var renderer=new SpatialEngine(p with {Graph=p.Graph! with {StereoFallback=false}});
        short[] zero=new short[480],output=new short[480];
        Require(AuthorizedEventFeed.TryDecodePacket(lines[0],EventAdapter.Wwise,0,out var e,out _)&&e.Spectrum![11]>.9&&e.Pan==1,"Wwise label wire and actual analyzed effect spectrum");
        renderer.Render(zero,output,[e],0);var peak=DiagnosticLab.Peaks(output);Require(peak.Left==0&&peak.Right>0,"isolated effect spectrum reaches production renderer");
        Require(AuthorizedEventFeed.TryDecodePacket(lines[1],EventAdapter.Wwise,5,out var stop,out _),"actual native Stop");
        renderer.Render(zero,output,[stop],5);for(int i=0;i<700;i++)renderer.Render(zero,output,[],10+i*5);
        Require(output.All(x=>x==0),"Wwise-labelled spectrum stops");
        string registry=Path.Combine(directory,"WwiseRegistry.jsonl");
        if(File.Exists(registry)){
            var rows=File.ReadAllLines(registry);Require(rows.Length==4,"two voices same playing event, separate lifecycle");
            var events=new Emitter[4];
            for(int i=0;i<4;i++)Require(AuthorizedEventFeed.TryDecodePacket(rows[i],EventAdapter.Wwise,i<2?0:5,out events[i],out _),"per-instance Wwise wire");
            Require(events[0].Instance!=events[1].Instance&&events[0].Pan==-1&&events[1].Pan==1&&
                events[0].Spectrum![11]>.9&&events[1].Spectrum![3]>.8,"independent same-playing-ID source spectra/pans");
            renderer=new SpatialEngine(p with {Graph=p.Graph! with {StereoFallback=false}});
            renderer.Render(zero,output,events.AsSpan(0,2),0);
            Require(DiagnosticLab.Peaks(output) is {Left:>0,Right:>0},"two actual SDK buffer sources rendered concurrently");
            renderer.Render(zero,output,events.AsSpan(2,2),5);
            for(int i=0;i<700;i++)renderer.Render(zero,output,[],10+i*5);
            Require(output.All(x=>x==0),"multi-instance Wwise lifecycle ends silent");
            Console.WriteLine("PASS actual SDK header per-instance registry → distinct concurrent production grips, final silence");
        }
        Console.WriteLine("PASS SDK-neutral Wwise spectrum → actual production renderer; no Wwise SDK/game claim");
    }
    public static async Task RunWwiseHealth(string directory)
    {
        const string heartbeat="{\"HapticBridgeEffectsAlive\":1}";
        var stalled=Path.Combine(directory,"stalled.jsonl");
        Require(File.ReadLines(stalled).Count(l=>l==heartbeat)==1&&
            File.ReadLines(Path.Combine(directory,"quiet.jsonl")).Count(l=>l==heartbeat)==2,
            "stalled SDK fixture cannot renew ownership; explicitly verified quiet can");
        using var stop=new CancellationTokenSource();
        var feed=new AuthorizedEventFeed(EventAdapter.Wwise);
        // Production late attach deliberately skips existing history. Replay
        // the exact emitted native bytes into a newly armed exclusive path.
        var temporary=Directory.CreateTempSubdirectory("hb-wwise-health-");
        var path=Path.Combine(temporary.FullName,"live.jsonl");
        var nativeLines=File.ReadAllLines(stalled);
        Require(nativeLines.Length==4,"native epoch, ownership, Start, Stop trace");
        // Preserve the actual producer's separate Start/Stop lifecycle
        // rather than replaying the finished file as one impossible instant.
        var renderer=new SpatialSessionRenderer(SpatialProfile.Universal.WithAuthorizedEventDefaults(),SpatialProfile.Universal);
        short[] mixed=Enumerable.Repeat((short)12000,480).ToArray(),outp=new short[480];
        bool owned=false;int supplied=-1;long maxReceiptAge=0;
        var clock=new EventClock(feed,(pcm,events,now,primary)=>{
            foreach(var e in events)maxReceiptAge=Math.Max(maxReceiptAge,now-e.Milliseconds);
            owned=primary;supplied=pcm[0];renderer.Render(pcm,outp,events,now,primary);
        },preferEffects:true);
        // Pre-arm production renderer/clock before a producer exists.
        // Do not make first-use JIT/engine allocation eat a live 100ms
        // source deadline in this SDK-header transport fixture.
        clock.Submit(new short[480],Environment.TickCount64);
        renderer.Render(new short[480],outp,[],Environment.TickCount64,true);
        var follow=feed.FollowNew(path,stop.Token);
        try
        {
            File.WriteAllLines(path,nativeLines[..3]);
            for(int i=0;i<100&&(!feed.EffectsAlive(Environment.TickCount64)||feed.Counts.Received<1);i++)await Task.Delay(5);
            Require(feed.Counts.Received==1&&feed.Counts.Rejected==0,"actual Wwise-header Start transport");
            long receivedAge=Environment.TickCount64-feed.LastReceipt;
            bool measured=false;
            for(int i=0;i<12&&!measured;i++){
                clock.Submit(mixed,Environment.TickCount64);
                Require(owned&&supplied==0,"owned route never receives unrelated mixed PCM");
                measured=outp.Any(x=>x!=0);
                if(!measured)await Task.Delay(5);
            }
            Require(measured,$"first measured native source renders without mixed PCM (stale {feed.StaleEvents}, decoder-ready age {receivedAge}ms, dispatch age {maxReceiptAge}ms)");
            await Task.Delay(230);
            File.AppendAllText(path,nativeLines[3]+"\n");
            for(int i=0;i<100&&feed.Counts.Received<2;i++)await Task.Delay(5);
            Require(feed.Counts.Received==2&&feed.Counts.Rejected==0,"actual Wwise-header Stop transport");
            clock.Submit(mixed,Environment.TickCount64);
            await Task.Delay(810);
            clock.Submit(mixed,Environment.TickCount64);
            Require(!owned&&supplied==12000,"stalled Wwise source expiry recovers deterministic fallback");
            Console.WriteLine($"PASS Wwise SDK-header stalled source through actual feed, owner clock and shared renderer; decoder-ready age {receivedAge}ms, dispatch age {maxReceiptAge}ms");
        }
        finally{stop.Cancel();try{await follow;}catch(OperationCanceledException){}temporary.Delete(true);}
    }
    public static void RunWwisePublisher(string trace)
    {
        var lines=File.ReadAllLines(trace);
        Require(lines.Any(l=>l=="{\"HapticBridgeEffectsAlive\":1}"),"measured Wwise source publisher heartbeat");
        var rows=lines.Where(l=>l.Contains("\"Version\"")).ToArray();
        Require(rows.Length==6,"actual two Wwise-header voice lifecycles, two level updates and no missing-gain output");
        var events=new Emitter[rows.Length];
        for(int i=0;i<rows.Length;i++)Require(AuthorizedEventFeed.TryDecodePacket(rows[i],EventAdapter.Wwise,i*5,out events[i],out _),"source publisher wire parse");
        var physical=events.Where(e=>e.Id=="wwise.node.51").ToArray();
        var unknown=events.Where(e=>e.Id=="wwise.node.52").ToArray();
        Require(physical.Length==4&&unknown.Length==2&&physical[0].Instance!=unknown[0].Instance&&
            physical[0].Category==Sound.Impact&&unknown[0].Category==Sound.Unknown&&unknown[0].Discovery?.Name=="opaque source"&&
            physical[0].Pan==-1&&unknown[0].Pan==1&&physical[0].Spectrum![11]>.9&&unknown[0].Spectrum![3]>.8,
            "separate exact voices, SDK node identity, source metadata, known spectrum and direction");
        Require(Math.Abs(physical[1].Level/physical[0].Level-.5)<.001&&physical[2].Level==0&&physical[2].Spectrum==null&&
            physical[^1].Phase==Phase.Stop&&unknown[^1].Phase==Phase.Stop,"known physical gain exactly once; valid silence and actual Stops");
        var p=SpatialProfile.Universal.WithAuthorizedEventDefaults() with {GameId="fixture",Build="wwise-header-fixture",Route=ProfileRoute.Engine};
        p=p with {Graph=p.Graph! with {StereoFallback=false}};
        short[] zero=new short[480],outp=new short[480];var renderer=new SpatialEngine(p);
        renderer.Render(zero,outp,[physical[0] with{Milliseconds=0},unknown[0] with{Milliseconds=0}],0);
        Require(DiagnosticLab.Peaks(outp) is {Left:>0,Right:0},"unknown Wwise source remains silent beside known physical cue");
        var prof=p with {Classifications=[new(unknown[0].Id,unknown[0].Provenance,Sound.Engine,true,new string('A',64),"Fixture measured source, independently authored test classification.",unknown[0].Discovery!.Name)]};
        renderer=new SpatialEngine(prof);renderer.Render(zero,outp,[physical[0] with{Milliseconds=0},unknown[0] with{Milliseconds=0}],0);
        Require(DiagnosticLab.Peaks(outp) is {Left:>0,Right:>0},"validated exact discovered Wwise source shares deterministic renderer");
        renderer.Render(zero,outp,[physical[^1] with{Milliseconds=5},unknown[^1] with{Milliseconds=5}],5);
        for(int i=0;i<700;i++)renderer.Render(zero,outp,[],10+i*5);
        Require(outp.All(x=>x==0),"source publisher teardown reaches silence");
        Console.WriteLine("PASS Wwise SDK-header publisher → production decode and renderer; actual SDK runtime/game still required");
    }
    public static void RunFmodExSnapshot(string directory)
    {
        var lines=File.ReadAllLines(Path.Combine(directory,"FmodExSnapshot.jsonl"));
        Require(lines.Contains("{\"HapticBridgeEffectsAlive\":1}"),"real FMOD Ex heartbeat");
        var records=new List<Emitter>();long seq=0;
        foreach(string line in lines.Where(l=>l.Contains("\"Version\"")))
        {
            Require(AuthorizedEventFeed.TryDecodePacket(line,EventAdapter.FmodEx,seq*5,out var e,out long s)&&s==++seq,
                "actual FMOD Ex wire/provenance");
            records.Add(e);
        }
        var first=records.Where(e=>e.Id=="low"&&e.Level>0&&e.Pan==-1).First();
        var moved=records.Where(e=>e.Id=="low"&&e.Instance==first.Instance&&e.Level>0&&e.Pan==1).First();
        Require(first.Spectrum?[4]>.5&&moved.Spectrum?[4]>.5&&Math.Abs(moved.Level/first.Level-.5)<.04,
            "actual full-spectrum bin and exactly-once measured gain");
        Require(records.Where(e=>e.Id=="low"&&e.Phase==Phase.Start).Select(e=>e.Instance).Distinct().Count()==2,
            "reused native channel has distinct playback ID");
        var unknown=records.First(e=>e.Id=="fmodex.sound.2"&&e.Level>0);
        Require(unknown.Category==Sound.Unknown&&unknown.Pan==1&&unknown.Spectrum?[10]>.8&&unknown.Discovery?.Name=="bright source",
            "actual opaque high-frequency source and optional SDK asset name");
        var baseline=SpatialProfile.Universal.WithAuthorizedEventDefaults();short[] zero=new short[480],output=new short[480];
        var knownEngine=new SpatialEngine(baseline);
        knownEngine.Render(zero,output,[first with {Phase=Phase.Start,Milliseconds=0}],0);
        Require(DiagnosticLab.Peaks(output) is {Left:>0,Right:0},"actual FMOD Ex left source through renderer");
        var noProfile=new SpatialEngine(baseline);
        noProfile.Render(zero,output,[unknown with {Phase=Phase.Start,Milliseconds=0}],0);
        Require(output.All(x=>x==0),"unknown source silent without validated profile");
        var profile=baseline with {GameId="local-native-fmodex",Build="native-fixture",Route=ProfileRoute.Engine,Classifications=[new(unknown.Id,unknown.Provenance,Sound.Bright,true,new string('B',64),"Controlled native source observation for routing regression.")]};
        var classified=new SpatialEngine(profile);
        classified.Render(zero,output,[unknown with {Phase=Phase.Start,Milliseconds=0}],0);
        Require(DiagnosticLab.Peaks(output) is {Left:0,Right:>0},"actual bright source after exact classification");
        classified.Render(zero,output,[unknown with {Phase=Phase.Stop,Milliseconds=5,Level=0,Spectrum=null}],5);
        for(int i=0;i<700;i++)classified.Render(zero,output,[],10+i*5);
        Require(output.All(x=>x==0),"actual lifecycle final silence");
        Console.WriteLine($"PASS actual FMOD Ex 4.44.27 controlled SDK -> production renderer ({records.Count} packets; half gain, high spectrum, separate opaque identity)");
    }
    public static void RunOpenALSnapshot(string directory)
    {
        var lines=File.ReadAllLines(Path.Combine(directory,"OpenALSnapshot.jsonl"));
        Require(lines.Contains("{\"HapticBridgeEffectsAlive\":1}"),"native heartbeat marker");
        var p=SpatialProfile.Universal.WithAuthorizedEventDefaults();
        var engine=new SpatialEngine(p with {Graph=p.Graph! with {StereoFallback=false}});
        short[] zero=new short[480],output=new short[480];int records=0,spectra=0;long now=0;
        foreach(var line in lines.Where(l=>l.Contains("\"Version\"")))
        {
            Require(AuthorizedEventFeed.TryDecodePacket(line,EventAdapter.OpenAL,now,out var e,out long seq)&&seq==++records,"native spectral packet");
            if(e.Phase!=Phase.Stop){Require(e.Spectrum!=null,"actual window spectral evidence");spectra++;}
            engine.Render(zero,output,[e],now);now+=5;
        }
        for(int i=0;i<700;i++)engine.Render(zero,output,[],now+i*5);
        Require(spectra>=5&&output.All(v=>v==0),"native spectrum and teardown rendered");
        Console.WriteLine($"PASS native OpenAL snapshot v2 spectrum: {spectra} observations, final silence");
        string discoveryPath=Path.Combine(directory,"OpenALDiscovery.jsonl");
        if(File.Exists(discoveryPath))
        {
            var unknown=File.ReadLines(discoveryPath).Where(l=>l.Contains("\"Version\"")).Select(line=>{
                Require(AuthorizedEventFeed.TryDecodePacket(line,EventAdapter.OpenAL,100,out var e,out _),"native opaque discovery protocol");
                return e;
            }).First(e=>e.Phase==Phase.Start);
            Require(unknown.Id=="openal.sound.321"&&unknown.Category==Sound.Unknown&&unknown.Discovery!=null&&
                unknown.Spectrum!=null&&unknown.Position.HasValue&&unknown.Discovery.SourceHint=="author source role","numeric game asset ID, actual source role hint, spectrum and spatial data");
            var baseProfile=p with {GameId="local-native",Build="native-fixture",Route=ProfileRoute.Engine};
            var qualified=baseProfile with {Classifications=[new(unknown.Id,unknown.Provenance,Sound.Impact,true,new string('A',64),"Controlled actual isolated source fixture.")]};
            new SpatialEngine(baseProfile).Render(zero,output,[unknown],100);Require(output.All(x=>x==0),"unclassified native source silent");
            new SpatialEngine(qualified).Render(zero,output,[unknown],100);Require(output.Any(x=>x!=0),"validated native source mapped through shared renderer");
            Console.WriteLine("PASS actual OpenAL opaque source discovery and deterministic profile routing (controlled SDK fixture)");
        }
    }
    public static async Task RunRolling(string executable,string directory)
    {
        string path=Path.Combine(directory,"rolling-native.jsonl");
        using var stop=new CancellationTokenSource();
        var feed=new AuthorizedEventFeed(EventAdapter.Generic);
        var follow=feed.Follow(path,stop.Token);
        var start=new ProcessStartInfo(executable){UseShellExecute=false};
        start.ArgumentList.Add(directory);start.ArgumentList.Add("rolling");
        using var child=Process.Start(start)??throw new IOException("Could not launch native rolling fixture");
        var renderer=new SpatialEngine(SpatialProfile.Universal.WithAuthorizedEventDefaults());
        short[] input=new short[480],output=new short[480];
        bool resumed=false;
        try
        {
            long deadline=Environment.TickCount64+10000;
            while(!child.HasExited&&Environment.TickCount64<deadline)
            {
                await Task.Delay(10);
                var records=feed.Drain().ToArray();
                renderer.Render(input,output,records,Environment.TickCount64);
                if(records.Any(e=>e.Phase==Phase.Start&&e.Generation>0)&&DiagnosticLab.Peaks(output).Right>0)resumed=true;
            }
            Require(child.HasExited&&child.ExitCode==0,"native rolling publisher completed within bound");
            for(int i=0;i<130;i++)
            {await Task.Delay(5);renderer.Render(input,output,feed.Drain(),Environment.TickCount64);}
            Require(feed.Reconnects>=2&&resumed&&output.All(v=>v==0)&&new FileInfo(path).Length<=1024,
                "actual native writer rollover and production C# receiver reattach, heartbeat, silence");
            Console.WriteLine($"PASS live native rolling producer → production receiver: {feed.Reconnects} reconnects, {feed.Counts.Received} events, {feed.Counts.Rejected} rejected");
        }
        finally
        {
            if(!child.HasExited){child.Kill();await child.WaitForExitAsync();}
            stop.Cancel();try{await follow;}catch(OperationCanceledException){}
        }
    }
    public static void Run(string directory)
    {
        foreach (var adapter in new[]{EventAdapter.FmodStudio, EventAdapter.Wwise})
        {
            var records=File.ReadAllLines(Path.Combine(directory,adapter+".jsonl"));
            Require(records.Length==7,"record count");
            var engine=new SpatialEngine(SpatialProfile.Universal.WithAuthorizedEventDefaults());
            var input=new short[480];var output=new short[480];
            long previous=0, now=0;
            Emitter? first=null;
            for(int i=0;i<records.Length;i++)
            {
                now+=20;
                Require(AuthorizedEventFeed.TryDecodePacket(records[i],adapter,now,out var e,out var seq) &&
                    seq>previous && e.Provenance==AuthorizedEventFeed.Provenance(adapter),"decode and sequence");
                previous=seq;
                if(i==0) {first=e;Require(e.Pan==-1 && e.Phase==Phase.Start,"left start");}
                if(i==1) Require(e.Instance!=first!.Value.Instance && e.Pan==1,"concurrent independent event");
                if(i==2) Require(e.Instance==first!.Value.Instance && e.Pan==1 && e.Phase is Phase.Update or Phase.Start,"moving event");
                if(i==5) Require(e.Instance!=first!.Value.Instance && e.Pan==null && e.Confidence<=.25,"reused name, unknown direction");
                engine.Render(input,output,[e],now);
                var peaks=DiagnosticLab.Peaks(output);
                if(i==0)Require(peaks.Left>0&&peaks.Right==0,"production left render");
                if(i==1)Require(peaks.Left>0&&peaks.Right>0,"production concurrent render");
            }
            for(int i=0;i<700;i++)engine.Render(input,output,[],now+=5);
            Require(output.All(x=>x==0),"stop and release");
            Console.WriteLine($"PASS C++ {adapter} feed → production decoder and renderer (SDK-independent fixture)");
        }
    }
}
