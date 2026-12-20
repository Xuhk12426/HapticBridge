using System.Buffers.Binary;
using System.Runtime.InteropServices;
using HapticBridge.Audio.Native;
using HapticBridge.Audio.Wasapi;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class WasapiLoopbackTests
{
    [TestMethod]
    public void PacketContinuityToleratesBoundedClockJitterAndResetsForRealGaps()
    {
        var continuity = new WasapiPacketContinuity();
        Assert.IsFalse(continuity.Observe(new(480, 1000, 1, WasapiCaptureFlags.Discontinuity)).Reset);
        Assert.IsFalse(continuity.Observe(new(480, 1486, 2, WasapiCaptureFlags.Discontinuity)).PositionJump);
        Assert.IsFalse(continuity.Observe(new(480, 1965, 3, WasapiCaptureFlags.None)).PositionJump);
        var jitter = continuity.Observe(new(480, 2460, 4, WasapiCaptureFlags.None));
        Assert.IsTrue(jitter.PositionJump);
        Assert.IsFalse(jitter.Reset);
        Assert.AreEqual(0, jitter.SilenceFrames);
        Assert.IsTrue(continuity.Observe(new(480, 2940, 5,
            WasapiCaptureFlags.Discontinuity | WasapiCaptureFlags.TimestampError)).Reset);
        Assert.IsFalse(continuity.Observe(new(480, 3420, 6, WasapiCaptureFlags.None)).Reset);
    }

    [TestMethod]
    public void FlaggedSmallGapsAndOverlapsAreBoundedAndLargeChangesReset()
    {
        var continuity = new WasapiPacketContinuity();
        continuity.Observe(new(480, 1000, 1, WasapiCaptureFlags.None));
        var gap = continuity.Observe(new(480, 1496, 2, WasapiCaptureFlags.Discontinuity));
        Assert.AreEqual(16, gap.SilenceFrames);
        Assert.AreEqual(0, gap.SkipFrames);
        var overlap = continuity.Observe(new(480, 1960, 3, WasapiCaptureFlags.Discontinuity));
        Assert.AreEqual(16, overlap.SkipFrames);
        var large = continuity.Observe(new(480, 2600, 4, WasapiCaptureFlags.Discontinuity));
        Assert.IsTrue(large.Reset);
        Assert.AreEqual(0, large.SilenceFrames);
    }

    [TestMethod]
    public void PropertyStoreUsesWindowsSdkInterfaceAndNativePointerUnionSize()
    {
        Assert.AreEqual(new Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), typeof(IPropertyStore).GUID);
        Assert.AreEqual(IntPtr.Size == 8 ? 24 : 16, Marshal.SizeOf<PROPVARIANT>());
    }

    [TestMethod]
    public void ParsesWindowsExtensibleFormat()
    {
        var bytes = new byte[40];
        BinaryPrimitives.WriteUInt16LittleEndian(bytes, 0xFFFE);
        BinaryPrimitives.WriteUInt16LittleEndian(bytes.AsSpan(2), 4);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(4), 48000);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(8), 48000 * 16);
        BinaryPrimitives.WriteUInt16LittleEndian(bytes.AsSpan(12), 16);
        BinaryPrimitives.WriteUInt16LittleEndian(bytes.AsSpan(14), 32);
        BinaryPrimitives.WriteUInt16LittleEndian(bytes.AsSpan(16), 22);
        BinaryPrimitives.WriteUInt16LittleEndian(bytes.AsSpan(18), 32);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(20), 0x603);
        new Guid("00000003-0000-0010-8000-00AA00389B71").TryWriteBytes(bytes.AsSpan(24));

        var format = WasapiMixFormat.Parse(bytes);
        Assert.AreEqual(new WasapiMixFormat(48000, 4, 32, 32, 16, 0x603, WasapiSampleEncoding.Float), format);
        Assert.ThrowsException<FormatException>(() => WasapiMixFormat.Parse(bytes.AsSpan(0, 39)));
    }

    [TestMethod]
    public void RefusesStereoAndUnknownRearPositions()
    {
        HapticChannelMap.ValidateSource(Pcm(4, 0x33));
        HapticChannelMap.ValidateSource(Pcm(4, 0x603));
        Assert.ThrowsException<NotSupportedException>(() => HapticChannelMap.ValidateSource(Pcm(2, 3)));
        Assert.ThrowsException<NotSupportedException>(() => HapticChannelMap.ValidateSource(Pcm(4, 0)));
        Assert.ThrowsException<NotSupportedException>(() => HapticChannelMap.ValidateSource(Pcm(4, 0x33) with { SampleRate = 44100 }));
    }

    private static WasapiMixFormat Pcm(int channels, uint mask) =>
        new(48000, channels, 16, 16, channels * 2, mask, WasapiSampleEncoding.Pcm);
}
