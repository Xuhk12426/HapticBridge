using System.Buffers.Binary;
using HapticBridge.Audio.Services;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Core.Models;

if (args is ["wire", var capturePath, var wirePath])
{
    try { QuantizeCapture(capturePath, wirePath); return 0; }
    catch (Exception error) when (error is IOException or InvalidDataException or UnauthorizedAccessException)
    {
        Console.Error.WriteLine(error.Message);
        return 1;
    }
}

if (args is not ["list"] and not ["check", _] and not ["record", _])
{
    Console.Error.WriteLine("Usage: HapticPcmCheck list | check OUTPUT_DIRECTORY | record OUTPUT.wav | wire CAPTURE.wav OUTPUT.pcm");
    return 2;
}

using var cancel = new CancellationTokenSource();
Console.CancelKeyPress += (_, e) => { e.Cancel = true; cancel.Cancel(); };
var endpoints = new WindowsAudioEndpointService().GetAllRenderEndpoints()
    .Where(endpoint => endpoint.IsActive && endpoint.EndpointType == AudioEndpointType.VirtualDualSense)
    .ToArray();

try
{
    var reader = new WasapiLoopbackRoute();
    foreach (var available in endpoints)
        Console.WriteLine($"{available.FriendlyName} — {reader.ReadMixFormat(available.Id)}");
    if (args is ["list"])
        return endpoints.Length > 0 ? 0 : 1;
    if (endpoints is not [var endpoint])
        throw new InvalidOperationException("Exactly one active DualSense endpoint is required for this check.");

    if (args is ["record", var file])
    {
        // Bound the wait for a game event and the file size. Retain the complete first active packet.
        using var clip = await CaptureAsync(endpoint, async token =>
        {
            Console.WriteLine("ARMED: trigger native game haptics within 45 seconds.");
            await Task.Delay(TimeSpan.FromSeconds(45), token);
        }, waitForSignal: true, cancel.Token);
        if (clip.FrameCount == 0)
            throw new InvalidOperationException("No non-silent rear-channel game audio was captured.");
        clip.WriteWave(file);
        return 0;
    }

    string directory = args[1];
    Directory.CreateDirectory(directory);
    await CheckAsync("left", true, false, token =>
        WasapiTestSignal.PlayHapticCueAsync(endpoint.Id, DualSenseHapticCue.Rumble, DualSenseGrip.Left, token));
    await CheckAsync("right", false, true, token =>
        WasapiTestSignal.PlayHapticCueAsync(endpoint.Id, DualSenseHapticCue.Rumble, DualSenseGrip.Right, token));
    await CheckAsync("stereo", true, true, token => Task.WhenAll(
        WasapiTestSignal.PlayHapticCueAsync(endpoint.Id, DualSenseHapticCue.Rumble, DualSenseGrip.Left, token),
        WasapiTestSignal.PlayHapticCueAsync(endpoint.Id, DualSenseHapticCue.Rumble, DualSenseGrip.Right, token)));
    await CheckAsync("speaker", false, false, token => WasapiTestSignal.PlayAsync(endpoint.Id, false, token));
    return 0;

    async Task CheckAsync(string name, bool left, bool right, Func<CancellationToken, Task> signal)
    {
        Console.WriteLine($"Checking {name}…");
        using var clip = await CaptureAsync(endpoint, signal, waitForSignal: false, cancel.Token);
        if (clip.FrameCount < 12_000 || (left ? clip.LeftPeak < 0.01 : clip.LeftPeak > 0.001) ||
            (right ? clip.RightPeak < 0.01 : clip.RightPeak > 0.001) ||
            (left && right && clip.SimultaneousFrames < 480))
            throw new InvalidOperationException($"The {name} capture did not match its expected channels.");
        clip.WriteWave(Path.Combine(directory, $"{name}.wav"));
    }
}
catch (Exception error) when (error is not OutOfMemoryException)
{
    Console.Error.WriteLine(error.Message);
    return 1;
}

static void QuantizeCapture(string inputPath, string outputPath)
{
    using var input = new BinaryReader(File.OpenRead(inputPath));
    if (input.ReadUInt32() != 0x46464952) throw new InvalidDataException("Expected RIFF.");
    input.ReadUInt32();
    if (input.ReadUInt32() != 0x45564157) throw new InvalidDataException("Expected WAVE.");
    bool compatible = false;
    while (input.BaseStream.Position + 8 <= input.BaseStream.Length)
    {
        uint id = input.ReadUInt32();
        uint size = input.ReadUInt32();
        long end = input.BaseStream.Position + size;
        if (end > input.BaseStream.Length) throw new InvalidDataException("Invalid WAV chunk size.");
        if (id == 0x20746d66 && size >= 16)
        {
            int format = input.ReadUInt16(), channels = input.ReadUInt16(), rate = input.ReadInt32();
            input.ReadUInt32();
            int block = input.ReadUInt16(), bits = input.ReadUInt16();
            compatible = format == 3 && channels == 2 && rate == 48000 && block == 8 && bits == 32;
        }
        if (id == 0x61746164 && compatible && size % 8 == 0)
        {
            using var output = new BinaryWriter(File.Create(outputPath));
            while (input.BaseStream.Position < end)
                output.Write(WirelessHapticServer.QuantizeFloat(input.ReadSingle()));
            return;
        }
        input.BaseStream.Position = end + (size & 1);
    }
    throw new InvalidDataException("Expected 48 kHz stereo float32 PCM.");
}

