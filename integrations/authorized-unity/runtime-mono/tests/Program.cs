using HapticBridge.Core.Spatial;

// Start this before launching the player. Wait for the first measured burst
// to go idle. Use capture/fixture separately to check the complete session.
if (args is ["watch", var path])
{
    var feed = new AuthorizedEventFeed(EventAdapter.Generic);
    using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(120));
    var reader = feed.FollowNew(path, timeout.Token);
    Console.WriteLine("Armed");
    bool measuredLive = false;
    long lastMeasurement = 0;
    while (!reader.IsCompleted)
    {
        long now = Environment.TickCount64;
        if (feed.EffectsAlive(now))
            throw new InvalidDataException("Partial runtime adapter falsely claimed exclusive ownership");
        if (feed.Drain().ToArray().Any(e => e.Spectrum != null && e.Level > 0))
        {
            measuredLive = true;
            lastMeasurement = now;
        }
        if (measuredLive && now - lastMeasurement >= 1000)
        {
            if (!feed.IsConnected || feed.Counts.Rejected != 0 || feed.Counts.Dropped != 0)
                throw new InvalidDataException("Reader failure");
            Console.WriteLine($"Measured burst then idle with no ownership. Received={feed.Counts.Received}");
            timeout.Cancel();
            try { await reader; } catch (OperationCanceledException) { }
            return;
        }
        await Task.Delay(5);
    }
    await reader;
    throw new InvalidDataException("Missing live burst or idle interval");
}

if (args.Length != 3 || args[2] is not ("fixture" or "capture"))
    throw new ArgumentException("Expected game-directory feed.jsonl fixture|capture");
var game = new Game("test", "test", null, "test") { Folder = Path.GetFullPath(args[0]) };
if (AuthorizedGameDescriptor.Read(game) is not
    { Adapter: EventAdapter.Generic, LogEnvironment: "HB_GENERIC_EVENT_FEED", CompleteEffects: false, Effects.Length: 0 })
    throw new InvalidDataException("Descriptor rejected");

var live = new HashSet<long>();
var measured = new List<Emitter>();
int peak = 0;
long previous = 0;
foreach (var line in File.ReadLines(args[1]))
{
    if (line == "{\"HapticBridgeEpoch\":1}" && previous == 0) continue;
    if (line == "{\"HapticBridgeEffectsAlive\":1}") throw new InvalidDataException("Unexpected ownership marker");
    if (!AuthorizedEventFeed.TryDecodePacket(line, EventAdapter.Generic, 0, out var e, out long seq)
        || seq != ++previous || e.Category != Sound.Unknown || e.Discovery == null)
        throw new InvalidDataException($"Rejected packet {previous}");
    if (e.Phase == Phase.Start) live.Add(e.Instance);
    else if (!live.Contains(e.Instance)) throw new InvalidDataException("Missing Start");
    if (e.Phase == Phase.Stop) live.Remove(e.Instance);
    peak = Math.Max(peak, live.Count);
    if (e.Level > 0 && e.Spectrum != null) measured.Add(e);
    else if (e.Level > 0) throw new InvalidDataException("Missing measurement");
}
if (live.Count != 0 || measured.Count == 0) throw new InvalidDataException("Empty or unfinished trace");
if (args[2] == "fixture")
{
    var expected = new Dictionary<string, (int Band, int Side, int Count, double Level)> {
        ["fixture.left"] = (3, -1, 2, .177), ["fixture.low"] = (5, 1, 1, .088),
        ["fixture.high"] = (9, 1, 1, .177), ["fixture.short"] = (7, 1, 1, .177)
    };
    if (peak < 2 || measured.Any(e => e.Discovery?.Name == "fixture.never"))
        throw new InvalidDataException("Missing overlap or leaked shared source");
    foreach (var (name, target) in expected)
    {
        var rows = measured.Where(e => e.Discovery?.Name == name).ToList();
        if (rows.Select(e => e.Instance).Distinct().Count() != target.Count ||
            !rows.All(e => e.Pan * target.Side > .95 && e.Spectrum![target.Band] == e.Spectrum.Max()) ||
            Math.Abs(rows.Max(e => e.Level) - target.Level) > .025)
            throw new InvalidDataException(name);
    }
}
Console.WriteLine($"records={previous} measured={measured.Count} positioned={measured.Count(e => e.Position != null)} " +
    $"instances={measured.Select(e => e.Instance).Distinct().Count()} peakLive={peak} open={live.Count}");
