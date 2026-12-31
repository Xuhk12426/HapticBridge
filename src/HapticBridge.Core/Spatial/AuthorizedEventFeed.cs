using System.Numerics;
using System.Text;
using System.Text.Json;
using System.Threading.Channels;

namespace HapticBridge.Core.Spatial;

// Adapter labels identify an explicitly selected developer feed. They do not
// attest the producer's identity or prove actual vendor SDK integration.
public enum EventAdapter { Generic, FmodStudio, Wwise, OpenAL, FmodEx }
// A reusable runtime with incomplete coverage cannot claim complete exporter
// ownership. Partial playback is an explicit host-session choice, never a
// property of an imported profile or game-supplied descriptor.
public enum EngineFeedPolicy { ObserveOnly, CompleteExporter, PartialIsolated }
public sealed record EventPacket(int Version, EventAdapter Adapter, long Sequence, string Id, long Instance,
    Phase Phase, Sound Category, double Level, double Confidence, double? Pan = null,
    float[]? Source = null, float[]? Listener = null, float[]? ListenerRight = null,
    [property: System.Text.Json.Serialization.JsonIgnore(Condition=System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)]
    double[]? Spectrum = null,
    [property: System.Text.Json.Serialization.JsonIgnore(Condition=System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)]
    EventDiscoveryMetadata? Discovery=null,
    [property: System.Text.Json.Serialization.JsonIgnore(Condition=System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)]
    RuntimeContext? Context=null,
    [property: System.Text.Json.Serialization.JsonIgnore(Condition=System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)]
    long? ContextUtcMs=null);

public sealed class AuthorizedEventFeed : LiveEventFeed
{
    // Reflection-based JSON metadata and first-use validation can take over
    // the entire 100 ms event freshness window on a cold process. Prepare the
    // exact decoder before arming the reader / launching a game, never
    // manufacture a live event or change its receipt time.
    private static readonly Lazy<bool> DecoderReady=new(()=>
    {
        const string sample="""{"Version":3,"Adapter":"Generic","Sequence":1,"Id":"decoder.warm","Instance":1,"Phase":"Start","Category":"Unknown","Level":0.1,"Confidence":1,"Source":[1,0,0],"Listener":[0,0,0],"ListenerRight":[1,0,0],"Spectrum":[0,0,0,1,0,0,0,0,0,0,0,0,0,0],"Discovery":{"Name":"decoder warm","Bus":null,"SourceHint":null,"Spatial":true}}""";
        return TryDecodePacket(sample,EventAdapter.Generic,0,out _,out _);
    });
    private ContextReader? contexts;
    private SpatialProfile? scopedPlayback;
    private ContextLease? measuredLease;
    public static AuthorizedEventFeed ForRuntime(Game game,RuntimeSourceIdentity runtime,Guid launch,EngineFeedPolicy policy,string? nonce=null,SpatialProfile? playback=null)
    {
        if(policy==EngineFeedPolicy.CompleteExporter)throw new ArgumentException("A reusable runtime cannot own a complete feed.");
        if(policy==EngineFeedPolicy.PartialIsolated&&!runtime.HasPlayableProfile(game,playback))
            throw new ArgumentException("Partial playback requires the exact playable profile.");
        return new(runtime.Adapter,policy,nonce){contexts=new(RuntimeContextScope.ForLaunch(game,runtime,launch)),
            scopedPlayback=playback?.WithAuthorizedEventDefaults()};
    }
    private long lastSequence;
    private long healthSequence,lastHealthUtc=long.MinValue,lastHealth=long.MinValue,lastPositive=long.MinValue,qualifiedHealth=long.MinValue;
    private readonly string? sessionNonce;
    private int runtimeRevoked;
    public EventAdapter Adapter { get; }
    public EngineFeedPolicy Policy { get; }
    public AuthorizedEventFeed(EventAdapter adapter,EngineFeedPolicy policy=EngineFeedPolicy.CompleteExporter,string? sessionNonce=null)
    {
        if(!Enum.IsDefined(adapter))throw new ArgumentOutOfRangeException(nameof(adapter));
        if(!Enum.IsDefined(policy))throw new ArgumentOutOfRangeException(nameof(policy));
        if(policy==EngineFeedPolicy.PartialIsolated?
            sessionNonce is not {Length:32}||sessionNonce.Any(c=>!(c is >= '0' and <= '9' or >= 'a' and <= 'f')):
            sessionNonce!=null)throw new ArgumentException("Partial playback requires a fresh launch nonce.",nameof(sessionNonce));
        this.sessionNonce=sessionNonce;Policy=policy;Adapter=adapter;
        if(!DecoderReady.Value)throw new InvalidOperationException("Authorized effect decoder could not initialize.");
    }
    protected override void ResetDecoder()
    {
        contexts?.Invalidate();lastSequence=0;lastHealth=lastPositive=long.MinValue;
        Interlocked.Exchange(ref qualifiedHealth,long.MinValue);
        // Keep the launch's health sequence across log replacement/rotation.
        // A replayed marker cannot renew ownership in the new generation.
    }
    protected override void EndDecoder()
    {
        // A host-scoped reader may never leak queued attribution authority
        // beyond its lifetime. Unscoped legacy feed behavior is unchanged.
        if(contexts!=null)RevokeRuntimeAuthorization();
    }
    private static bool Fresh(long stamp,long now)=>stamp!=long.MinValue&&stamp<=now&&now-stamp<=750;
    internal void RevokeRuntimeAuthorization()
    {
        Interlocked.Exchange(ref runtimeRevoked,1);
        contexts?.Close();
    }
    internal bool PartialAlive(long now)=>Volatile.Read(ref runtimeRevoked)==0&&Volatile.Read(ref measuredLease)?.Revoked!=true&&Fresh(Interlocked.Read(ref qualifiedHealth),now);

