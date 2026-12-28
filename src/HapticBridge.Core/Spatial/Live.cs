using System.Text;

namespace HapticBridge.Core.Spatial;

public interface ILiveEventFeed
{
    ReadOnlySpan<Emitter> Drain();
}

public abstract class LiveEventFeed : ILiveEventFeed
{
    // Keep lifecycle messages under ordinary update pressure. The tailer
    // owns this bounded queue; the audio callback never waits for it.
    private const int Capacity = 64;
    private readonly object gate = new();
    private readonly List<Emitter> queue = new(Capacity);
    private readonly Emitter[] batch = new Emitter[32];
    private int received, rejected, dropped, coalesced, reconnects;
    public int Reconnects => Volatile.Read(ref reconnects);
    private long audioDropped, audioDeferred, sequenceGaps, staleEvents;
    public long AudioDropped => Interlocked.Read(ref audioDropped);
    public long AudioDeferred => Interlocked.Read(ref audioDeferred);
    public long SequenceGaps => Interlocked.Read(ref sequenceGaps);
    public long StaleEvents => Interlocked.Read(ref staleEvents);
    internal void AudioDrop() => Interlocked.Increment(ref audioDropped);
    internal void AudioDefer() => Interlocked.Increment(ref audioDeferred);
    internal void Stale() => Interlocked.Increment(ref staleEvents);
    protected void SequenceGap(long count) => Interlocked.Add(ref sequenceGaps, count);
    public (int Received, int Rejected, int Dropped) Counts =>
        (Volatile.Read(ref received), Volatile.Read(ref rejected), Volatile.Read(ref dropped));
    public int Coalesced => Volatile.Read(ref coalesced);
    protected abstract bool Decode(string text, long sequence, long observedAt, out Emitter emitter);
    protected virtual void ResetDecoder() { }

    public ReadOnlySpan<Emitter> Drain()
    {
        if(!Monitor.TryEnter(gate))return [];
        try
        {
            int count=Math.Min(batch.Length,queue.Count);
            queue.CopyTo(0,batch,0,count);
            queue.RemoveRange(0,count);
            return batch.AsSpan(0,count);
        }
        finally {Monitor.Exit(gate);}
    }

    protected void Enqueue(Emitter item)
    {
        lock(gate)
        {
            // Coalesce only consecutive pending updates of the same identity.
            // Preserve the Start phase while retaining the latest position.
            if(item.Phase is Phase.Update or Phase.Start)
                for(int i=queue.Count-1;i>=0;i--)
                {
                    var previous=queue[i];
                    if(previous.Instance!=item.Instance || previous.Provenance!=item.Provenance || previous.Generation!=item.Generation)continue;
                    if(previous.Id==item.Id && previous.Phase is Phase.Start or Phase.Update &&
                        previous.Milliseconds<=item.Milliseconds)
                    {
                        queue[i]=item with {Phase=item.Phase==Phase.Start || previous.Phase==Phase.Start ? Phase.Start : Phase.Update};
                        Interlocked.Increment(ref coalesced);
                        return;
                    }
                    break;
                }
            if(queue.Count==Capacity)
            {
                if(item.Phase==Phase.Update){Interlocked.Increment(ref dropped);return;}
                int index=queue.FindIndex(e=>e.Phase==Phase.Update);
                if(index<0 && item.Phase==Phase.Stop)index=queue.FindIndex(e=>e.Phase==Phase.Start);
                if(index<0){Interlocked.Increment(ref dropped);return;}
                queue.RemoveAt(index);
                Interlocked.Increment(ref dropped);
            }
            queue.Add(item);
        }
    }

    private void DiscardPending()
    {
        lock(gate){Interlocked.Add(ref dropped,queue.Count);queue.Clear();}
    }

