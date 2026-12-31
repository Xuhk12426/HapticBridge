using HapticBridge.Audio.Services;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Core.Models;
using HapticBridge.Integrations.VIIPER;

namespace HapticBridge.UI;

public static class BackendVerification
{
    public static async Task RunAsync()
    {
        foreach (var process in System.Diagnostics.Process.GetProcessesByName("viiper"))
        {
            process.Dispose();
            throw new InvalidOperationException("VIIPER is running. End the active session before testing.");
        }
        var audio = new WindowsAudioEndpointService();
        var before = audio.GetAllRenderEndpoints().Where(e => e.IsActive).Select(e => e.Id).ToHashSet();
        using var bridge = new ViiperControllerBridge();
        var session = bridge.StartAsync();
        var capture = new WasapiHapticCapture();
        using var stop = new CancellationTokenSource(TimeSpan.FromSeconds(45));
        string? created = null;
        try
        {
            while (!bridge.IsConnected && !session.IsCompleted)
                await Task.Delay(100, stop.Token);
            if (!bridge.IsConnected) throw new InvalidOperationException(bridge.Status);
            AudioEndpointModel? endpoint = null;
            while (endpoint is null)
            {
                endpoint = audio.GetAllRenderEndpoints().FirstOrDefault(e => e.IsActive &&
                    e.EndpointType == AudioEndpointType.VirtualDualSense && !before.Contains(e.Id));
                if (endpoint is null) await Task.Delay(200, stop.Token);
            }
            created = endpoint.Id;
            long packets = 0;
            var capturing = capture.StartAsync(endpoint, (_, _, _) => Interlocked.Increment(ref packets), stop.Token);
            await WasapiTestSignal.PlayAsync(endpoint.Id, true, stop.Token);
            if (Interlocked.Read(ref packets) == 0) throw new InvalidOperationException("Production WASAPI capture received no packets.");
            if (capturing.IsFaulted) await capturing;
        }
        finally
        {
            try { await capture.StopAsync(); }
            finally
            {
                bridge.Disconnect();
                // VIIPER owns its cancellation, bounded transactions and bus
                // cleanup. Wait for that actual worker to terminate instead of
                // releasing the caller's ownership lease on an outer timeout.
                await CompleteCleanupAsync(session, created is null ? null :
                    () => audio.GetAllRenderEndpoints().Any(e => e.IsActive && e.Id == created),
                    TimeSpan.FromSeconds(10));
            }
        }
    }
    // Keep the endpoint check in a finally: a faulted controller worker
    // still owns the verification reservation until cleanup has been checked.
    internal static async Task CompleteCleanupAsync(Task session, Func<bool>? endpointStillActive, TimeSpan timeout)
    {
        try { await session; }
        finally
        {
            if (endpointStillActive is not null)
            {
                using var cleanup = new CancellationTokenSource(timeout);
                while (endpointStillActive()) await Task.Delay(200, cleanup.Token);
            }
        }
    }
}
