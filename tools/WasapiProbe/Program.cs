using HapticBridge.Audio.Services;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Core.Models;

if (!args.Contains("--silence"))
{
    Console.WriteLine("Use --silence to probe the default physical output with silent PCM.");
    return;
}
var output = new WindowsAudioEndpointService().GetAllRenderEndpoints()
    .FirstOrDefault(e => e.IsActive && e.IsDefault && e.EndpointType == AudioEndpointType.PhysicalPlayback);
if (output is null) { Console.WriteLine("No active default physical output."); return; }
var packets = new List<HapticPcmPacket>();
var capture = new WasapiHapticCapture();
using var stop = new CancellationTokenSource(TimeSpan.FromSeconds(5));
using var playback = new WasapiStereoPlayback();
Task running = capture.StartStereoAsync(output, (_, packet, _) => packets.Add(packet), stop.Token);
playback.SelectOutput(output.Id);
byte[] silence = new byte[1920];
for (int i = 0; i < 300; i++)
{
    playback.Submit(silence);
    await Task.Delay(10);
}
long rendered = playback.RenderedFrames;
string? error = playback.Error;
await capture.StopAsync();
await running;
long gaps = 0, missing = 0, flags = 0, timeErrors = 0;
for (int i = 0; i < packets.Count; i++)
{
    var packet = packets[i];
    bool flagged = (packet.Flags & WasapiCaptureFlags.Discontinuity) != 0;
    if (flagged) flags++;
    if ((packet.Flags & WasapiCaptureFlags.TimestampError) != 0) timeErrors++;
    long gap = i == 0 ? 0 : (long)packet.DevicePositionFrames -
        (long)packets[i-1].DevicePositionFrames - packets[i-1].FrameCount;
    if (gap != 0) { gaps++; missing += Math.Max(0, gap); }
    if (flagged || gap != 0)
        Console.WriteLine($"packet={i} frames={packet.FrameCount} position={packet.DevicePositionFrames} gap={gap} flags={packet.Flags}");
}
Console.WriteLine($"rendered={rendered} capture={capture.Status.Frames} packets={packets.Count} " +
    $"flags={flags} position_gaps={gaps} missing_frames={missing} timestamp_errors={timeErrors} error={error ?? "none"}");