    // The server may create its log after the client starts. Tail only new lines,
    // bound both individual lines and unread file backlog, and tolerate rotation.
    public async Task Follow(string path, CancellationToken stop)
    {
        string fullPath = Path.GetFullPath(path);
        string directory = Path.GetDirectoryName(fullPath)!;
        Files.PlainDirectory(directory);
        var bytes = new byte[4096];
        var boundary = new byte[64];
        var probe = new byte[64];
        var line = new StringBuilder(512);
        bool overflow = false, initialized = false, missing = false;
        long sequence = 0, position = 0, generation = 0;
        int boundaryLength = 0, changed = 0;
        using var watcher = new FileSystemWatcher(directory, Path.GetFileName(fullPath))
        { NotifyFilter = NotifyFilters.FileName };
        watcher.Created += (_, _) => Interlocked.Exchange(ref changed, 1);
        watcher.Deleted += (_, _) => Interlocked.Exchange(ref changed, 1);
        watcher.Renamed += (_, _) => Interlocked.Exchange(ref changed, 1);
        watcher.Error += (_, _) => Interlocked.Exchange(ref changed, 1);
        watcher.EnableRaisingEvents = true;
        while (true)
        {
            stop.ThrowIfCancellationRequested();
            FileStream? opened = null;
            try
            {
                Files.PlainDirectory(directory);
                var info = new FileInfo(fullPath);
                if (info.LinkTarget != null || (info.Exists && (info.Attributes & FileAttributes.ReparsePoint) != 0))
                    throw new InvalidDataException("Linked event logs are not supported.");
                opened = new FileStream(fullPath, FileMode.Open, FileAccess.Read,
                    FileShare.ReadWrite | FileShare.Delete, 4096, FileOptions.Asynchronous);
            }
            catch (FileNotFoundException) { missing = true; }
            catch (DirectoryNotFoundException) { missing = true; }
            // A Windows producer can temporarily open the file exclusively.
            // Retain the cursor and retry; a changed checkpoint detects rotation.
            catch (IOException) { }
            if (opened == null) { await Task.Delay(50, stop); continue; }
            using (var file = opened)
            {
                bool replaced = Interlocked.Exchange(ref changed, 0) != 0 || missing;
                if (initialized && !replaced && file.Length >= position && boundaryLength > 0)
                {
                    file.Position = position - boundaryLength;
                    int n = await file.ReadAtLeastAsync(probe.AsMemory(0, boundaryLength), boundaryLength, false, stop);
                    replaced = n != boundaryLength || !probe.AsSpan(0, n).SequenceEqual(boundary.AsSpan(0, boundaryLength));
                }
                if (!initialized)
                {
                    // Do not replay historical logs. If we waited for a new
                    // file, accept its first bounded records instead.
                    position = missing ? 0 : file.Length;
                    initialized = true;
                }
                else if (replaced || file.Length < position)
                {
                    position = 0;
                    ResetDecoder(); DiscardPending();
                    generation++; Interlocked.Increment(ref reconnects);
                    line.Clear(); overflow = false;
                }
                missing = false;
                if (file.Length - position > 65536)
                {
                    position = file.Length;
                    DiscardPending(); line.Clear(); overflow = false;
                }
                file.Position = position;
                int count = await file.ReadAsync(bytes.AsMemory(), stop);
                position += count;
                // Keep a checkpoint of bytes already consumed. Reopening the
                // pathname avoids a detached file descriptor after rotation;
                // the checkpoint also catches truncate-and-rewrite.
                boundaryLength = (int)Math.Min(position, boundary.Length);
                file.Position = position - boundaryLength;
                boundaryLength = await file.ReadAtLeastAsync(boundary.AsMemory(0, boundaryLength), boundaryLength, false, stop);
                for (int i = 0; i < count; i++)
                {
                    if (bytes[i] != (byte)'\n')
                    {
                        if (line.Length < 2048) line.Append((char)bytes[i]);
                        else overflow = true;
                        continue;
                    }
                    string record = overflow ? string.Empty : line.ToString().TrimEnd('\r');
                    line.Clear(); overflow = false;
                    if (Decode(record, sequence + 1, Environment.TickCount64, out var emitter))
                    {
                        sequence++; Interlocked.Increment(ref received);
                        Enqueue(emitter with { Generation = generation });
                    }
                    else Interlocked.Increment(ref rejected);
                }
            }
            await Task.Delay(10, stop);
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
    private int rendering, producer, droppedAudio, deferredAudio;
    // Single capture producer, serialized rendering consumer. The slots are
    // allocated once; the capture thread never waits for a synthetic tick.
    private const int AudioCapacity = 8;
    private readonly short[][] pending = Enumerable.Range(0, AudioCapacity).Select(_ => new short[480]).ToArray();
    private readonly long[] stamps = new long[AudioCapacity];
    private int writeIndex, readIndex;
    private long lastRender = long.MinValue;
    public int DroppedAudioBlocks => Volatile.Read(ref droppedAudio);
    public int DeferredAudioBlocks => Volatile.Read(ref deferredAudio);
    public static int TailFor(SpatialProfile? profile) => Math.Clamp(
        100 + (int)Math.Ceiling(12 * (profile?.Graph?.Routes.Max(r => r.ReleaseMs) ?? 16)), 350, 3200);

    public void Submit(ReadOnlySpan<short> input, long now)
    {
        if (feed == null) { render(input, [], now); return; }
        if (input.Length != 480) throw new ArgumentException("Expected 240 frames", nameof(input));
        Volatile.Write(ref lastAudio, now);
        if (Interlocked.Exchange(ref producer, 1) != 0)
        { DropAudio(); return; }
        try
        {
            int write = writeIndex;
            if (unchecked(write - Volatile.Read(ref readIndex)) >= AudioCapacity)
            { DropAudio(); return; }
            int slot = write & (AudioCapacity - 1);
            input.CopyTo(pending[slot]); stamps[slot] = now;
            Volatile.Write(ref writeIndex, unchecked(write + 1));
        }
        finally { Volatile.Write(ref producer, 0); }
        if (!Dispatch(now, false))
        { Interlocked.Increment(ref deferredAudio); (feed as LiveEventFeed)?.AudioDefer(); }
    }

    public void Tick(long now)
    {
        if (feed == null) return;
        Dispatch(now, true);
    }

    private bool Dispatch(long now, bool synthetic)
    {
        if (Interlocked.Exchange(ref rendering, 1) != 0) return false;
        try
        {
            bool rendered = false;
            // Drain bounded backlog first; a synthetic render must never
            // replace a queued real capture block.
            for (int i = 0; i < AudioCapacity; i++)
            {
                int read = readIndex;
                if (read == Volatile.Read(ref writeIndex)) break;
                int slot = read & (AudioCapacity - 1);
                long stamp = stamps[slot];
                if (now - stamp > 100) DropAudio();
                else
                {
                    Render(pending[slot], Math.Max(now, stamp), false);
                    rendered = true;
                }
                Volatile.Write(ref readIndex, unchecked(read + 1));
            }
            if (synthetic && !rendered && Volatile.Read(ref lastAudio) <= now - 15)
                Render(silence, now, true);
            return true;
        }
        finally { Volatile.Write(ref rendering, 0); }
    }

    private void DropAudio()
    { Interlocked.Increment(ref droppedAudio); (feed as LiveEventFeed)?.AudioDrop(); }

    private void Render(ReadOnlySpan<short> input, long now, bool synthetic)
    {
        now = Math.Max(now, lastRender);
        var events = feed!.Drain();
        // A producer may enqueue while the capture callback is acquiring
        // ownership. The receipt clock is local to this process.
        if (feed is LiveEventFeed)
            foreach (var e in events) now = Math.Max(now, e.Milliseconds);
        foreach (var e in events)
        {
            if (e.Milliseconds < now - 100) (feed as LiveEventFeed)?.Stale();
            else if (e.Level > 0) tail = now + Math.Clamp(tailMilliseconds, 350, 3200);
        }
        if (!synthetic || events.Length > 0 || now < tail)
        {
            render(input, events, now);
            lastRender = now;
        }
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