    private void Measured(Emitter emitter,bool freshLog)
    {
        if(Volatile.Read(ref runtimeRevoked)!=0||emitter.Attribution is {Available:false}||!freshLog||Policy!=EngineFeedPolicy.PartialIsolated||emitter.Phase is not (Phase.Start or Phase.Update)||emitter.Level<=0||!EventSpectrum.Valid(emitter.Spectrum))return;
        // Any host-selected reusable runtime requires a fresh matched
        // source with a playable route before acquiring ownership. A
        // positive but unknown, stale-context, muted or gated source is
        // not sufficient. Manual/unscoped and healthy-idle behavior stay
        // unchanged: health keeps an existing qualified lease alive.
        if(scopedPlayback!=null)
        {
            var classified=scopedPlayback.Classify(emitter);
            if(classified.Provenance!=Provenance(Adapter)||
                // A supplemental menu cue cannot establish or refresh
                // the physical-source lease. It still flows to a renderer
                // when independently qualified physical ownership is active.
                classified.Category==Sound.Ui||
                !RuntimeSourceIdentity.HasPlayableRoute(scopedPlayback,classified.Id,classified.Provenance,
                    classified.Category,classified.Level,classified.Confidence))return;
        }
        Volatile.Write(ref measuredLease,emitter.Attribution?.Lease);
        lastPositive=emitter.Milliseconds;
        if(Fresh(lastHealth,lastPositive))Interlocked.Exchange(ref qualifiedHealth,lastHealth);
    }
    internal void NoteMeasurement(Emitter emitter,bool freshLog)=>Measured(emitter,freshLog);
    internal bool TryRuntimeHealth(string text,bool freshLog,long now,long utcNow)
    {
        if(Volatile.Read(ref runtimeRevoked)!=0||!freshLog||Policy!=EngineFeedPolicy.PartialIsolated||!text.StartsWith("{\"HapticBridgeRuntimeHealth\":",StringComparison.Ordinal))return false;
        try
        {
            using var doc=JsonDocument.Parse(text);
            var root=doc.RootElement;
            if(root.ValueKind!=JsonValueKind.Object)return false;
            int fields=0;long seq=0,utc=0;
            foreach(var field in root.EnumerateObject())
            {
                int flag;
                switch(field.Name)
                {
                    case "HapticBridgeRuntimeHealth": if(!field.Value.TryGetInt32(out int version)||version!=1)return false;flag=1;break;
                    case "Nonce": if(field.Value.ValueKind!=JsonValueKind.String||!string.Equals(field.Value.GetString(),sessionNonce,StringComparison.Ordinal))return false;flag=2;break;
                    case "Sequence": if(!field.Value.TryGetInt64(out seq)||seq<=healthSequence)return false;flag=4;break;
                    case "UtcMilliseconds": if(!field.Value.TryGetInt64(out utc)||utc<utcNow-500||utc>utcNow+100||utc<lastHealthUtc)return false;flag=8;break;
                    default:return false;
                }
                if((fields&flag)!=0)return false;fields|=flag;
            }
            if(fields!=15)return false;
            // Account for queuing delay rather than renewing an old TTL at
            // receipt. Future clock skew within 100 ms grants no extra lease.
            long stamp=now-Math.Max(0,utcNow-utc);
            bool alreadyQualified=Fresh(Interlocked.Read(ref qualifiedHealth),now);
            lastHealth=stamp;healthSequence=seq;lastHealthUtc=utc;
            if(alreadyQualified||Fresh(lastPositive,now))Interlocked.Exchange(ref qualifiedHealth,stamp);
            else Interlocked.Exchange(ref qualifiedHealth,long.MinValue);
            return true;
        }
        catch(Exception e) when(e is JsonException or InvalidOperationException or FormatException){return false;}
    }

