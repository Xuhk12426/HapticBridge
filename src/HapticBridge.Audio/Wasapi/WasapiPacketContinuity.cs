namespace HapticBridge.Audio.Wasapi;

/// <summary>Separates device-clock rounding from gaps that require a new PCM frame.</summary>
internal sealed class WasapiPacketContinuity
{
    // Shared-mode positions on the tested 48 kHz endpoint varied by up to six
    // frames across consecutive 480-frame packets. Bound the tolerated jitter.
    private const long PositionTolerance = 8;
    private bool _seen;
    private bool _previousValid;
    private ulong _nextPosition;

    internal bool RequiresReset(HapticPcmPacket packet)
    {
        bool flagged = (packet.Flags & WasapiCaptureFlags.Discontinuity) != 0;
        bool valid = packet.QpcTime100Ns != 0 && (packet.Flags & WasapiCaptureFlags.TimestampError) == 0;
        bool reset = false;
        if (_previousValid && valid)
        {
            ulong distance = packet.DevicePositionFrames >= _nextPosition
                ? packet.DevicePositionFrames - _nextPosition : _nextPosition - packet.DevicePositionFrames;
            reset = distance > PositionTolerance;
        }
        else if (_seen) reset = flagged;
        _seen = true;
        _previousValid = valid;
        _nextPosition = valid ? packet.DevicePositionFrames + (uint)packet.FrameCount : 0;
        return reset;
    }
}
