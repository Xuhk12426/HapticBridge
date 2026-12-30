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

    public static async Task LocalSpatialAsync(AudioEndpointModel? source, string destination, SpatialProfile profile,
        ILiveEventFeed? live, Observations? observations, CancellationToken token, int? gamePid = null)
    {
        ValidateSpatialCaptureSource(source,destination,gamePid);
        using var session = CancellationTokenSource.CreateLinkedTokenSource(token);
        using var frames = new PcmFrameQueue();
        short[]? current = null;
        var samples = new short[480];
        using var mask = Neural.ModelStore.Local.Open(profile);
        var engine = new SpatialEngine(profile, mask);
        short[] block = new short[480];
        int offset = 0;
        var clock = new EventClock(live, (input, events, now) =>
        {
            engine.Render(input, samples, events, now);
            observations?.Offer(engine.Features, input, now, events, engine.FineFeatures);
            frames.TryWrite(samples);
        }, EventClock.TailFor(profile), profile.Graph?.PreferAuthorizedEffects == true, engine.Discontinuity);
        HapticPcmHandler handler = (format, packet, bytes) =>
        {
            if (packet.Flags.HasFlag(WasapiCaptureFlags.Discontinuity)) { offset = 0; engine.Discontinuity(); }
            for (int i = 0; i < bytes.Length; i += format.BitsPerSample / 8)
            {
                block[offset++] = format.Encoding == WasapiSampleEncoding.Float ?
                    WirelessHapticServer.QuantizeFloat(MemoryMarshal.Read<float>(bytes[i..])) : MemoryMarshal.Read<short>(bytes[i..]);
                if (offset < 480) continue;
                offset = 0;
                clock.Submit(block, Environment.TickCount64);
            }
        };
        var capture = gamePid is int pid ? ProcessLoopback.Run(pid, handler, session.Token) :
            new WasapiHapticCapture().StartStereoAsync(source!, handler, session.Token);
        var sessions = new NativeSessions();
        var monitor = Task.Run(() => sessions.Monitor(destination, session.Token), session.Token);
        var render = PlaySignalAsync(destination, format =>
        {
            HapticChannelMap.ValidateSource(format);
            int read = 0;
            return data =>
            {
                data.Clear();
                int length = data.Length / format.BlockAlign;
                for (int i = 0; i < length;)
                {
                    if (current == null && !frames.TryRead(out current)) break;
                    int count = Math.Min(length - i, (480 - read) / 2);
                    if (!sessions.Occupied) WriteRear(current.AsSpan(read, count * 2), data.Slice(i * format.BlockAlign, count * format.BlockAlign), format);
                    read += count * 2; i += count;
                    if (read == 480) { PcmFrameQueue.Release(current!); read = 0; current = null; }
                }
                return length;
            };
        }, session.Token);
        var eventsTask = clock.Run(session.Token);
        try
        {
            await Task.WhenAny(capture, render, monitor);
            session.Cancel();
            await Task.WhenAll(capture, render, monitor, eventsTask);
        }
        finally
        {
            session.Cancel();
            if (current != null) PcmFrameQueue.Release(current);
        }
    }
}