    public static string Provenance(EventAdapter adapter) => "AuthorizedFeed." + adapter;
    public static bool TryDecodePacket(string text, EventAdapter expected, long observedAt, out Emitter emitter, out long sequence)
        =>TryRead(text,expected,observedAt,out emitter,out sequence,null,0,0);

    private static bool TryRead(string text,EventAdapter expected,long observedAt,out Emitter emitter,out long sequence,
        ContextReader? contexts,long after,long utc)
    {
        emitter = default; sequence = 0;
        if (text.Length is < 2 or > 2048 || !Enum.IsDefined(expected)) return false;
        try
        {
            var packet = JsonSerializer.Deserialize<EventPacket>(text, SpatialProfile.Options);
            if (packet is not { Version: 1 or 2 or 3 or 4, Sequence: > 0, Instance: > 0, Level: >= 0 and <= 1, Confidence: >= 0 and <= 1 } ||
                packet.Version<4&&packet.Sequence<=after||packet.Adapter != expected||
                (packet.Version!=4&&(packet.Context!=null||packet.ContextUtcMs!=null))||
                (packet.Version==4&&(packet.Category!=Sound.Unknown||packet.Context==null||packet.ContextUtcMs==null||contexts==null)) || !Enum.IsDefined(packet.Phase) || !Enum.IsDefined(packet.Category) ||
                !ProgramGraph.ValidId(packet.Id) ||
                (packet.Version == 1 && packet.Spectrum != null) ||
                (packet.Version == 2 && (packet.Phase == Phase.Stop || !EventSpectrum.Valid(packet.Spectrum))) ||
                (packet.Version<3&&packet.Discovery!=null)||
                (packet.Version>=3&&(packet.Discovery==null||!packet.Discovery.Check()||
                    packet.Spectrum!=null&&(packet.Phase==Phase.Stop||!EventSpectrum.Valid(packet.Spectrum))))) return false;
            if (packet.Pan is not null && packet.Pan.Value is not (>= -1 and <= 1)) return false;
            double? pan = packet.Pan; Vector3? sourcePosition=null,listenerPosition=null;
            bool anyCoordinates = packet.Source != null || packet.Listener != null || packet.ListenerRight != null;
            if (anyCoordinates)
            {
                if (pan != null || !Vector(packet.Source, out var source) || !Vector(packet.Listener, out var listener) ||
                    !Vector(packet.ListenerRight, out var right) || right.LengthSquared() is < .5f or > 1.5f) return false;
                sourcePosition=source; listenerPosition=listener;
                var delta = source - listener;
                pan = delta.LengthSquared() < 1e-8f ? 0 : Math.Clamp(Vector3.Dot(Vector3.Normalize(delta), Vector3.Normalize(right)), -1, 1);
            }
            // Explicit normalized pan is required to claim directional certainty.
            double confidence = pan == null ? Math.Min(packet.Confidence, .25) : packet.Confidence;
            sequence = packet.Sequence;
            emitter = new(packet.Id, packet.Instance, packet.Phase, observedAt, packet.Category,
                pan, confidence, packet.Phase == Phase.Stop ? 0 : packet.Level, Provenance(expected), Position:sourcePosition,Listener:listenerPosition,Units:sourcePosition.HasValue?"engine-unit":null,Spectrum: packet.Spectrum,Discovery:packet.Discovery);
            if(packet.Context is {} context)
            {
                if(!contexts!.Accept(context,packet.ContextUtcMs!.Value,utc,sequence,ref emitter,after))
                { emitter=default;sequence=0;return false; }
            }
            else contexts?.Legacy(ref emitter);
            return true;
        }
        catch (JsonException) { return false; }

        static bool Vector(float[]? values, out Vector3 vector)
        {
            vector = default;
            if (values is not { Length: 3 } || values.Any(v => !float.IsFinite(v) || Math.Abs(v) > 1_000_000)) return false;
            vector = new(values[0], values[1], values[2]);
            return true;
        }
    }

