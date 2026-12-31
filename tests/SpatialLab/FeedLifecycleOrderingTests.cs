using System.Text.Json;
using HapticBridge.Core.Spatial;

internal static class FeedLifecycleOrderingTests
{
    private static void Check(bool value,string error)
    {if(!value)throw new Exception("Feed lifecycle ordering: "+error);}

    public static async Task Run()
    {
        await Scenario(overlap:false,classified:true);
        await Scenario(overlap:false,classified:false);
        await Scenario(overlap:true,classified:true);
        Pressure();
        Console.WriteLine("PASS actual authorized feed, EventClock and renderer: sequential transient Stop barrier, genuine simultaneous sources, and final silence");
    }


    private sealed class BoundedFeed : LiveEventFeed
    {
        protected override bool Decode(string text,long sequence,long observedAt,out Emitter emitter)
        {emitter=default;return false;}
        public void Offer(Emitter e)=>Check(Enqueue(e),"bounded fixture admission failed");
    }
    private static void Pressure()
    {
        var feed=new BoundedFeed();
        var a=new Emitter("controlled.pressure",3,Phase.Start,100,Sound.Unknown,-1,1,.2,"AuthorizedFeed.OpenAL",
            Discovery:new("first",null,null,true));
        // Contrary metadata deliberately prevents coalescing across these
        // updates. Retain each transient record without passing its terminal.
        feed.Offer(a);
        feed.Offer(a with {Phase=Phase.Update,Discovery=new("second",null,null,true)});
        feed.Offer(a with {Phase=Phase.Update,Discovery=new("third",null,null,true)});
        feed.Offer(a with {Phase=Phase.Stop,Level=0});
        for(int i=0;i<32;i++)feed.Offer(a with {Instance=10+i,Category=Sound.Engine,Discovery=null});
        for(int i=0;i<3;i++)
        {
            var first=feed.Drain().ToArray();
            Check(first.Length==1&&first[0].Instance==3&&first[0].Phase!=Phase.Stop,"noncoalesced transient bypassed terminal order");
        }
        var terminalBatch=feed.Drain().ToArray();
        Check(terminalBatch.Length==32&&terminalBatch[0] is {Instance:3,Phase:Phase.Stop}&&terminalBatch.Skip(1).Select(e=>e.Instance).SequenceEqual(Enumerable.Range(10,31).Select(i=>(long)i)),
            "terminal barrier displaced unrelated records or changed batch cap");
        Check(feed.Drain().ToArray() is [{Instance:41,Phase:Phase.Start}]&&feed.Drain().IsEmpty&&feed.Counts.Dropped==0,"32-record burst did not drain at existing caps");
        // A deferred *update* without a pending terminal must not block an
        // unrelated independent nontransient source.
        feed.Offer(a);feed.Offer(a with {Phase=Phase.Update,Discovery=new("different",null,null,true)});
        feed.Offer(a with {Instance=42,Category=Sound.Engine,Discovery=null});
        Check(feed.Drain().ToArray() is [{Instance:3,Phase:Phase.Start},{Instance:42,Phase:Phase.Start}]&&
              feed.Drain().ToArray() is [{Instance:3,Phase:Phase.Update}],"unrelated source blocked by non-terminal transient update");
    }

