using System.Diagnostics;
using System.Threading.Channels;

namespace HapticBridge.Audio.Wasapi;

public enum WirelessDiagnosticCue { Left, Right, Stereo, Pulse, Sweep }

/// <summary>Supplies the existing grip cues to the wireless PCM sender without a Windows audio device.</summary>
public sealed class WirelessHapticCueSource
{
    private const int PacketBytes = 960;
    private static readonly HapticPcmFormat Format = new(48000, WasapiSampleEncoding.Pcm, 16);
    private readonly Channel<(WirelessDiagnosticCue Cue, int Generation)> _requests = Channel.CreateBounded<(WirelessDiagnosticCue, int)>(
        new BoundedChannelOptions(1) { FullMode = BoundedChannelFullMode.DropOldest });
    private int _generation;
    private volatile bool _active;
    public bool IsActive => _active;

    public void Play(DualSenseGrip grip) => Play(grip == DualSenseGrip.Left ? WirelessDiagnosticCue.Left : WirelessDiagnosticCue.Right);
    public void Play(WirelessDiagnosticCue cue) => _requests.Writer.TryWrite((cue, Interlocked.Increment(ref _generation)));
    public void Stop() => Interlocked.Increment(ref _generation);

    internal async Task RunAsync(HapticPcmHandler submit, CancellationToken stop, Action<bool>? ownership = null)
    {
        try { await RunCoreAsync(submit, stop, ownership).ConfigureAwait(false); }
        finally
        {
            Interlocked.Increment(ref _generation);
            while (_requests.Reader.TryRead(out _)) { }
        }
    }

    private async Task RunCoreAsync(HapticPcmHandler submit, CancellationToken stop, Action<bool>? ownership)
    {
        while (!stop.IsCancellationRequested)
        {
            var request = await _requests.Reader.ReadAsync(stop).ConfigureAwait(false);
            if (request.Generation != Volatile.Read(ref _generation)) continue;
            var samples = BuildCue(request.Cue);
            var clock = Stopwatch.StartNew();
            ulong frame = 0;
            int offset = 0;
            byte[] packet = new byte[PacketBytes];
            _active = true;
            ownership?.Invoke(true);
            try
            {
                while (offset < samples.Length)
                {
                    if (request.Generation != Volatile.Read(ref _generation)) break;
                    long due = offset / PacketBytes * 5L;
                    long delay = due - clock.ElapsedMilliseconds;
                    if (delay > 0) await Task.Delay((int)delay, stop).ConfigureAwait(false);
                    stop.ThrowIfCancellationRequested();
                    if (request.Generation != Volatile.Read(ref _generation)) break;
                    int count = Math.Min(PacketBytes, samples.Length - offset);
                    Array.Clear(packet);
                    samples.AsSpan(offset, count).CopyTo(packet);
                    submit(Format, new HapticPcmPacket(240, frame, 0, WasapiCaptureFlags.None), packet);
                    offset += count;
                    frame += 240;
                }
            }
            finally { _active = false; ownership?.Invoke(false); }
        }
    }

    internal static byte[] BuildCue(WirelessDiagnosticCue cue)
    {
        if (cue is WirelessDiagnosticCue.Left or WirelessDiagnosticCue.Right)
            return BuildCue(cue == WirelessDiagnosticCue.Left ? DualSenseGrip.Left : DualSenseGrip.Right);
        if (cue == WirelessDiagnosticCue.Stereo)
        {
            byte[] left = BuildCue(DualSenseGrip.Left);
            byte[] right = BuildCue(DualSenseGrip.Right);
            for (int i = 2; i < left.Length; i += 4) right.AsSpan(i, 2).CopyTo(left.AsSpan(i));
            return left;
        }
        // The same bounded 65–300 Hz sweep and 50 ms pulse as Mobile's calibration tools.
        bool sweep = cue == WirelessDiagnosticCue.Sweep;
        int length = sweep ? 48000 : 2400;
        const int gap = 12000;
        byte[] samples = new byte[(length * 2 + gap) * 4];
        double phase = 0;
        for (int i = 0; i < length; i++)
        {
            phase += 2 * Math.PI * (sweep ? 65 + 235.0 * i / length : 170) / 48000;
            double fade = Math.Min(1, Math.Min(i, length - 1 - i) / 384.0);
            short sample = (short)(4000 * fade * Math.Sin(phase));
            System.Buffers.Binary.BinaryPrimitives.WriteInt16LittleEndian(samples.AsSpan(i * 4), sample);
            System.Buffers.Binary.BinaryPrimitives.WriteInt16LittleEndian(samples.AsSpan((i + length + gap) * 4 + 2), sample);
        }
        return samples;
    }

    internal static byte[] BuildCue(DualSenseGrip grip)
    {
        var quad = new WasapiMixFormat(48000, 4, 16, 16, 8, 0x33, WasapiSampleEncoding.Pcm);
        byte[] samples = WasapiTestSignal.BuildHapticCue(quad, DualSenseHapticCue.Rumble, grip);
        byte[] stereo = new byte[samples.Length / 2];
        HapticChannelMap.CopyHaptics(samples, stereo, 4);
        return stereo;
    }
}