    protected override bool Decode(string text, long sequence, long observedAt, out Emitter emitter)
        =>TryReceive(text,observedAt,DateTimeOffset.UtcNow.ToUnixTimeMilliseconds(),out emitter);

    internal bool TryReceive(string text,long observedAt,long utc,out Emitter emitter)
    {
        emitter=default;
        if(Volatile.Read(ref runtimeRevoked)!=0||
            !TryRead(text,Adapter,observedAt,out emitter,out var receivedSequence,contexts,lastSequence,utc))return false;
        if (lastSequence > 0 && receivedSequence - lastSequence > 1)
            SequenceGap(receivedSequence - lastSequence - 1);
        lastSequence = receivedSequence;
        return true;
    }
}

// This optional publisher is called by an authorized game's own SDK callback
// or mod, not by a foreign-process hook. The writer owns its new file only.
public sealed class AuthorizedEventPublisher : IAsyncDisposable
{
    private readonly EventAdapter adapter;
    private readonly Channel<Observation> queue = Channel.CreateBounded<Observation>(
        new BoundedChannelOptions(128) { SingleReader = true, FullMode = BoundedChannelFullMode.Wait });
    private readonly Task writer;
    private int dropped,rollovers;
    private long nextInstance;
    private volatile bool full;
    public int Dropped => Volatile.Read(ref dropped);
    public bool Full => full;
    public int Rollovers => Volatile.Read(ref rollovers);
    public Task Completion => writer;
    private readonly record struct Observation(string Id, long Instance, Phase Phase, Sound Category,
        double Level, double Confidence, double? Pan, Vector3? Source, Vector3? Listener, Vector3? Right, double[]? Spectrum, bool Heartbeat = false,EventDiscoveryMetadata? Discovery=null,bool PrecedeWithHeartbeat=false,long CapturedAt=0);

