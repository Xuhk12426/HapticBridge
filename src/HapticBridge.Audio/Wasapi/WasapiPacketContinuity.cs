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

    internal readonly record struct Decision(bool PositionJump, bool Reset, int SilenceFrames, int SkipFrames);

    // At 48 kHz, a bounded flagged correction can preserve the partial network
    // packet. Unflagged position movement alone does not prove missing PCM.
    private const int MaximumCorrection = 48;

    internal Decision Observe(HapticPcmPacket packet)
    {
        bool flagged = (packet.Flags & WasapiCaptureFlags.Discontinuity) != 0;
        bool valid = packet.QpcTime100Ns != 0 && (packet.Flags & WasapiCaptureFlags.TimestampError) == 0;
        bool jump = false, reset = false;
        int silence = 0, skip = 0;
        if (_previousValid && valid)
        {
            bool forward = packet.DevicePositionFrames >= _nextPosition;
            ulong distance = forward ? packet.DevicePositionFrames - _nextPosition : _nextPosition - packet.DevicePositionFrames;
            jump = distance > PositionTolerance;
            if (jump)
            {
                if (distance > MaximumCorrection || (!forward && distance >= (ulong)packet.FrameCount)) reset = true;
                else if (flagged)
                {
                    if (forward) silence = (int)distance;
                    else skip = (int)distance;
                }
            }
        }
        else if (_seen) reset = flagged;
        _seen = true;
        _previousValid = valid;
        _nextPosition = valid ? packet.DevicePositionFrames + (uint)packet.FrameCount : 0;
        return new(jump, reset, silence, skip);
    }

}
