using System.Diagnostics;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using HapticBridge.Core.Spatial;

internal static class ResearchCollectorSettlementTests
{
    private static void Check(bool ok,string message)
    {if(!ok)throw new InvalidDataException("Legacy collector settlement: "+message);}
    private static void Reject(Action run)
    {try{run();}catch(Exception e)when(e is InvalidDataException or ArgumentOutOfRangeException){return;}throw new InvalidDataException("Expected invalid collector window rejection");}
    private static async Task RejectAsync(Func<Task> run,string label)
    {try{await run();}catch(Exception e)when(e is InvalidDataException or ArgumentOutOfRangeException){Console.WriteLine("PASS reject "+label);return;}throw new InvalidDataException("Expected rejection: "+label);}
    private static async Task TimedNegative(string label,int budgetMs,Action verify,Func<int?> receipt,Func<int> received)
    {
        using var stop=new CancellationTokenSource(budgetMs);
        var deadline=DateTimeOffset.UtcNow.AddMilliseconds(budgetMs);
        await RejectAsync(()=>ResearchCollectorSettlement.Await(deadline,stop,verify,receipt,received),label);
        Check(stop.IsCancellationRequested,label+" stopped");
    }
    private static async Task ActualObserveOnly()
    {
        var temp=Directory.CreateTempSubdirectory("hb-controlled-settlement-");
        string path=Path.Combine(temp.FullName,"ordinary.jsonl");
        using var stop=new CancellationTokenSource();
        var feed=new AuthorizedEventFeed(EventAdapter.OpenAL,EngineFeedPolicy.ObserveOnly);
        var follow=feed.FollowNew(path,stop.Token);
        var renderer=new SpatialSessionRenderer(SpatialProfile.Universal.WithAuthorizedEventDefaults());
        short[] output=new short[480];int starts=0,stops=0,spectral=0,nonzero=0,owned=0;
        renderer.Render(new short[480],output,[],Environment.TickCount64,false);
        var clock=new EventClock(feed,(input,events,now,engineOwned)=>{
            foreach(var e in events){if(e.Phase==Phase.Start)starts++;if(e.Phase==Phase.Stop)stops++;if(e.Spectrum!=null)spectral++;}
            renderer.Render(input,output,events,now,engineOwned);if(output.Any(x=>x!=0))nonzero++;if(engineOwned)owned++;
        });
        int settledCount=0;
        try
        {
            // Scaled deadlines exercise real asynchronous settlement and the
            // exact follower/clock/renderer. Structural proof fixture only;
            // no actual grant, process, PCM, or native capture is created.
            await using var publisher=new AuthorizedEventPublisher(path,EventAdapter.OpenAL,rolling:true);
            using var voice=publisher.CreateVoice("controlled.unknown",Sound.Unknown);
            var deadline=DateTimeOffset.UtcNow.AddSeconds(3);
            var captureEnd=Stopwatch.StartNew();int? settled=null;
            stop.CancelAfter(TimeSpan.FromSeconds(3));
            var watch=ResearchCollectorSettlement.Await(deadline,stop,()=>{},()=>Volatile.Read(ref settledCount)==0?null:Volatile.Read(ref settledCount),()=>feed.Counts.Received);
            var running=clock.Run(stop.Token);
            var spectrum=new double[14];spectrum[5]=1;
            Check(voice.Update(.3,1,pan:0,spectrum:spectrum),"controlled metadata Start accepted");
            await Task.Delay(350); // after scaled 300ms capture end
            Check(captureEnd.ElapsedMilliseconds>=300&&!stop.IsCancellationRequested,"watch survives capture end");
            voice.Stop();await publisher.DisposeAsync();
            byte[] data=File.ReadAllBytes(path);string session=Guid.NewGuid().ToString("N");
            byte[] exit=Encoding.UTF8.GetBytes(JsonSerializer.Serialize(new{session,exitCode=0,pid=123,feedSha256=Convert.ToHexString(SHA256.HashData(data))})+"\n");
            settled=OpenAL123ResearchScope.VerifySettledReceipt(exit,data,session,123,false);
            Volatile.Write(ref settledCount,settled.Value);
            int count=await watch;await running;
            Check(count==2&&feed.Counts.Received==2&&starts==1&&stops==1&&spectral==1&&owned==0&&nonzero==0&&output.All(x=>x==0)&&feed.Counts.Rejected==0&&feed.Counts.Dropped==0&&feed.StaleEvents==0,"settled exact full lifecycle, zero ownership/output/loss");
            Check(captureEnd.Elapsed<TimeSpan.FromSeconds(3),"early finish inside grace");
            Console.WriteLine($"PASS real asynchronous ObserveOnly follower/renderer delayed terminal receipt: {captureEnd.ElapsedMilliseconds} ms; 2 records, zero ownership/output (scaled capture end 300ms)");
        }
        finally {stop.Cancel();try{await follow;}catch(OperationCanceledException){}temp.Delete(true);}
    }
    internal static async Task Run()
    {
        var now=DateTimeOffset.FromUnixTimeSeconds(1000000).AddMilliseconds(250);
        long capture=1000300,retain=1000500;
        Check(OpenAL123ResearchScope.CollectorSettlementDeadline(capture,retain,300,now)==DateTimeOffset.FromUnixTimeSeconds(capture+60),"actual policy capture+60");
        Check(OpenAL123ResearchScope.CollectorSettlementDeadline(capture,capture+20,300,now)==DateTimeOffset.FromUnixTimeSeconds(capture+20),"retention truncates grace");
        Reject(()=>OpenAL123ResearchScope.CollectorSettlementDeadline(capture,retain,299,now));
        Reject(()=>OpenAL123ResearchScope.CollectorSettlementDeadline(capture,retain,301,now));
        Reject(()=>OpenAL123ResearchScope.CollectorSettlementDeadline(capture,retain,300,DateTimeOffset.FromUnixTimeSeconds(capture).AddMilliseconds(-500)));
        Reject(()=>OpenAL123ResearchScope.CollectorSettlementDeadline(capture,retain,300,DateTimeOffset.FromUnixTimeSeconds(capture).AddSeconds(1)));
        Console.WriteLine("PASS exact production equations, retention clamp, caller bounds and expired/too-late capture arm");
        await RejectAsync(()=>AuthorizedGameLive.Run("unused",EventAdapter.OpenAL,121,"unused"),"ordinary 120s cap");
        await TimedNegative("no exit receipt",250,()=>{},()=>null,()=>0);
        await TimedNegative("normal exit but count never drains",300,()=>{},()=>2,()=>1);
        await TimedNegative("normal exit count arrives but terminal drain exceeds deadline",250,()=>{},()=>2,()=>2);
        var timer=Stopwatch.StartNew();
        await TimedNegative("late receipt",250,()=>{},()=>timer.ElapsedMilliseconds>300?2:null,()=>2);
        await TimedNegative("receipt count excess",800,()=>{},()=>1,()=>2);
        timer.Restart();await TimedNegative("revocation during drain",1200,()=>{if(timer.ElapsedMilliseconds>200)throw new InvalidDataException("fixture revoked");},()=>2,()=>2);
        await ActualObserveOnly();
    }
}
