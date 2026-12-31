using HapticBridge.Core.Spatial;

namespace HapticBridge.UI;

/// <summary>Reserve both game/remote launch and actual controller ownership before a setup probe starts.</summary>
internal static class SetupVerificationReservation
{
    internal static IDisposable Acquire(PlayGate play, ControllerModeOwnership owner, Func<bool> otherControllerActivity)
    {
        if (otherControllerActivity())
            throw new InvalidOperationException("Finish gameplay, remote sessions and controller tests before verifying PC Setup.");
        var maintenance = play.BeginMaintenance();
        try
        {
            if (otherControllerActivity())
                throw new InvalidOperationException("Finish gameplay, remote sessions and controller tests before verifying PC Setup.");
            var lease = owner.TryAcquire(ControllerMode.SetupVerification) ??
                throw new InvalidOperationException("Another session owns the controller. End it before verifying PC Setup.");
            return new Reservation(maintenance, lease);
        }
        catch
        {
            maintenance.Dispose();
            throw;
        }
    }

    private sealed class Reservation(IDisposable maintenance, ControllerModeOwnership.Lease controller) : IDisposable
    {
        private int released;
        public void Dispose()
        {
            if (Interlocked.Exchange(ref released, 1) != 0) return;
            try { controller.Dispose(); }
            finally { maintenance.Dispose(); }
        }
    }
}