static async Task<Clip> CaptureAsync(AudioEndpointModel endpoint, Func<CancellationToken, Task> playOrWait,
    bool waitForSignal, CancellationToken cancel)
{
    var tap = new WasapiHapticCapture();
    using var signalStop = CancellationTokenSource.CreateLinkedTokenSource(cancel);
    var clip = new Clip(waitForSignal, signalStop);
    Task capture = tap.StartAsync(endpoint, clip.AddPacket, cancel);
    try
    {
        using var startTimeout = CancellationTokenSource.CreateLinkedTokenSource(cancel);
        startTimeout.CancelAfter(TimeSpan.FromSeconds(5));
        while (tap.Status.State != HapticCaptureState.Capturing)
        {
            if (capture.IsCompleted)
            {
                await capture;
                throw new InvalidOperationException("Capture stopped before opening the endpoint.");
            }
            await Task.Delay(20, startTimeout.Token);
        }

        Task signal = playOrWait(signalStop.Token);
        try
        {
            if (await Task.WhenAny(capture, signal) == capture)
                await capture;
            else
                await signal;
        }
        catch (OperationCanceledException) when (clip.IsFull && !cancel.IsCancellationRequested) { }
        finally
        {
            signalStop.Cancel();
            try { await signal; }
            catch (OperationCanceledException) when (signalStop.IsCancellationRequested) { }
        }
        cancel.ThrowIfCancellationRequested();
        if (!waitForSignal)
            await Task.Delay(100, cancel);
    }
    catch
    {
        clip.Dispose();
        throw;
    }
    finally
    {
        await tap.StopAsync();
    }

    Console.WriteLine($"Captured {tap.Status.Frames:N0} frames; saved {clip.FrameCount:N0}; " +
        $"left peak {clip.LeftPeak:F5}; right peak {clip.RightPeak:F5}; " +
        $"simultaneous {clip.SimultaneousFrames:N0}; discontinuities {tap.Status.Discontinuities}.");
    return clip;
}

sealed class Clip(bool waitForSignal, CancellationTokenSource signalStop) : IDisposable
{
    private readonly MemoryStream _samples = new();
    private HapticPcmFormat _format;
    public int FrameCount { get; private set; }
    public float LeftPeak { get; private set; }
    public float RightPeak { get; private set; }
    public int SimultaneousFrames { get; private set; }
    public bool IsFull => FrameCount > 0 && FrameCount >= _format.SampleRate * 8;

    public void AddPacket(HapticPcmFormat format, HapticPcmPacket packet, ReadOnlySpan<byte> bytes)
    {
        if (IsFull) return;
        _format = format;
        if (waitForSignal && FrameCount == 0 && !HasSignal(bytes, format))
            return;

        int frames = Math.Min(packet.FrameCount, format.SampleRate * 8 - FrameCount);
        int sampleBytes = format.FrameBytes / 2;
        for (int i = 0; i < frames * format.FrameBytes; i += format.FrameBytes)
        {
            float left = Magnitude(bytes[i..], format);
            float right = Magnitude(bytes[(i + sampleBytes)..], format);
            LeftPeak = Math.Max(LeftPeak, left);
            RightPeak = Math.Max(RightPeak, right);
            if (left > 0.01f && right > 0.01f) SimultaneousFrames++;
        }

        _samples.Write(bytes[..(frames * format.FrameBytes)]);
        FrameCount += frames;
        if (IsFull) signalStop.Cancel();
    }

    private static bool HasSignal(ReadOnlySpan<byte> bytes, HapticPcmFormat format)
    {
        for (int i = 0; i < bytes.Length; i += format.FrameBytes / 2)
            if (Magnitude(bytes[i..], format) >= 0.001f) return true;
        return false;
    }

    private static float Magnitude(ReadOnlySpan<byte> bytes, HapticPcmFormat format) =>
        format.Encoding == WasapiSampleEncoding.Float
            ? Math.Abs(BinaryPrimitives.ReadSingleLittleEndian(bytes))
            : Math.Abs((int)BinaryPrimitives.ReadInt16LittleEndian(bytes)) / 32768f;

    public void WriteWave(string path)
    {
        int bytes = checked((int)_samples.Length);
        bool floatMix = _format.Encoding == WasapiSampleEncoding.Float;
        using var file = new FileStream(path, FileMode.CreateNew, FileAccess.Write);
        using var wav = new BinaryWriter(file);
        wav.Write("RIFF"u8);
        wav.Write(bytes + (floatMix ? 50 : 36));
        wav.Write("WAVEfmt "u8);
        wav.Write(floatMix ? 18 : 16);
        wav.Write((short)(floatMix ? 3 : 1));
        wav.Write((short)2);
        wav.Write(_format.SampleRate);
        wav.Write(_format.SampleRate * _format.FrameBytes);
        wav.Write((short)_format.FrameBytes);
        wav.Write((short)_format.BitsPerSample);
        if (floatMix)
        {
            wav.Write((short)0);
            wav.Write("fact"u8);
            wav.Write(4);
            wav.Write(FrameCount);
        }
        wav.Write("data"u8);
        wav.Write(bytes);
        _samples.WriteTo(file);
    }

    public void Dispose() => _samples.Dispose();
}
