using System.Runtime.InteropServices;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Core.Models;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class HapticPcmCaptureTests
{
    [TestMethod]
    public void PcmCopyPreservesStereoAndExcludesFrontOnlyAudio()
    {
        // Frames carry left-only, right-only, both grips, and front-only audio.
        short[] source = [1000, -2000, short.MinValue, 0, -10, 20, 0, short.MaxValue,
            79, 90, -2222, 9999, 123, -456, 0, 0];
        var stereo = new short[8];
        HapticChannelMap.CopyHaptics(MemoryMarshal.AsBytes(source.AsSpan()),
            MemoryMarshal.AsBytes(stereo.AsSpan()), stereoFrameBytes: 4);
        CollectionAssert.AreEqual(new short[] { short.MinValue, 0, 0, short.MaxValue, -2222, 9999, 0, 0 }, stereo);
    }

    [TestMethod]
    public void FloatCopyPreservesNativeBitsAboveFullScaleAndNegativeZero()
    {
        float[] source = [0.6f, 0.2f, -0.0f, 1.375f, -0.01f, 0.5f, -1.5f, 0.125f];
        var stereo = new byte[16];
        var format = new HapticPcmFormat(48000, WasapiSampleEncoding.Float, 32);
        HapticChannelMap.CopyHaptics(MemoryMarshal.AsBytes(source.AsSpan()), stereo, format.FrameBytes);
        float[] expected = [-0.0f, 1.375f, -1.5f, 0.125f];
        CollectionAssert.AreEqual(MemoryMarshal.AsBytes(expected.AsSpan()).ToArray(), stereo);
    }

    [TestMethod]
    public async Task RejectsNonDualSenseAndCanRestartAfterCancellationBeforeOpening()
    {
        var tap = new WasapiHapticCapture();
        Assert.AreEqual(HapticCaptureState.Idle, tap.Status.State);
        var source = new AudioEndpointModel { Id = "unused-by-test", IsActive = true };
        HapticPcmHandler handler = (_, _, _) => Assert.Fail("Canceled capture should not publish.");
        Assert.ThrowsException<ArgumentException>(() => tap.StartAsync(source, handler));
        source.EndpointType = AudioEndpointType.VirtualDualSense;

        for (int attempt = 0; attempt < 2; attempt++)
        {
            Task completion = tap.StartAsync(source, handler, new CancellationToken(canceled: true));
            Assert.AreSame(completion, tap.StopAsync());
            await completion;
            Assert.AreEqual(new HapticCaptureStatus(HapticCaptureState.Stopped, null, 0, 0, null), tap.Status);
        }
    }
}
