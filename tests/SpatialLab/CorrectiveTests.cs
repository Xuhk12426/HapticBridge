using System.Text.Json;
using HapticBridge.Core.Spatial;

internal static class CorrectiveTests
{
    private static void Require(bool value, string message)
    { if (!value) throw new Exception("Corrective regression: " + message); }

    private sealed class EmptyFeed : ILiveEventFeed
    { public ReadOnlySpan<Emitter> Drain() => []; }

    public static async Task Run()
    {
        Hybrid();
        CommonLimiter();
        await Concurrency();
        await Rotation();
    }

    private static void Hybrid()
    {
        var p = SpatialProfile.Universal with { Graph = new([
            new(SourceBand.Low, Sound.Any, 0, Minimum:0, ReleaseMs:8),
            new(SourceBand.Event, Sound.Engine, 0, Minimum:0, ReleaseMs:8)],
            SeparateAmbient:false, Timing:false, SuppressTonalMix:false) };
        // Same-category signals are tested after the acoustic onset has settled.
        var stereo = new SpatialEngine(p);
        var eventOnly = new SpatialEngine(p);
        var mixed = new SpatialEngine(p);
        var duplicate = new SpatialEngine(p);
        short[] left = new short[480], right = new short[480], zero = new short[480],
            a = new short[480], b = new short[480], c = new short[480], d = new short[480];
        for (int n = 0; n < 100; n++)
        {
            for (int i = 0; i < 240; i++)
            {
                short x = (short)(6000 * Math.Sin(Math.Tau * 91 * (n*240+i)/48000d));
                left[2*i] = x; right[2*i+1] = x;
            }
            Emitter e = new("partial.engine", 1, n==0 ? Phase.Start : Phase.Update, n*5,
                Sound.Engine, 1, 1, .25, "fixture");
            stereo.Render(left,a,[],n*5);
            eventOnly.Render(zero,b,[e],n*5);
            mixed.Render(left,c,[e],n*5);
            duplicate.Render(right,d,[e],n*5);
        }
        var acoustic = DiagnosticLab.Peaks(a); var metadata = DiagnosticLab.Peaks(b);
        var hybrid = DiagnosticLab.Peaks(c); var sameSide = DiagnosticLab.Peaks(d);
        Require(acoustic.Left > 100 && metadata.Right > 100, "nonzero independent paths");
        Require(hybrid.Left >= acoustic.Left*.95 && hybrid.Right >= metadata.Right*.95,
            "partial metadata retains opposing acoustic source");
        Require(sameSide.Right <= metadata.Right*1.05 && sameSide.Left < 10,
            "same-class same-side estimated overlap not doubled");
        Console.WriteLine($"PASS hybrid partial metadata: stereo {acoustic}, event {metadata}, hybrid {hybrid}, duplicate {sameSide}");
    }

    private static void CommonLimiter()
    {
        var profile=SpatialProfile.Universal with {Graph=new([
            new(SourceBand.Event,Sound.Impact,0,Minimum:0)],StereoFallback:false)};
        var engine=new SpatialEngine(profile);
        short[] input=new short[480],output=new short[480];
        for(int block=0;block<50;block++)
        {
            var events=Enumerable.Range(1,3).Select(i=>new Emitter("test",i,block==0?Phase.Start:Phase.Update,
                block*5,Sound.Impact,i==1?-1:1,1,.5,"fixture")).ToArray();
            engine.Render(input,output,events,block*5);
        }
        var peak=DiagnosticLab.Peaks(output);
        Require(peak.Right>=5500 && Math.Abs(peak.Right-2*peak.Left)<=2,"common stereo limiter retains 2:1 direction");
        for(int i=0;i<480;i+=2)Require(Math.Abs(output[i+1]-2*output[i])<=2,"limiter avoids asymmetric sample clipping");
        Console.WriteLine($"PASS common limiter preserves channel ratio at saturation: {peak}");
    }