    public AuthorizedEventPublisher(string newLog, EventAdapter adapter, long maxBytes = 8_000_000, bool rolling = false)
    {
        if (!Enum.IsDefined(adapter)) throw new ArgumentException("Unknown adapter.", nameof(adapter));
        this.adapter = adapter;
        maxBytes = Math.Clamp(maxBytes, 1024, 64_000_000);
        var path = Path.GetFullPath(newLog);
        Files.PlainDirectory(Path.GetDirectoryName(path)!);
        // Never overwrite a game log or unrelated file, including existing links.
        var file = new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.Read,
            4096, FileOptions.Asynchronous);
        writer = Task.Run(async () =>
        {
            await using var stream = new StreamWriter(file);
            long seq = 0, written = 0, epoch=0;
            async Task BeginEpoch()
            {
                // This stream exclusively created the dedicated log. Rotate
                // that exact open handle; never rename or overwrite a path.
                await stream.FlushAsync();
                file.SetLength(0); file.Position=0;
                string header="{\"HapticBridgeEpoch\":"+(++epoch).ToString(System.Globalization.CultureInfo.InvariantCulture)+"}";
                await stream.WriteLineAsync(header);await stream.FlushAsync();
                written=Encoding.UTF8.GetByteCount(header)+Encoding.UTF8.GetByteCount(stream.NewLine);
            }
            if(rolling)await BeginEpoch();
            await foreach (var item in queue.Reader.ReadAllAsync())
            {
                long now=Environment.TickCount64;
                if((item.Heartbeat||item.Phase!=Phase.Stop)&&(item.CapturedAt>now||now-item.CapturedAt>100))
                {Interlocked.Increment(ref dropped);continue;}
                static float[]? Components(Vector3? value) => value is { } v ? [v.X,v.Y,v.Z] : null;
                string line = item.Heartbeat ? "{\"HapticBridgeEffectsAlive\":1}" : JsonSerializer.Serialize(new EventPacket(item.Discovery!=null?3:item.Spectrum == null ? 1 : 2, adapter, ++seq, item.Id, item.Instance,
                    item.Phase, item.Category, item.Level, item.Confidence, item.Pan, Components(item.Source),
                    Components(item.Listener), Components(item.Right), item.Spectrum,item.Discovery), SpatialProfile.Options);
                if (!item.Heartbeat && !AuthorizedEventFeed.TryDecodePacket(line, adapter, 0, out _, out _))
                { Interlocked.Increment(ref dropped); continue; }
                if(item.PrecedeWithHeartbeat)line="{\"HapticBridgeEffectsAlive\":1}"+stream.NewLine+line;
                int bytes = Encoding.UTF8.GetByteCount(line) + Encoding.UTF8.GetByteCount(stream.NewLine);
                if (full || written + bytes > maxBytes)
                {
                    if(!rolling){full=true;Interlocked.Increment(ref dropped);continue;}
                    await BeginEpoch();Interlocked.Increment(ref rollovers);
                    if(written+bytes>maxBytes){Interlocked.Increment(ref dropped);continue;}
                }
                await stream.WriteLineAsync(line);
                await stream.FlushAsync();
                written += bytes;
            }
        });
    }

    // A game-owned caller confirms the explicit effects feed is still alive,
    // even when the game is silent. Do not pulse from an independent timer
    // that might survive a stalled or disabled game adapter.
    public bool Pulse() => !full && !writer.IsCompleted && queue.Writer.TryWrite(
        new("",0,Phase.Stop,Sound.Unknown,0,0,null,null,null,null,null,true,CapturedAt:Environment.TickCount64));

    // A developer-owned playback instance. Use one per simultaneously
    // playing voice, call Update on the game's owning thread, and Stop on
    // pause/end. Repeat authoritative Start periodically for late consumers.
    public Voice CreateVoice(string id,Sound category,EventDiscoveryMetadata? discovery=null)
    {
        if(!ProgramGraph.ValidId(id)||!Enum.IsDefined(category)||discovery!=null&&!discovery.Check())throw new ArgumentException("Invalid authored voice");
        return new(this,id,category,discovery);
    }

    public sealed class Voice : IDisposable
    {
        private readonly AuthorizedEventPublisher publisher;
        private readonly string id;
        private readonly Sound category;
        private readonly EventDiscoveryMetadata? discovery;
        private long instance,lastStart;
        private bool started,measured;
        internal Voice(AuthorizedEventPublisher publisher,string id,Sound category,EventDiscoveryMetadata? discovery)
        { this.publisher=publisher;this.id=id;this.category=category;this.discovery=discovery; }
        public bool Update(double level,double confidence,double? pan=null,Vector3? source=null,Vector3? listener=null,Vector3? listenerRight=null,double[]? spectrum=null,bool ownershipMarker=false)
        {
            if(instance==0)instance=Interlocked.Increment(ref publisher.nextInstance);
            long now=Environment.TickCount64;
            bool actualSpectrum=level>0&&spectrum!=null;
            Phase phase=!started||now-lastStart>=80||ownershipMarker||actualSpectrum&&!measured?Phase.Start:Phase.Update;
            bool accepted=publisher.TryPublish(id,instance,phase,category,level,confidence,pan,source,listener,listenerRight,spectrum,discovery,ownershipMarker);
            if(accepted){started=true;measured|=actualSpectrum;if(phase==Phase.Start)lastStart=now;}
            return accepted;
        }
        public void Stop()
        {
            if(started)publisher.TryPublish(id,instance,Phase.Stop,category,0,0,discovery:discovery);
            started=false;measured=false;instance=0;
        }
        public void Dispose()=>Stop();
    }

    // Non-blocking bounded queue; no file I/O, SDK calls, serialized JSON, or
    // waits occur on the caller's callback thread.
    public bool TryPublish(string id, long instance, Phase phase, Sound category, double level,
        double confidence, double? pan = null, Vector3? source = null, Vector3? listener = null, Vector3? listenerRight = null, double[]? spectrum = null,EventDiscoveryMetadata? discovery=null,bool ownershipMarker=false,long? capturedAt=null)
    {
        long now=Environment.TickCount64,stamp=capturedAt??now;
        bool coordinates = source.HasValue || listener.HasValue || listenerRight.HasValue;
        static bool Valid(Vector3? value) => value is { } v && float.IsFinite(v.X) && float.IsFinite(v.Y) && float.IsFinite(v.Z) &&
            Math.Abs(v.X) <= 1_000_000 && Math.Abs(v.Y) <= 1_000_000 && Math.Abs(v.Z) <= 1_000_000;
        if (full || writer.IsCompleted || !ProgramGraph.ValidId(id) || instance <= 0 || !Enum.IsDefined(phase) || !Enum.IsDefined(category) ||
            level is not (>= 0 and <= 1) || confidence is not (>= 0 and <= 1) ||
            (pan is double p && p is not (>= -1 and <= 1)) ||
            (coordinates && (pan != null || !Valid(source) || !Valid(listener) || !Valid(listenerRight) ||
                listenerRight!.Value.LengthSquared() is < .5f or > 1.5f)) ||
            (spectrum != null && (phase == Phase.Stop || !EventSpectrum.Valid(spectrum))) || discovery!=null&&!discovery.Check() ||
            ownershipMarker&&(phase!=Phase.Start||spectrum==null||level<=0) ||
            phase!=Phase.Stop&&(stamp>now||stamp<now-100) ||
            !queue.Writer.TryWrite(new(id, instance, phase, category, level, confidence, pan, source, listener, listenerRight, spectrum?.ToArray(),Discovery:discovery,PrecedeWithHeartbeat:ownershipMarker,CapturedAt:stamp)))
        { Interlocked.Increment(ref dropped); return false; }
        return true;
    }

    public async ValueTask DisposeAsync()
    {
        queue.Writer.TryComplete();
        await writer;
    }
}
