using System.Text;
using System.Buffers.Text;

namespace HapticBridge.Core.Spatial;

public interface ILiveEventFeed
{
    ReadOnlySpan<Emitter> Drain();
}

// Wire-level observations received and decoded in the current connected
// file generation. These counters are not adapter/runtime attestation,
// gameplay qualification, renderer output or physical actuator evidence.
public readonly record struct FeedGenerationEvidence(long Generation,bool Connected,long MetadataRecords,
    long PositiveSpectrumRecords,long LastMetadataReceipt,long LastSpectrumReceipt);

public abstract class LiveEventFeed : ILiveEventFeed
{
    // Keep lifecycle messages under ordinary update pressure. The tailer
    // owns this bounded queue; the audio callback never waits for it.
    private const int Capacity = 64;
    private readonly object gate = new();
    private readonly List<Emitter> queue = new(Capacity);
    private readonly Emitter[] batch = new Emitter[32];
    private int received, rejected, dropped, coalesced, reconnects;
    private int connected, generationReceived;
    private long lastReceipt = long.MinValue, lastEffectsHeartbeat = long.MinValue, feedGeneration;
    internal long FeedGeneration=>Interlocked.Read(ref feedGeneration);
    private readonly object evidenceGate=new();
    private FeedGenerationEvidence generationEvidence=new(0,false,0,0,long.MinValue,long.MinValue);
    private void ResetEvidence()
    {
        lock(evidenceGate)generationEvidence=new(FeedGeneration,false,0,0,long.MinValue,long.MinValue);
    }
    private void RecordEvidence(Emitter emitter)
    {
        // A valid authorized lifecycle Start/Update provides source identity
        // metadata even when opaque, but a terminal or legacy cue does not
        // establish middleware activity. Positive valid spectral power is a
        // distinct observed field, not a guarantee of isolated origin.
        if(this is not AuthorizedEventFeed||emitter.Phase is not (Phase.Start or Phase.Update))return;
        lock(evidenceGate)
        {
            bool spectral=emitter.Level>0&&EventSpectrum.Valid(emitter.Spectrum);
            generationEvidence=generationEvidence with {
                MetadataRecords=generationEvidence.MetadataRecords+1,
                LastMetadataReceipt=emitter.Milliseconds,
                PositiveSpectrumRecords=generationEvidence.PositiveSpectrumRecords+(spectral?1:0),
                LastSpectrumReceipt=spectral?emitter.Milliseconds:generationEvidence.LastSpectrumReceipt
            };
        }
    }
    // Only the background tailer and UI snapshot use this small dedicated
    // lock. The renderer's Drain and real-time ownership check never use it.
    public FeedGenerationEvidence Evidence
    {
        get
        {
            lock(evidenceGate)
            {
                long generation=FeedGeneration;bool connected=IsConnected;
                return connected&&generationEvidence.Generation==generation?generationEvidence with {Connected=true}:
                    new(generation,connected,0,0,long.MinValue,long.MinValue);
            }
        }
    }
    public bool IsConnected => Volatile.Read(ref connected)!=0;
    public bool HasReceivedInGeneration => IsConnected && Volatile.Read(ref generationReceived)!=0;
    public long LastReceipt => Interlocked.Read(ref lastReceipt);
    public bool EffectsAlive(long now)
    {
        if(!IsConnected)return false;
        if(this is AuthorizedEventFeed {Policy:EngineFeedPolicy.PartialIsolated} partial)return partial.PartialAlive(now);
        if(this is AuthorizedEventFeed {Policy:EngineFeedPolicy.ObserveOnly})return false;
        long stamp=Interlocked.Read(ref lastEffectsHeartbeat);
        return stamp!=long.MinValue && stamp<=now && now-stamp<=750;
    }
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
    protected virtual void EndDecoder() { }

