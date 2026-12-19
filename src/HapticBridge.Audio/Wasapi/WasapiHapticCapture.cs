using System.Runtime.InteropServices;
using HapticBridge.Audio.Native;
using HapticBridge.Core.Models;
using static HapticBridge.Audio.Wasapi.WasapiLoopbackRoute;

namespace HapticBridge.Audio.Wasapi;

[Flags]
public enum WasapiCaptureFlags : uint
{
    None = 0,
    Discontinuity = 1,
    Silent = 2,
    TimestampError = 4
}

/// <summary>The source sample rate, native encoding, and container size for interleaved left/right PCM.</summary>
public readonly record struct HapticPcmFormat(int SampleRate, WasapiSampleEncoding Encoding, int BitsPerSample)
{
    public int FrameBytes => 2 * (BitsPerSample / 8);
}

/// <summary>Timing at the first frame of a packet. QpcTime100Ns uses WASAPI's QPC clock in 100 ns units.</summary>
public readonly record struct HapticPcmPacket(
    int FrameCount, ulong DevicePositionFrames, ulong QpcTime100Ns, WasapiCaptureFlags Flags);

/// <summary>PCM is borrowed until the callback returns. Copy it before enqueueing it elsewhere.</summary>
public delegate void HapticPcmHandler(HapticPcmFormat format, HapticPcmPacket packet, ReadOnlySpan<byte> stereoPcm);

public enum HapticCaptureState { Idle, Starting, Capturing, Stopping, Stopped, Faulted }

public readonly record struct HapticCaptureStatus(
    HapticCaptureState State, HapticPcmFormat? Format, long Frames, long Discontinuities, string? Error);

/// <summary>Captures the haptic lanes at the DualSense WASAPI mix output.</summary>
public sealed class WasapiHapticCapture
{
    private readonly object _gate = new();
    private CancellationTokenSource? _stop;
    private Task _completion = Task.CompletedTask;
    private HapticCaptureStatus _status;

    public HapticCaptureStatus Status
    {
        get { lock (_gate) return _status; }
    }

    /// <summary>Starts a session and returns its lifetime task. The callback should return promptly.</summary>
    public Task StartAsync(AudioEndpointModel source, HapticPcmHandler onPacket, CancellationToken cancellationToken = default)
        => StartAsync(source, onPacket, false, cancellationToken);

    internal Task StartStereoAsync(AudioEndpointModel source, HapticPcmHandler onPacket, CancellationToken cancellationToken)
        => StartAsync(source, onPacket, true, cancellationToken);

    private Task StartAsync(AudioEndpointModel source, HapticPcmHandler onPacket, bool stereoPlayback,
        CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(source);
        ArgumentNullException.ThrowIfNull(onPacket);
        if (stereoPlayback && (!source.IsActive || source.EndpointType != AudioEndpointType.PhysicalPlayback))
            throw new ArgumentException("Select an active physical playback endpoint for listening audio.", nameof(source));
        if (!stereoPlayback && !IsDualSenseEndpoint(source))
            throw new ArgumentException("Select an active DualSense playback endpoint.", nameof(source));

        lock (_gate)
        {
            if (_stop is not null) throw new InvalidOperationException("A haptic capture is already active.");
            var stop = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
            string sourceId = source.Id;
            _status = new(HapticCaptureState.Starting, null, 0, 0, null);
            _stop = stop;
            _completion = Task.Factory.StartNew(() => Run(sourceId, onPacket, stereoPlayback, stop),
                CancellationToken.None, TaskCreationOptions.LongRunning, TaskScheduler.Default);
            return _completion;
        }
    }

    /// <summary>Requests cancellation and returns the same task as StartAsync, including any failure.</summary>
    public Task StopAsync()
    {
        lock (_gate)
        {
            if (_stop is not null)
            {
                _status = _status with { State = HapticCaptureState.Stopping };
                _stop.Cancel();
            }
            return _completion;
        }
    }

