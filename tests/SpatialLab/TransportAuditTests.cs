using System.Diagnostics;
using HapticBridge.Core.Spatial;

internal static class TransportAuditTests
{
    public static async Task Run()
    {
        var root=Directory.CreateTempSubdirectory();
        try
        {
            string path=Path.Combine(root.FullName,"transport.jsonl");
            await using var publisher=new AuthorizedEventPublisher(path,EventAdapter.OpenAL);
            var feed=new AuthorizedEventFeed(EventAdapter.OpenAL);
            using var stop=new CancellationTokenSource();
            Task tail=feed.Follow(path,stop.Token);
            var engine=new SpatialEngine(SpatialProfile.Universal.WithAuthorizedEventDefaults());
            var output=new short[480];var silent=new short[480];
            var clock=new EventClock(feed,(input,events,now)=>engine.Render(input,output,events,now));
            var tick=clock.Run(stop.Token);
            var process=Process.GetCurrentProcess();
            var sw=Stopwatch.StartNew();var cpu=process.TotalProcessorTime;long allocated=GC.GetTotalAllocatedBytes();
            await Task.Delay(1000);
            process.Refresh();
            Console.WriteLine($"Idle follower+clock: wall {sw.Elapsed.TotalMilliseconds:F0} ms, process CPU {(process.TotalProcessorTime-cpu).TotalMilliseconds:F0} ms, process allocations {GC.GetTotalAllocatedBytes()-allocated} B; no game/AI.");
            var voices=Enumerable.Range(0,32).Select(i=>publisher.CreateVoice("voice."+i,Sound.Engine)).ToArray();
            var timings=new long[400];
            sw.Restart();cpu=process.TotalProcessorTime;allocated=GC.GetTotalAllocatedBytes();
            for(int n=0;n<timings.Length;n++)
            {
                if(n%4==0)
                    for(int i=0;i<voices.Length;i++)voices[i].Update(.025,1,Math.Sin(n*.03+i));
                long begin=Stopwatch.GetTimestamp();
                clock.Submit(silent,Environment.TickCount64);
                timings[n]=Stopwatch.GetTimestamp()-begin;
                await Task.Delay(5);
            }
            foreach(var voice in voices)voice.Dispose();
            await Task.Delay(650);
            clock.Tick(Environment.TickCount64);
            process.Refresh();
            double Us(long value)=>value*1e6/Stopwatch.Frequency;
            Array.Sort(timings);
            Console.WriteLine($"Active 32 emitters: wall {sw.Elapsed.TotalMilliseconds:F0} ms, process CPU {(process.TotalProcessorTime-cpu).TotalMilliseconds:F0} ms, allocations {GC.GetTotalAllocatedBytes()-allocated} B, feed receive/reject/drop/coalesce {feed.Counts.Received}/{feed.Counts.Rejected}/{feed.Counts.Dropped}/{feed.Coalesced}, writer drops {publisher.Dropped}, gaps {feed.SequenceGaps}, audio defer/drop {feed.AudioDeferred}/{feed.AudioDropped}, submit us p50/p95/p99 {Us(timings[200]):F1}/{Us(timings[380]):F1}/{Us(timings[396]):F1}, file {new FileInfo(path).Length} bytes.");
            stop.Cancel();
            try{await tail;}catch(OperationCanceledException){}
            await tick;
            if(output.Any(x=>Math.Abs((int)x)>1))throw new InvalidDataException("Persistent vibration after event transport stopped.");
        }
        finally{root.Delete(true);}
    }
}