    public ReadOnlySpan<Emitter> Drain()
    {
        if(!Monitor.TryEnter(gate))return [];
        try
        {
            int count=0;
            for (int index=0;index<queue.Count && count<batch.Length;)
            {
                Emitter current=queue[index];
                // A short, measured impact may start and stop inside a file
                // polling interval. Give its queued evidence one 5 ms render
                // block before applying the corresponding Stop. Never replay
                // more than one transient record per instance per drain.
                bool deferred=false;
                if(IsTransient(current))
                    for(int b=0;b<count;b++)
                        if(SameInstance(batch[b],current)){deferred=true;break;}
                if(deferred)
                {
                    // A following Start may belong to a *sequential* source.
                    // Let the measured attack render once, but do not pass
                    // the earlier terminal and manufacture an overlap.
                    // Genuine concurrent Starts before this Stop are still
                    // in the batch. Other deferred updates retain the old
                    // bounded scan/coalescing behavior.
                    if(current.Phase==Phase.Stop)break;
                    index++;continue;
                }
                batch[count++]=current;queue.RemoveAt(index);
            }
            return batch.AsSpan(0,count);
        }
        finally {Monitor.Exit(gate);}
    }

    private static bool IsTransient(Emitter item) => item.Category is Sound.Impact or Sound.Dig ||
        item.Category==Sound.Unknown&&item.Discovery!=null; // preserve measured unknown attacks until offline classification
    private static bool SameInstance(Emitter a, Emitter b) => a.Instance==b.Instance && a.Provenance==b.Provenance && a.Generation==b.Generation;