    private void Run(string endpointId, HapticPcmHandler onPacket, bool stereoPlayback, CancellationTokenSource stop)
    {
        string? error = null;
        try
        {
            stop.Token.ThrowIfCancellationRequested();
            Capture(endpointId, onPacket, stereoPlayback, stop.Token);
        }
        catch (OperationCanceledException) when (stop.IsCancellationRequested) { }
        catch (Exception exception)
        {
            error = exception.Message;
            throw;
        }
        finally
        {
            lock (_gate)
            {
                _status = _status with
                {
                    State = error is null ? HapticCaptureState.Stopped : HapticCaptureState.Faulted,
                    Error = error
                };
                _stop = null;
                stop.Dispose();
            }
        }
    }

    private void Capture(string endpointId, HapticPcmHandler onPacket, bool stereoPlayback, CancellationToken stop)
    {
        using var ready = new AutoResetEvent(false);
        using var endpoint = new AudioClientEndpoint(endpointId);
        if (!stereoPlayback) HapticChannelMap.ValidateSource(endpoint.Format);
        else if (endpoint.Format is not { SampleRate: 48000, Channels: 2 } mix ||
            mix.BlockAlign != mix.ContainerBits / 4 || mix.ValidBits != mix.ContainerBits ||
            (mix.Encoding, mix.ContainerBits) is not ((WasapiSampleEncoding.Pcm, 16) or (WasapiSampleEncoding.Float, 32)))
            throw new NotSupportedException("Game audio requires a 48 kHz stereo Windows playback mix.");
        var format = new HapticPcmFormat(endpoint.Format.SampleRate, endpoint.Format.Encoding, endpoint.Format.ContainerBits);
        endpoint.Initialize(Loopback | EventCallback, ready);
        var capture = endpoint.GetService<IAudioCaptureClient>();
        try
        {
            Check(endpoint.Client.GetBufferSize(out uint capacity), "get loopback buffer size");
            var silence = new byte[checked((int)capacity * endpoint.Format.BlockAlign)];
            var stereo = new byte[checked((int)capacity * format.FrameBytes)];
            WaitHandle[] events = [stop.WaitHandle, ready];
            WasapiLoopbackRoute.ReadCapturePacket read = CopyPacket;
            Action<HapticPcmPacket> released = PublishPacket;

            stop.ThrowIfCancellationRequested();
            Check(endpoint.Client.Start(), "start haptic loopback capture");
            try
            {
                lock (_gate)
                {
                    _status = _status with { Format = format };
                    if (!stop.IsCancellationRequested)
                        _status = _status with { State = HapticCaptureState.Capturing };
                }
                // A render endpoint can remain quiet between game cues. Poll on timeout to surface device loss.
                while (!stop.IsCancellationRequested && WaitHandle.WaitAny(events, 1000) != 0)
                    DrainCapture(capture, endpoint.Format.BlockAlign, capacity, silence, stop, read, released);
            }
            finally { endpoint.Client.Stop(); }

            void CopyPacket(ReadOnlySpan<byte> bytes, HapticPcmPacket packet)
            {
                var target = stereo.AsSpan(0, packet.FrameCount * format.FrameBytes);
                if (stereoPlayback) bytes.CopyTo(target);
                else HapticChannelMap.CopyHaptics(bytes, target, format.FrameBytes);
            }

            void PublishPacket(HapticPcmPacket packet)
            {
                lock (_gate)
                {
                    _status = _status with
                    {
                        Frames = _status.Frames + packet.FrameCount,
                        Discontinuities = _status.Discontinuities +
                            ((packet.Flags & WasapiCaptureFlags.Discontinuity) != 0 ? 1 : 0)
                    };
                }
                if (!stop.IsCancellationRequested) onPacket(format, packet, stereo.AsSpan(0, packet.FrameCount * format.FrameBytes));
            }
        }
        finally { Marshal.ReleaseComObject(capture); }
    }
}
