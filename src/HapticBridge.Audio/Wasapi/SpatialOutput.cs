using System.Runtime.InteropServices;
using HapticBridge.Core.Models;
using HapticBridge.Core.Spatial;

namespace HapticBridge.Audio.Wasapi;

public static partial class WasapiTestSignal
{
    public static Task<int> PlaySpatialAsync(string endpointId, short[] samples, CancellationToken stop, Action<int>? queuedFrames = null) =>
        PlayAsync(endpointId, format =>
        {
            HapticChannelMap.ValidateSource(format);
            var result = new byte[samples.Length / 2 * format.BlockAlign];
            WriteRear(samples, result, format);
            return result;
        }, stop, queuedFrames);

    internal static void WriteRear(ReadOnlySpan<short> source, Span<byte> output, WasapiMixFormat format)
    {
        output.Clear();
        for (int i = 0; i < source.Length; i++)
        {
            int lane = i / 2 * 4 + 2 + i % 2;
            if (format.Encoding == WasapiSampleEncoding.Float) MemoryMarshal.Cast<byte, float>(output)[lane] = source[i] / 32768f;
            else MemoryMarshal.Cast<byte, short>(output)[lane] = source[i];
        }
    }

    internal static void ValidateSpatialCaptureSource(AudioEndpointModel? source,string destination,int? gamePid)
    {
        if(gamePid is int pid)
        {
            // Process loopback is independent of the system default endpoint.
            // Reject self capture, which can feed our own render stream back.
            if(pid<=0||pid==Environment.ProcessId)throw new InvalidOperationException("Select a separate game process.");
            return;
        }
        if(source is not {IsActive:true,EndpointType:AudioEndpointType.PhysicalPlayback}||
            string.IsNullOrWhiteSpace(source.Id)||string.Equals(source.Id,destination,StringComparison.OrdinalIgnoreCase))
            throw new InvalidOperationException("Select separate physical listening and haptic endpoints.");
    }

    // The primary event path is independent of a listening-capture endpoint.
    // An absent/failed optional fallback must not stop verified game effects.
    // Without an explicitly authorized primary feed, preserve fail-fast.
    internal static async Task RunSpatialFallback(Func<CancellationToken,Task>? capture,bool primary,CancellationToken stop)
    {
        if(capture==null&&!primary)throw new InvalidOperationException("Stereo capture is required.");
        try
        {
            if(capture!=null)await capture(stop).ConfigureAwait(false);
            if(!primary||stop.IsCancellationRequested)return;
        }
        catch(Exception error) when(primary&&!stop.IsCancellationRequested&&
            error is IOException or NotSupportedException or ArgumentException or InvalidOperationException or COMException)
        { /* Independently paced authorized effects remain active. */ }
        await Task.Delay(Timeout.Infinite,stop).ConfigureAwait(false);
    }

    public static async Task LocalSpatialAsync(AudioEndpointModel? source, string destination, SpatialProfile profile,
        ILiveEventFeed? live, Observations? observations, CancellationToken token, int? gamePid = null, SpatialPlaybackTelemetry? telemetry=null)
    {
        telemetry?.Reset();
        bool primary=profile.Graph?.PreferAuthorizedEffects==true&&live is AuthorizedEventFeed;
        bool captureAvailable=true;
        try{ValidateSpatialCaptureSource(source,destination,gamePid);}
        catch(InvalidOperationException)when(primary){captureAvailable=false;}
        using var session = CancellationTokenSource.CreateLinkedTokenSource(token);
        using var frames = new PcmFrameQueue();
        short[]? current = null;
        var samples = new short[480];
        var engine = new SpatialSessionRenderer(profile,profile.Graph?.PreferAuthorizedEffects==true?SpatialProfile.Universal with {Strength=profile.Strength}:null);
        short[] block = new short[480];
        int offset = 0;
        var clock = new EventClock(live, (input, events, now,engineOwned) =>
        {
            engine.Render(input, samples, events, now,engineOwned);
            observations?.Offer(engine.Features, input, now, events, engine.FineFeatures,engineOwned);
            telemetry?.ObserveOutput(engineOwned,profile.Version==1,now);
            frames.TryWrite(samples);
        }, EventClock.TailFor(profile), profile.Graph?.PreferAuthorizedEffects == true, engine.Discontinuity);
        var continuity=new WasapiPacketContinuity();
        HapticPcmHandler handler = (format, packet, bytes) =>
        {
            var decision=continuity.Observe(packet);
            if(decision.Reset){offset=0;engine.Discontinuity();}
            int width=format.BitsPerSample/8;
            for(int i=-decision.SilenceFrames*2*width+decision.SkipFrames*2*width;i<bytes.Length;i+=width)
            {
                block[offset++] = i<0?(short)0:format.Encoding == WasapiSampleEncoding.Float ?
                    WirelessHapticServer.QuantizeFloat(MemoryMarshal.Read<float>(bytes[i..])) : MemoryMarshal.Read<short>(bytes[i..]);
                if (offset < 480) continue;
                offset = 0;
                long now=Environment.TickCount64;
                telemetry?.ObserveStereo(now);
                clock.Submit(block,now);
            }
        };
        Func<CancellationToken,Task>? captureRoute=captureAvailable?
            stop=>gamePid is int pid?ProcessLoopback.Run(pid,handler,stop):
                new WasapiHapticCapture().StartStereoAsync(source!,handler,stop):null;
        var capture=RunSpatialFallback(captureRoute,primary,session.Token);
        var sessions = new NativeSessions();
        var monitor = Task.Run(() => sessions.Monitor(destination, session.Token), session.Token);
        var render = PlaySignalAsync(destination, format =>
        {
            HapticChannelMap.ValidateSource(format);
            int read = 0;
            return data =>
            {
                data.Clear();
                telemetry?.ObserveNativeOwnership(sessions.Occupied);
                int length = data.Length / format.BlockAlign;
                for (int i = 0; i < length;)
                {
                    if (current == null && !frames.TryRead(out current)) break;
                    int count = Math.Min(length - i, (480 - read) / 2);
                    bool occupied=sessions.Occupied;
                    telemetry?.ObserveNativeOwnership(occupied);
                    if (!occupied) WriteRear(current.AsSpan(read, count * 2), data.Slice(i * format.BlockAlign, count * format.BlockAlign), format);
                    read += count * 2; i += count;
                    if (read == 480) { PcmFrameQueue.Release(current!); read = 0; current = null; }
                }
                return length;
            };
        }, session.Token);
        var eventsTask = clock.Run(session.Token);
        try
        {
            if(live!=null)await Task.WhenAny(capture,render,monitor,eventsTask);
            else await Task.WhenAny(capture,render,monitor);
            session.Cancel();
            await Task.WhenAll(capture, render, monitor, eventsTask);
        }
        finally
        {
            session.Cancel();
            telemetry?.Reset();
            if (current != null) PcmFrameQueue.Release(current);
        }
    }
}