    private static async Task Concurrency()
    {
        using var entered = new ManualResetEventSlim();
        using var release = new ManualResetEventSlim();
        var values = new List<int>();
        // Prime a live event so the synthetic renderer runs on the initial tick.
        var feed = new SingleFeed();
        var clock = new EventClock(feed, (input, _, _) =>
        {
            if (input[0] == 0) { entered.Set(); if (!release.Wait(5000)) throw new TimeoutException(); }
            else values.Add(input[0]);
        });
        var ticker = Task.Run(() => clock.Tick(0));
        Require(entered.Wait(5000), "synthetic tick started");
        short[] input = new short[480];
        for(int n=1;n<=8;n++){Array.Fill(input,(short)n);clock.Submit(input,n);}
        Array.Fill(input,(short)9);clock.Submit(input,9);
        Require(clock.DeferredAudioBlocks==8 && clock.DroppedAudioBlocks==1, "bounded contention and exact accounting");
        release.Set(); await ticker;
        clock.Tick(10);
        Require(values.SequenceEqual(Enumerable.Range(1,8)), "queued audio preserved in order, copied before capture buffer reuse");
        Console.WriteLine("PASS concurrent clock: 8 retained, 1 explicit bounded overflow, zero silent contention loss");
    }

    private sealed class SingleFeed : ILiveEventFeed
    {
        private Emitter[] events = [new("test",1,Phase.Start,0,Sound.Impact,1,1,.25,"fixture")];
        public ReadOnlySpan<Emitter> Drain() { var batch=events;events=[];return batch; }
    }

    private static async Task Rotation()
    {
        var root = Directory.CreateTempSubdirectory();
        using var stop = new CancellationTokenSource();
        Task? follower = null;
        try
        {
            string path = Path.Combine(root.FullName, "events.jsonl");
            string Record(long sequence, string id, Phase phase, double pan) =>
                JsonSerializer.Serialize(new EventPacket(1,EventAdapter.Generic,sequence,id,1,phase,Sound.Engine,.2,1,pan),SpatialProfile.Options)+"\n";
            await File.WriteAllTextAsync(path,Record(88,"historical",Phase.Start,1));
            var feed = new AuthorizedEventFeed(EventAdapter.Generic);
            follower=feed.Follow(path,stop.Token);
            await Task.Delay(80);
            Require(feed.Drain().Length==0,"no historical replay");
            await File.AppendAllTextAsync(path,Record(89,"original",Phase.Start,1));
            var first=await Wait(feed);
            Require(first.Id=="original","initial stream");
            File.Move(path,path+".old");
            await File.WriteAllTextAsync(path,Record(1,"replacement",Phase.Start,-1));
            var second=await Wait(feed);
            Require(second.Id=="replacement" && second.Generation>first.Generation && feed.Reconnects>0,"replacement reopens and resets sequence");
            var engine=new SpatialEngine(SpatialProfile.Universal.WithAuthorizedEventDefaults());
            short[] zero=new short[480], output=new short[480];
            engine.Render(zero,output,[first],first.Milliseconds);
            engine.Render(zero,output,[second],second.Milliseconds);
            for(int i=1;i<=5;i++)engine.Render(zero,output,[],second.Milliseconds+i*5);
            Require(DiagnosticLab.Peaks(output).Left>DiagnosticLab.Peaks(output).Right,"old generation released");
            // Rewrite in-place to a larger record, even though position is
            // no longer beyond EOF. A checkpoint detects the changed prefix.
            await File.WriteAllTextAsync(path,Record(1,"rewritten-longer-than-before",Phase.Start,1));
            var third=await Wait(feed);
            Require(third.Id=="rewritten-longer-than-before" && third.Generation>second.Generation,"truncate/write recovery");
            string update=Record(2,third.Id,Phase.Update,0);
            await File.AppendAllTextAsync(path,update[..(update.Length/2)]);
            await Task.Delay(60);
            Require(feed.Drain().Length==0,"partial record not decoded");
            await File.AppendAllTextAsync(path,update[(update.Length/2)..]);
            Require((await Wait(feed)).Phase==Phase.Update,"partial record completed");
            await File.AppendAllTextAsync(path,Record(5,third.Id,Phase.Stop,0));
            Require((await Wait(feed)).Phase==Phase.Stop && feed.SequenceGaps==2,"gapped sequence visible");
            Console.WriteLine($"PASS pathname replacement, sequence reset, stale generation, partial line and truncate/write; reconnects {feed.Reconnects}");
        }
        finally
        {
            stop.Cancel();
            if(follower!=null)try{await follower;}catch(OperationCanceledException){}
            root.Delete(true);
        }
        static async Task<Emitter> Wait(AuthorizedEventFeed feed)
        {
            for(int n=0;n<200;n++)
            {
                await Task.Delay(10);
                var batch=feed.Drain().ToArray();
                if(batch.Length>0)return batch[0];
            }
            throw new TimeoutException("No event after recovery");
        }
    }
}
