using HapticBridge.Core.Spatial;

static class LiveTest
{
    public static async Task Listen(string path)
    {
        using var stop=new CancellationTokenSource(TimeSpan.FromMinutes(3));
        var input=new LiveDig();
        var tail=input.Follow(path,stop.Token);
        var engine=new SpatialEngine(SpatialProfile.Universal);
        short[] silence=new short[480], output=new short[480];
        Console.WriteLine("Listening"); Console.Out.Flush();
        while(!tail.IsCompleted)
        {
            await Task.Delay(5);
            var events=input.Drain();
            engine.Render(silence,output,events,Environment.TickCount64);
            if(events.Length>0)
            {
                Console.WriteLine($"Live {events[0].Pan} L {output.Where((_,i)=>i%2==0).Max()} R {output.Where((_,i)=>i%2==1).Max()} age {Environment.TickCount64-events[0].Milliseconds} ms");
                stop.Cancel();
                return;
            }
        }
        await tail;
    }
}
