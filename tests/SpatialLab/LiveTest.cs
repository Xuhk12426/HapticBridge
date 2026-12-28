using HapticBridge.Core.Spatial;

static class LiveTest
{
    public static async Task Listen(string path)
    {
        using var stop = new CancellationTokenSource(TimeSpan.FromMinutes(3));
        var input = new LiveDig();
        var tail = input.Follow(path, stop.Token);
        var engine = new SpatialEngine(SpatialProfile.Universal);
        short[] silence = new short[480], output = new short[480];
        bool orientationSeen = false;
        Console.WriteLine($"Waiting for live adapter cue. Configure the devtest server to log to {path}.");
        Console.Out.Flush();
        try
        {
            while (!tail.IsCompleted)
            {
                await Task.Delay(5);
                var events = input.Drain();
                if (events.Length == 0) continue;
                foreach (var item in events)
                {
                    if (item.Id == "player.orientation" && item.Phase == Phase.Start)
                        orientationSeen = true;
                }
                engine.Render(silence, output, events, Environment.TickCount64);
                Emitter? cue = null;
                foreach (var item in events)
                    if (item.Id == "cue" && item.Provenance == "Minetest.devtest.cue-v2") cue = item;
                if (cue is not { } current) continue;
                int leftPeak = output.Where((_, i) => i % 2 == 0).Max(s => Math.Abs((int)s));
                int rightPeak = output.Where((_, i) => i % 2 == 1).Max(s => Math.Abs((int)s));
                Console.WriteLine($"LIVE cue after player start={orientationSeen}; pan={current.Pan:F3}; peak L={leftPeak} R={rightPeak}");
                stop.Cancel();
                return;
            }
            await tail;
        }
        catch (OperationCanceledException) when (stop.IsCancellationRequested) { }
        if (!orientationSeen) throw new TimeoutException("No player join telemetry reached the production renderer.");
        throw new TimeoutException("Player joined, but no live cue reached the production renderer.");
    }
}