    private static async Task Scenario(bool overlap,bool classified)
    {
        using var stop=new CancellationTokenSource();
        var folder=Directory.CreateTempSubdirectory("hb-feed-order-");
        string path=Path.Combine(folder.FullName,"events.jsonl");
        var feed=new AuthorizedEventFeed(EventAdapter.OpenAL,EngineFeedPolicy.ObserveOnly);
        var standard=SpatialProfile.Universal.WithAuthorizedEventDefaults();
        var profile=standard with {Graph=standard.Graph! with {StereoFallback=false}};
        var metadata=new EventDiscoveryMetadata(null,null,null,true);
        string a="controlled.effect.a",b="controlled.effect.b";
        if(classified)profile=profile with {GameId="fixture-order",Build="fixture-build",Route=ProfileRoute.Engine,Classifications=[
            new(a,AuthorizedEventFeed.Provenance(EventAdapter.OpenAL),Sound.Impact,true,new string('A',64),"Controlled physical-effect fixture only."),
            new(b,AuthorizedEventFeed.Provenance(EventAdapter.OpenAL),Sound.Impact,true,new string('B',64),"Controlled physical-effect fixture only.")]};
        var renderer=new SpatialEngine(profile);var reference=new SpatialEngine(profile);
        short[] silent=new short[480],output=new short[480],expected=new short[480];
        Emitter[] last=[]; int frames=0; long renderedAt=0;
        var clock=new EventClock(feed,(pcm,events,now,owned)=>{
            Check(!owned,"ObserveOnly feed must not obtain ownership");
            renderer.Render(pcm,output,events,now);last=events.ToArray();renderedAt=now;frames++;
        },preferEffects:true,reset:renderer.Discontinuity);
        double[] spectrum=new double[EventSpectrum.Count];spectrum[5]=1;
        EventPacket Packet(long seq,long instance,Phase phase,double level)=>new(3,EventAdapter.OpenAL,seq,instance==3?a:b,
            instance,phase,Sound.Unknown,level,1,instance==3?-1:1,Spectrum:phase==Phase.Stop?null:spectrum,Discovery:metadata);
        void Write(params EventPacket[] p)=>File.AppendAllLines(path,p.Select(e=>JsonSerializer.Serialize(e,SpatialProfile.Options)));
        async Task Wait(int n){for(int i=0;i<100&&feed.Counts.Received<n;i++)await Task.Delay(5);Check(feed.Counts.Received==n,"actual file tailer did not read every record");}
        void Frame(){clock.Submit(silent,Environment.TickCount64);Check(frames>0,"EventClock did not render");}
        void Match(params Emitter[] events){reference.Render(silent,expected,events,renderedAt);Check(output.SequenceEqual(expected),"real digital PCM differs from independently ordered reference batches");}
        var follow=feed.FollowNew(path,stop.Token);
        try
        {
            // Controlled previous Start, then the real Woof witness shape and
            // levels (160/161 Update3,162 Stop3,163 Start4). Names, directions
            // and band deliberately synthetic: no actual game classification.
            Write(Packet(159,3,Phase.Start,.130580012));await Wait(1);Frame();
            Check(last is [{Instance:3,Phase:Phase.Start}],"previous voice did not start");Match(last);
            var start=Packet(overlap?162:163,4,Phase.Start,.222897694);
            var terminal=Packet(overlap?163:162,3,Phase.Stop,0);
            Write(Packet(160,3,Phase.Update,.105907099),Packet(161,3,Phase.Update,.122892324),overlap?start:terminal,overlap?terminal:start);
            await Wait(5);Frame();
            var update=last.FirstOrDefault(e=>e.Instance==3);
            Check(update is {Instance:3,Phase:Phase.Update,Level:.122892324,Coalesced:true},"measured Update peak lost");
            if(overlap)
            {
                Check(last is [{Instance:3,Phase:Phase.Update},{Instance:4,Phase:Phase.Start}],"genuine overlapping Start was delayed");
                Match(last);
                Check(DiagnosticLab.Peaks(output) is {Left:>0,Right:>0},"actual simultaneous physical inputs did not render on both grips");
                Frame();Check(last is [{Instance:3,Phase:Phase.Stop}],"overlap Stop not applied at next block");Match(last);
            }
            else
            {
                var peaks=DiagnosticLab.Peaks(output);
                Console.WriteLine($"  sequential first transition classified={classified}: L={peaks.Left} R={peaks.Right}");
                Check(last is [{Instance:3,Phase:Phase.Update}],"later sequential Start crossed deferred Stop");
                Match(update);
                Check(classified?peaks.Left>0&&peaks.Right==0:peaks.Left==0&&peaks.Right==0,
                    "sequential next-source energy appeared before preceding Stop");
                Frame();Check(last is [{Instance:3,Phase:Phase.Stop},{Instance:4,Phase:Phase.Start}],"ordered Stop and Start not applied together next block");Match(last);
                peaks=DiagnosticLab.Peaks(output);
                Check(classified?peaks.Right>0:peaks.Left==0&&peaks.Right==0,"second-source output missing or unknown source generated output");
            }
            Write(Packet(164,4,Phase.Stop,0));await Wait(6);Frame();
            Check(last is [{Instance:4,Phase:Phase.Stop}],"final Stop lost");Match(last);
            for(int i=0;i<700;i++){Frame();Match();}
            Check(output.All(v=>v==0)&&feed.Counts is (6,0,0)&&feed.SequenceGaps==0&&feed.Coalesced==1,
                "termination, queue accounting or final digital silence");
        }
        finally{stop.Cancel();try{await follow;}catch(OperationCanceledException){}folder.Delete(true);}
    }
}
