namespace HapticBridge.Audio.Wasapi;

internal static class HapticChannelMap
{
    internal static void ValidateSource(WasapiMixFormat source)
    {
        // WAVEFORMATEXTENSIBLE stores lanes in mask order: FL, FR, then BL/BR or SL/SR.
        if (!source.IsSupported || source.Channels != 4 || source.SpeakerMask is not (0x33 or 0x603))
            throw new NotSupportedException($"Expected four 48 kHz DualSense channels with named front and rear lanes. Observed {source}.");
    }

    internal static void CopyHaptics(ReadOnlySpan<byte> source, Span<byte> stereo, int stereoFrameBytes)
    {
        int sourceFrameBytes = stereoFrameBytes * 2;
        for (int offset = 0; offset < stereo.Length; offset += stereoFrameBytes)
        {
            source.Slice(stereoFrameBytes + offset * 2, stereoFrameBytes)
                .CopyTo(stereo.Slice(offset, stereoFrameBytes));
        }
    }

}