    protected bool Enqueue(Emitter item)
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
                    if(previous.Id==item.Id && previous.Category==item.Category&&previous.Discovery==item.Discovery&&
                        (previous.Attribution==null)==(item.Attribution==null)&&previous.Phase is Phase.Start or Phase.Update &&
                        previous.Milliseconds<=item.Milliseconds)
                    {
                        // Keep the physically measured peak of a pending
                        // short impact, not the final near-zero release. Do
                        // not renew its receipt time or invent a new level.
                        Emitter evidence=IsTransient(item)&&item.Milliseconds-previous.Milliseconds<=100&&previous.Level>item.Level?previous:item;
                        queue[i]=evidence with {Attribution=item.Attribution,Coalesced=true,Phase=item.Phase==Phase.Start || previous.Phase==Phase.Start ? Phase.Start : Phase.Update};
                        Interlocked.Increment(ref coalesced);
                        return true;
                    }
                    break;
                }
            if(queue.Count==Capacity)
            {
                if(item.Phase==Phase.Update){item.Attribution?.Lease.Revoke();Interlocked.Increment(ref dropped);return false;}
                int index=queue.FindIndex(e=>e.Phase==Phase.Update&&e.Category is Sound.Unknown or Sound.Dialogue or Sound.Music or Sound.Ui);
                if(index<0)index=queue.FindIndex(e=>e.Phase==Phase.Update);
                if(index<0 && item.Phase==Phase.Stop)index=queue.FindIndex(e=>e.Phase==Phase.Start);
                if(index<0){item.Attribution?.Lease.Revoke();Interlocked.Increment(ref dropped);return false;}
                queue[index].Attribution?.Lease.Revoke();
                queue.RemoveAt(index);
                Interlocked.Increment(ref dropped);
            }
            queue.Add(item);return true;
        }
    }

    private void DiscardPending()
    {
        lock(gate){Interlocked.Add(ref dropped,queue.Count);queue.Clear();}
    }

    // Optional first JSONL record for a writer-owned bounded rolling log.
    // Its generation changes even when an in-place rewrite happens to leave
    // identical bytes at the consumer's old boundary.
    private static long? ReadEpoch(FileStream file,byte[] buffer)
    {
        file.Position=0;
        int count=file.ReadAtLeast(buffer.AsSpan(),buffer.Length,false);
        var data=buffer.AsSpan(0,count);
        int end=data.IndexOf((byte)'\n');
        if(end<0)return null;
        data=data[..end];
        if(data.Length>0&&data[^1]==(byte)'\r')data=data[..^1];
        ReadOnlySpan<byte> prefix="{\"HapticBridgeEpoch\":"u8;
        if(data.Length<=prefix.Length+1||!data.StartsWith(prefix)||data[^1]!=(byte)'}')return null;
        var number=data[prefix.Length..^1];
        return Utf8Parser.TryParse(number,out long epoch,out int consumed)&&consumed==number.Length&&epoch>0?epoch:null;
    }

    private static bool IsEpochRecord(string record)
    {
        const string prefix="{\"HapticBridgeEpoch\":";
        return record.StartsWith(prefix,StringComparison.Ordinal)&&record.EndsWith('}')&&
            long.TryParse(record.AsSpan(prefix.Length,record.Length-prefix.Length-1),
                System.Globalization.NumberStyles.None,System.Globalization.CultureInfo.InvariantCulture,out long epoch)&&epoch>0;
    }

    // The server may create its log after the client starts. Tail only new lines,
    // bound both individual lines and unread file backlog, and tolerate rotation.
    public Task Follow(string path,CancellationToken stop)=>FollowCore(path,stop,false);

    // Only for the app's exclusive freshly generated exporter log, prepared
    // before starting the authorized executable. Do not replay a file that
    // already existed when the caller asked to attach.
    public Task FollowNew(string path,CancellationToken stop)
    {
        var file=new FileInfo(Path.GetFullPath(path));
        Files.PlainDirectory(file.DirectoryName!);
        if(file.Exists||Directory.Exists(file.FullName)||file.LinkTarget!=null)throw new IOException("A newly generated event log must not already exist.");
        return FollowCore(file.FullName,stop,true);
    }

    private async Task FollowCore(string path, CancellationToken stop,bool fresh)
    {
        // Start on the background worker even when invoked from the UI.
        await Task.Delay(1,stop).ConfigureAwait(false);
        ResetEvidence();
        string fullPath = Path.GetFullPath(path);
        string directory = Path.GetDirectoryName(fullPath)!;
        Files.PlainDirectory(directory);
        var bytes = new byte[4096];
        var discardBytes = new byte[65536];
        var boundary = new byte[64];
        var probe = new byte[64];
        var epochBytes=new byte[48];
        long? epoch=null;
        var line = new StringBuilder(512);
        bool overflow = false, initialized = false, missing = false,discardBacklogLine=false;
        long sequence = 0, position = 0, generation = 0, nextIdentityCheck=0;
        int boundaryLength = 0,dirty=1;
        string? identity=null;
        FileStream? file=null;
        using var watcher = new FileSystemWatcher(directory,Path.GetFileName(fullPath))
        {NotifyFilter=NotifyFilters.FileName};
        watcher.Created+=(_,_)=>Interlocked.Exchange(ref dirty,1);
        watcher.Deleted+=(_,_)=>Interlocked.Exchange(ref dirty,1);
        watcher.Renamed+=(_,_)=>Interlocked.Exchange(ref dirty,1);
        watcher.Error+=(_,_)=>Interlocked.Exchange(ref dirty,1);
        watcher.EnableRaisingEvents=true;
        void Reset()
        {
            position=0;boundaryLength=0;ResetDecoder();DiscardPending();
            generation++;Interlocked.Increment(ref feedGeneration);ResetEvidence();Interlocked.Increment(ref reconnects);line.Clear();overflow=false;discardBacklogLine=false;
            Volatile.Write(ref generationReceived,0);Interlocked.Exchange(ref lastReceipt,long.MinValue);Interlocked.Exchange(ref lastEffectsHeartbeat,long.MinValue);
        }
        void SkipHistory(FileStream current,long end)
        {
            position=end;boundaryLength=(int)Math.Min(position,boundary.Length);
            current.Position=position-boundaryLength;
            boundaryLength=current.ReadAtLeast(boundary.AsSpan(0,boundaryLength),boundaryLength,false);
            overflow=boundaryLength>0&&boundary[boundaryLength-1]!=(byte)'\n';
        }
        // Record only bytes actually read, even while continuing a
        // skipped partial record. Do not re-read a concurrently rewritten
        // checkpoint or accidentally consume records beyond its newline.
        void AdvanceCheckpoint(byte[] data,int count)
        {
            position+=count;
            if(count==0)return;
            int append=Math.Min(count,boundary.Length);
            int retain=Math.Min(boundaryLength,boundary.Length-append);
            Array.Copy(boundary,boundaryLength-retain,boundary,0,retain);
            Array.Copy(data,count-append,boundary,retain,append);
            boundaryLength=retain+append;
        }
        try
        {
            while(true)
            {
                stop.ThrowIfCancellationRequested();
                long now=Environment.TickCount64;
                if(file==null || Interlocked.Exchange(ref dirty,0)!=0 || now>=nextIdentityCheck)
                {
                    nextIdentityCheck=now+250;
                    FileStream? candidate=null;
                    try
                    {
                        // Same underlying identity retains the open handle.
                        // Watcher is only a wake hint; a periodic check handles
                        // missed notifications. Disable FileStream read buffering
                        // so the checkpoint really observes in-place rewrites.
                        candidate=Files.OpenScopedRead(directory,fullPath,FileShare.ReadWrite|FileShare.Delete,bufferSize:1);
                        string currentIdentity=Files.FileIdentity(candidate);
                        if(file==null || identity!=currentIdentity)
                        {
                            file?.Dispose();file=candidate;candidate=null;
                            if(!initialized)
                            {
                                if(!missing&&!fresh)SkipHistory(file,file.Length);
                                initialized=true;
                            }
                            else if(missing || identity!=currentIdentity)Reset();
                            identity=currentIdentity;
                            epoch=ReadEpoch(file,epochBytes);
                        }
                        missing=false;Volatile.Write(ref connected,1);
                    }
                    catch(FileNotFoundException){file?.Dispose();file=null;missing=true;}
                    catch(DirectoryNotFoundException){file?.Dispose();file=null;missing=true;}
                    catch(IOException)
                    {
                        // The producer may be replacing/exclusively opening
                        // its file. Never continue replay from a detached handle.
                        file?.Dispose();file=null;missing=true;
                    }
                    finally{candidate?.Dispose();}
                }
                if(file==null){if(Interlocked.Exchange(ref connected,0)!=0)Reset();await Task.Delay(50,stop).ConfigureAwait(false);continue;}
                if(epoch.HasValue||position<epochBytes.Length)
                {
                    long? currentEpoch=ReadEpoch(file,epochBytes);
                    if(currentEpoch.HasValue&&currentEpoch!=epoch)
                    {
                        if(position>0)Reset();
                        epoch=currentEpoch;
                    }
                }
                if(file.Length<position)Reset();
                else if(boundaryLength>0)
                {
                    file.Position=position-boundaryLength;
                    int n=file.ReadAtLeast(probe.AsSpan(0,boundaryLength),boundaryLength,false);
                    if(n!=boundaryLength||!probe.AsSpan(0,n).SequenceEqual(boundary.AsSpan(0,boundaryLength)))Reset();
                }
                // Snapshot the backlog boundary before publishing a new
                // generation. A fresh Start appended in response to Reset
                // belongs to the new generation and must not be skipped.
                long backlogEnd=file.Length;
                if(backlogEnd-position>65536)
                {
                    if(discardBacklogLine)
                    {
                        // A producer may have been halfway through a large
                        // append at the first skip. Finish discarding only
                        // that known partial record, in bounded chunks. A
                        // second wholesale skip could swallow a fresh Start
                        // appended after the already-published reset.
                        file.Position=position;
                        int n=file.Read(discardBytes,0,(int)Math.Min(discardBytes.Length,backlogEnd-position));
                        int newline=discardBytes.AsSpan(0,n).IndexOf((byte)'\n');
                        AdvanceCheckpoint(discardBytes,newline<0?n:newline+1);
                        if(newline>=0){discardBacklogLine=false;overflow=false;line.Clear();}
                        await Task.Delay(10,stop).ConfigureAwait(false);continue;
                    }
                    Reset();SkipHistory(file,backlogEnd);discardBacklogLine=overflow;
                }
                file.Position=position;
                int count=file.Read(bytes,0,bytes.Length);
                // A producer can rotate after our first identity/header
                // probe. Discard the raced batch rather than enqueue it
                // with an old generation. Legacy logs avoid the extra read.
                if(epoch.HasValue||position==0&&count>0)
                {
                    long? after=ReadEpoch(file,epochBytes);
                    if(after!=epoch)
                    {
                        Reset();epoch=after;
                        await Task.Delay(10,stop).ConfigureAwait(false);continue;
                    }
                }
                AdvanceCheckpoint(bytes,count);
                for(int i=0;i<count;i++)
                {
                    if(bytes[i]!=(byte)'\n')
                    {
                        if(line.Length<2048)line.Append((char)bytes[i]);else overflow=true;
                        continue;
                    }
                    string record=overflow?string.Empty:line.ToString().TrimEnd('\r');
                    line.Clear();overflow=false;discardBacklogLine=false;
                    if(IsEpochRecord(record))continue;
                    long receivedAt=Environment.TickCount64;
                    if(this is AuthorizedEventFeed authorized)
                    {
                        if(record=="{\"HapticBridgeEffectsAlive\":1}")
                        {
                            if(authorized.Policy==EngineFeedPolicy.CompleteExporter)Interlocked.Exchange(ref lastEffectsHeartbeat,receivedAt);
                            else Interlocked.Increment(ref rejected);
                            continue;
                        }
                        if(authorized.TryRuntimeHealth(record,fresh,receivedAt,DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()))continue;
                    }
                    if(Decode(record,sequence+1,receivedAt,out var emitter))
                    {
                        sequence++;Interlocked.Exchange(ref lastReceipt,emitter.Milliseconds);
                        RecordEvidence(emitter);
                        if(Enqueue(emitter with {Generation=generation}))
                            (this as AuthorizedEventFeed)?.NoteMeasurement(emitter,fresh);
                        // Observers can drain immediately after seeing the
                        // receipt. Publish it only after the queue decision.
                        Volatile.Write(ref generationReceived,1);
                        Interlocked.Increment(ref received);
                    }
                    else Interlocked.Increment(ref rejected);
                }
                await Task.Delay(10,stop).ConfigureAwait(false);
            }
        }
        finally{Volatile.Write(ref connected,0);EndDecoder();file?.Dispose();}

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
public sealed class EventClock(ILiveEventFeed? feed, EventClock.OwnedBlock render, int tailMilliseconds = 350, bool preferEffects = false, Action? reset = null)
{
    public delegate void Block(ReadOnlySpan<short> input, ReadOnlySpan<Emitter> events, long now);
    // One authoritative heartbeat decision per serialized render block. Do
    // not re-read an asynchronously changing heartbeat inside the callback.
    public delegate void OwnedBlock(ReadOnlySpan<short> input, ReadOnlySpan<Emitter> events, long now,bool engineOwned);
    public EventClock(ILiveEventFeed? feed,Block render,int tailMilliseconds=350,bool preferEffects=false,Action? reset=null)
        :this(feed,(input,events,now,_)=>render(input,events,now),tailMilliseconds,preferEffects,reset){}
    private readonly short[] silence = new short[480];
    private long lastAudio = long.MinValue, tail;
    private bool usingEffects;
    private int rendering, producer, droppedAudio, deferredAudio;
    // Single capture producer, serialized rendering consumer. The slots are
    // allocated once; the capture thread never waits for a synthetic tick.
    private const int AudioCapacity = 8;
    private readonly short[][] pending = Enumerable.Range(0, AudioCapacity).Select(_ => new short[480]).ToArray();
    private readonly long[] stamps = new long[AudioCapacity];
    private int writeIndex, readIndex;
    private long lastRender = long.MinValue, lastGeneration;
    public int DroppedAudioBlocks => Volatile.Read(ref droppedAudio);
    public int DeferredAudioBlocks => Volatile.Read(ref deferredAudio);
    public static int TailFor(SpatialProfile? profile) => Math.Clamp(
        100 + (int)Math.Ceiling(12 * (profile?.Graph?.Routes.Max(r => r.ReleaseMs) ?? 16)), 350, 3200);

    public void Submit(ReadOnlySpan<short> input, long now)
    {
        if (feed == null) { render(input, [], now,false); return; }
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
        bool effectsOnly=preferEffects && feed is AuthorizedEventFeed authorized && authorized.EffectsAlive(now);
        long generation=(feed as LiveEventFeed)?.FeedGeneration??0;
        // Drain can race a producer resetting the file generation. Never
        // pass a retired generation's data into the reset renderer.
        if(feed is LiveEventFeed)
            foreach(var e in events)if(e.Generation!=generation){events=[];break;}
        bool routeChanged=effectsOnly!=usingEffects || generation!=lastGeneration;
        if(routeChanged)
        {
            usingEffects=effectsOnly;lastGeneration=generation;reset?.Invoke();
        }
        // Even without stereo or recent event tails, ownership expiry or a
        // generation replacement must explicitly clear stale output and
        // reset the renderer. There is no inference/IO on this callback.
        if (!synthetic || events.Length > 0 || now < tail || routeChanged)
        {
            render(effectsOnly ? silence : input, events, now,effectsOnly);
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
