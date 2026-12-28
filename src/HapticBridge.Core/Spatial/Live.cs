using System.Text;
using System.Threading.Channels;

namespace HapticBridge.Core.Spatial;

public interface ILiveEventFeed
{
    ReadOnlySpan<Emitter> Drain();
}

public abstract class LiveEventFeed : ILiveEventFeed
{
    private readonly Channel<Emitter> queue;
    private readonly Emitter[] batch = new Emitter[16];
    private int received, rejected, dropped;
    public (int Received, int Rejected, int Dropped) Counts =>
        (Volatile.Read(ref received), Volatile.Read(ref rejected), Volatile.Read(ref dropped));
    protected LiveEventFeed() => queue = Channel.CreateBounded<Emitter>(
        new BoundedChannelOptions(16) { FullMode = BoundedChannelFullMode.DropOldest, SingleWriter = true },
        _ => Interlocked.Increment(ref dropped));
    protected abstract bool Decode(string text, long sequence, long observedAt, out Emitter emitter);
    protected virtual void ResetDecoder() { }

    public ReadOnlySpan<Emitter> Drain()
    {
        int count = 0;
        while (count < batch.Length && queue.Reader.TryRead(out var item)) batch[count++] = item;
        return batch.AsSpan(0, count);
    }

    // The server may create its log after the client starts. Tail only new lines,
    // bound both individual lines and unread file backlog, and tolerate rotation.
    public async Task Follow(string path, CancellationToken stop)
    {
        string fullPath = Path.GetFullPath(path);
        while (!File.Exists(fullPath)) await Task.Delay(50, stop);
        Files.PlainDirectory(Path.GetDirectoryName(fullPath)!);
        if (new FileInfo(fullPath).LinkTarget != null) throw new IOException("Linked event logs are not supported.");
        using var file = new FileStream(fullPath, FileMode.Open, FileAccess.Read,
            FileShare.ReadWrite | FileShare.Delete);
        file.Seek(0, SeekOrigin.End);
        var bytes = new byte[4096];
        var line = new StringBuilder(512);
        bool overflow = false;
        long sequence = 0;
        while (true)
        {
            await Task.Delay(10, stop);
            if (file.Length < file.Position)
            {
                file.Position = 0;
                ResetDecoder();
                while (queue.Reader.TryRead(out _)) { }
                line.Clear();
                overflow = false;
            }
            if (file.Length - file.Position > 65536)
            {
                file.Position = file.Length;
                while (queue.Reader.TryRead(out _)) { }
                line.Clear();
                overflow = false;
            }
            int count = await file.ReadAsync(bytes.AsMemory(), stop);
            for (int i = 0; i < count; i++)
            {
                if (bytes[i] != (byte)'\n')
                {
                    if (line.Length < 2048) line.Append((char)bytes[i]);
                    else overflow = true;
                    continue;
                }
                string text = overflow ? string.Empty : line.ToString().TrimEnd('\r');
                line.Clear();
                overflow = false;
                if (Decode(text, sequence + 1, Environment.TickCount64, out var emitter))
                {
                    sequence++;
                    Interlocked.Increment(ref received);
                    queue.Writer.TryWrite(emitter);
                }
                else Interlocked.Increment(ref rejected);
            }
        }
    }
}

public sealed class LiveDig : LiveEventFeed
{
    public static bool TryParseLine(string text, long sequence, long observedAt, out Emitter emitter)
    {
        emitter = default;
        if (!text.Contains("ACTION[Server]", StringComparison.OrdinalIgnoreCase)) return false;
        return DigAdapter.TryParseLive(text, sequence, observedAt, out emitter);
    }
    protected override bool Decode(string text, long sequence, long observedAt, out Emitter emitter) =>
        TryParseLine(text, sequence, observedAt, out emitter);
}

public sealed class NativePriority
{
    private long until = long.MinValue;
    public bool Active(long now) => now < until;
    public bool Observe(ReadOnlySpan<short> samples, long now)
    {
        foreach (short sample in samples)
            if (sample > 8 || sample < -8) { until = now + 300; break; }
        return Active(now);
    }
}

// WASAPI may stop returning packets for a silent game. Keep an event and its release
// audible to the haptic sink even then, without feeding silence to the listening stream.
public sealed class EventClock(ILiveEventFeed? feed, EventClock.Block render, int tailMilliseconds = 350)
{
    public delegate void Block(ReadOnlySpan<short> input, ReadOnlySpan<Emitter> events, long now);
    private readonly short[] silence = new short[480];
    private long lastAudio = long.MinValue, tail;
    private int rendering;
    public static int TailFor(SpatialProfile? profile) => Math.Clamp(
        100 + (int)Math.Ceiling(12 * (profile?.Graph?.Routes.Max(r => r.ReleaseMs) ?? 16)), 350, 3200);

    public void Submit(ReadOnlySpan<short> input, long now)
    {
        if (feed == null) { render(input, [], now); return; }
        Volatile.Write(ref lastAudio, now);
        Dispatch(input, now, false);
    }

    public void Tick(long now)
    {
        if (feed == null || Volatile.Read(ref lastAudio) > now - 15) return;
        Dispatch(silence, now, true);
    }

    private void Dispatch(ReadOnlySpan<short> input, long now, bool synthetic)
    {
        // Neither producer may wait for the other on the audio path.
        if (Interlocked.Exchange(ref rendering, 1) != 0) return;
        try
        {
            if (synthetic && Volatile.Read(ref lastAudio) > now - 15) return;
            var events = feed!.Drain();
            foreach (var e in events)
                if (e.Level > 0) tail = now + Math.Clamp(tailMilliseconds, 350, 3200);
            if (!synthetic || events.Length > 0 || now < tail) render(input, events, now);
        }
        finally { Volatile.Write(ref rendering, 0); }
    }

    public async Task Run(CancellationToken stop)
    {
        if (feed == null) return;
        using var timer = new PeriodicTimer(TimeSpan.FromMilliseconds(5));
        try
        {
            while (await timer.WaitForNextTickAsync(stop).ConfigureAwait(false)) Tick(Environment.TickCount64);
        }
        catch (OperationCanceledException) when (stop.IsCancellationRequested) { }
    }
}
