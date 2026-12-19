using HapticBridge.Audio.Services;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Core.Models;
using System.Collections.Concurrent;
using System.Diagnostics;

if (!args.Contains("--silence"))
{
    Console.WriteLine("Use --silence to probe the default physical output with silent PCM.");
    return;
}
var output = new WindowsAudioEndpointService().GetAllRenderEndpoints()
    .FirstOrDefault(e => e.IsActive && e.IsDefault && e.EndpointType == AudioEndpointType.PhysicalPlayback);
if (output is null) { Console.WriteLine("No active default physical output."); return; }
var received = new ConcurrentQueue<HapticPcmPacket>();
var capture = new WasapiHapticCapture();
using var stop = new CancellationTokenSource(TimeSpan.FromSeconds(5));
using var playback = new WasapiStereoPlayback();
Task running = capture.StartStereoAsync(output, (_, packet, _) => received.Enqueue(packet), stop.Token);
playback.SelectOutput(output.Id);
byte[] silence = new byte[1920];
// Let the shared render client start before measuring scheduled submissions.
for (int i = 0; i < 200 && playback.RenderedFrames == 0 && !stop.IsCancellationRequested; i++)
{
    playback.Submit(silence);
    await Task.Delay(10);
}
received.Clear();
long renderedBefore = playback.RenderedFrames;
long start = Stopwatch.GetTimestamp(), maxLateTicks = 0;
for (int i = 0; i < 300; i++)
{
    long due = start + i * Stopwatch.Frequency / 100;
    long remaining = due - Stopwatch.GetTimestamp();
    if (remaining > 0) await Task.Delay(TimeSpan.FromSeconds((double)remaining / Stopwatch.Frequency));
    maxLateTicks = Math.Max(maxLateTicks, Stopwatch.GetTimestamp() - due);
    playback.Submit(silence);
}
long rendered = playback.RenderedFrames - renderedBefore;
string? error = playback.Error;
await capture.StopAsync();
await running;
var packets = received.ToList();
long gaps = 0, positivePositionDelta = 0, flags = 0, timeErrors = 0, maxQpcError = 0;
for (int i = 0; i < packets.Count; i++)
{
    var packet = packets[i];
    bool flagged = (packet.Flags & WasapiCaptureFlags.Discontinuity) != 0;
    if (flagged) flags++;
    if ((packet.Flags & WasapiCaptureFlags.TimestampError) != 0) timeErrors++;
    long gap = i == 0 ? 0 : (long)packet.DevicePositionFrames -
        (long)packets[i-1].DevicePositionFrames - packets[i-1].FrameCount;
    long qpcError = i == 0 || packet.QpcTime100Ns == 0 || packets[i-1].QpcTime100Ns == 0 ? 0 :
        (long)packet.QpcTime100Ns - (long)packets[i-1].QpcTime100Ns - packets[i-1].FrameCount * 10_000_000L / 48000;
    maxQpcError = Math.Max(maxQpcError, Math.Abs(qpcError));
    if (gap != 0) { gaps++; positivePositionDelta += Math.Max(0, gap); }
    if (flagged || gap != 0)
        Console.WriteLine($"packet={i} frames={packet.FrameCount} position={packet.DevicePositionFrames} gap={gap} qpc_error_100ns={qpcError} flags={packet.Flags}");
}
Console.WriteLine($"rendered={rendered} capture={capture.Status.Frames} packets={packets.Count} " +
    $"flags={flags} position_gaps={gaps} positive_position_delta={positivePositionDelta} timestamp_errors={timeErrors} max_qpc_error_100ns={maxQpcError} " +
    $"max_submit_late_ms={maxLateTicks * 1000.0 / Stopwatch.Frequency:F2} error={error ?? "none"}");
