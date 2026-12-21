using HapticBridge.Audio.Services;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Core.Models;
using HapticBridge.Integrations.VIIPER;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class PcSetupLiveTests
{
    [TestMethod]
    public async Task VirtualDualSenseAndProductionCapture()
    {
        if (Environment.GetEnvironmentVariable("HB_LIVE_PC_SETUP") != "1")
            Assert.Inconclusive("Opt-in configured Windows PC test.");
        var audio = new WindowsAudioEndpointService();
        var before = audio.GetAllRenderEndpoints().Where(e => e.IsActive).Select(e => e.Id).ToHashSet();
        using var bridge = new ViiperControllerBridge();
        var session = bridge.StartAsync();
        var capture = new WasapiHapticCapture();
        using var stop = new CancellationTokenSource(TimeSpan.FromSeconds(45));
        try
        {
            while (!bridge.IsConnected && !session.IsCompleted)
                await Task.Delay(100, stop.Token);
            Assert.IsTrue(bridge.IsConnected, bridge.Status);
            AudioEndpointModel? endpoint = null;
            while (endpoint is null)
            {
                endpoint = audio.GetAllRenderEndpoints().FirstOrDefault(e => e.IsActive &&
                    e.EndpointType == AudioEndpointType.VirtualDualSense && !before.Contains(e.Id));
                if (endpoint is null) await Task.Delay(200, stop.Token);
            }
            long packets = 0;
            var capturing = capture.StartAsync(endpoint, (_, _, _) => Interlocked.Increment(ref packets), stop.Token);
            await WasapiTestSignal.PlayAsync(endpoint.Id, true, stop.Token);
            Assert.IsTrue(Interlocked.Read(ref packets) > 0, "Production WASAPI capture received no packets.");
            Assert.IsFalse(capturing.IsFaulted, capturing.Exception?.ToString());
        }
        finally
        {
            try { await capture.StopAsync(); }
            finally
            {
                bridge.Disconnect();
                await session.WaitAsync(TimeSpan.FromSeconds(15));
            }
        }
    }
}
