namespace HapticBridge.UI;

internal enum ControllerMode { Idle, NativeDualSense, PrimaryGameEffects, SetupVerification }

/// <summary>Serializes the desktop workflows while the wireless session owns the virtual controller.</summary>
internal sealed class ControllerModeOwnership
{
    private Lease? _current;
    internal ControllerMode Mode => Volatile.Read(ref _current)?.Mode ?? ControllerMode.Idle;

    internal Lease? TryAcquire(ControllerMode mode)
    {
        if (mode == ControllerMode.Idle) throw new ArgumentOutOfRangeException(nameof(mode));
        var lease = new Lease(this, mode);
        return Interlocked.CompareExchange(ref _current, lease, null) is null ? lease : null;
    }

    internal sealed class Lease(ControllerModeOwnership owner, ControllerMode mode) : IDisposable
    {
        internal ControllerMode Mode => mode;
        public void Dispose() => Interlocked.CompareExchange(ref owner._current, null, this);
    }
}
