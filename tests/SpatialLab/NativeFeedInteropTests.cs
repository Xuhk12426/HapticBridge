using HapticBridge.Core.Spatial;
using System.Diagnostics;

// Replays records emitted by the independent C++ writer through the actual
// decoder and spatial renderer. This is native producer interoperability,
// not an FMOD or Wwise SDK test.
internal static class NativeFeedInteropTests
{
    private static void Require(bool condition,string reason)
    { if(!condition) throw new InvalidDataException("Native exporter: "+reason); }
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
