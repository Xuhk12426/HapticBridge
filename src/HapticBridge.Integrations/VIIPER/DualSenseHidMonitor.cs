using HapticBridge.Integrations.Apollo;

namespace HapticBridge.Integrations.VIIPER;

public static class DualSenseHidMonitor
{
    public static Task WatchAsync(Action<DualSenseDiagnosticReport?> update, CancellationToken stop) =>
        Task.Run(async () =>
        {
            byte[] bytes = new byte[64];
            try
            {
                while (!stop.IsCancellationRequested)
                {
                    try
                    {
                        await using var device = ViGEmDs4Hid.OpenVirtualDualSense();
                        while (!stop.IsCancellationRequested)
                        {
                            int count = await device.ReadAsync(bytes, stop).ConfigureAwait(false);
                            if (count == 0) break;
                            if (DualSenseDiagnosticReport.TryReadUsb(bytes.AsSpan(0, count), out var report))
                                update(report);
                        }
                    }
                    catch (Exception error) when (error is IOException or UnauthorizedAccessException) { }
                    update(null);
                    await Task.Delay(750, stop).ConfigureAwait(false);
                }
            }
            catch (OperationCanceledException) when (stop.IsCancellationRequested) { }
            finally { update(null); }
        }, stop);
}
