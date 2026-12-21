using System.Buffers.Binary;
using System.IO;
using HapticBridge.Audio.Wasapi;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class WirelessControllerTests
{
    [TestMethod]
    public async Task RejectsInvalidReportAndReleasesHeldInput()
    {
        byte[] data = new byte[40];
        data[8] = 1;
        data[9] = 3;
        BinaryPrimitives.WriteUInt16BigEndian(data.AsSpan(10), 0x120);
        data[12] = 0;
        data[13] = 255;
        data[14] = data[15] = 128;
        data[16] = 255;
        BinaryPrimitives.WriteUInt32BigEndian(data.AsSpan(20), 1);
        data[28] = 1;
        data[29] = 9;
        using var bytes = new MemoryStream(data);
        var states = new List<WirelessControllerState>();
        await Assert.ThrowsExceptionAsync<IOException>(() =>
            WirelessControllerReader.RunAsync(bytes, states.Add, CancellationToken.None));
        CollectionAssert.AreEqual(new[]
        {
            new WirelessControllerState(true, 0x120, 3, 0, 255, 128, 128, 255, 0),
            WirelessControllerState.Unavailable
        }, states);
    }

    [TestMethod]
    public async Task BufferedReportsSurviveSlowLocalInputHandling()
    {
        byte[] data = new byte[40];
        for (int offset = 0; offset < data.Length; offset += 20)
        {
            data[offset + 8] = 1;
            data[offset + 9] = 8;
        }
        BinaryPrimitives.WriteUInt32BigEndian(data.AsSpan(20), 1);
        BinaryPrimitives.WriteUInt32BigEndian(data.AsSpan(24), 500);
        using var stream = new MemoryStream(data);
        var states = new List<WirelessControllerState>();
        await Assert.ThrowsExceptionAsync<EndOfStreamException>(() =>
            WirelessControllerReader.RunAsync(stream, state =>
            {
                states.Add(state);
                if (states.Count == 1) Thread.Sleep(500);
            }, CancellationToken.None));
        Assert.AreEqual(3, states.Count);
        Assert.IsTrue(states[1].Attached);
        Assert.AreEqual(WirelessControllerState.Unavailable, states[2]);
    }

    [TestMethod]
    public async Task DelayedInputReleasesButtonsAndResumesOnlyWithFreshState()
    {
        byte[] data = new byte[60];
        for (int i = 0; i < 3; ++i)
        {
            BinaryPrimitives.WriteUInt32BigEndian(data.AsSpan(i * 20), (uint)i);
            data[i * 20 + 8] = 1;
            data[i * 20 + 9] = (byte)i;
        }
        using var stream = new MemoryStream(data);
        var states = new List<WirelessControllerState>();
        var clock = System.Diagnostics.Stopwatch.StartNew();
        await Assert.ThrowsExceptionAsync<EndOfStreamException>(() =>
            WirelessControllerReader.RunAsync(stream, state =>
            {
                states.Add(state);
                if (states.Count == 1) Thread.Sleep(240);
                if (states.Count == 2)
                    BinaryPrimitives.WriteUInt32BigEndian(data.AsSpan(44), (uint)clock.ElapsedMilliseconds);
            }, CancellationToken.None));
        Assert.AreEqual(4, states.Count);
        Assert.AreEqual(WirelessControllerState.Unavailable, states[1]);
        Assert.AreEqual(2, (int)states[2].Hat);
        Assert.AreEqual(WirelessControllerState.Unavailable, states[3]);
    }

    [TestMethod]
    public async Task PartialReportTimesOutWithoutPublishingIt()
    {
        using var stream = new PartialReportStream();
        using var stop = new CancellationTokenSource(TimeSpan.FromSeconds(3));
        var states = new List<WirelessControllerState>();
        var error = await Assert.ThrowsExceptionAsync<IOException>(() =>
            WirelessControllerReader.RunAsync(stream, states.Add, stop.Token, companion: true));
        StringAssert.Contains(error.Message, "after 0 reports");
        CollectionAssert.AreEqual(new[] { WirelessControllerState.Unavailable }, states);
    }

    private sealed class PartialReportStream : MemoryStream
    {
        private bool _sent;
        public override async ValueTask<int> ReadAsync(Memory<byte> buffer, CancellationToken cancellationToken = default)
        {
            if (!_sent)
            {
                _sent = true;
                buffer.Span[..7].Clear();
                return 7;
            }
            await Task.Delay(Timeout.Infinite, cancellationToken);
            return 0;
        }
    }

    [TestMethod]
    public async Task SilenceTimesOutEvenWhenPeerKeepsStreamOpen()
    {
        using var stream = new UnresponsiveStream();
        using var stop = new CancellationTokenSource(TimeSpan.FromSeconds(3));
        var states = new List<WirelessControllerState>();
        var error = await Assert.ThrowsExceptionAsync<IOException>(() =>
            WirelessControllerReader.RunAsync(stream, states.Add, stop.Token));
        StringAssert.Contains(error.Message, "timed out");
        CollectionAssert.AreEqual(new[] { WirelessControllerState.Unavailable }, states);
    }

    private sealed class UnresponsiveStream : MemoryStream
    {
        public override async ValueTask<int> ReadAsync(Memory<byte> buffer, CancellationToken cancellationToken = default)
        {
            await Task.Delay(Timeout.Infinite, cancellationToken);
            return 0;
        }
    }

    [TestMethod]
    public async Task InvalidCompanionContactCancelsTheCurrentState()
    {
        byte[] data = new byte[42];
        data[8] = 1;
        data[9] = 8;
        data[12] = data[13] = data[14] = data[15] = 128;
        BinaryPrimitives.WriteUInt16BigEndian(data.AsSpan(20), 1920);
        data[24] = 128;
        using var stream = new MemoryStream(data);
        var states = new List<WirelessControllerState>();
        await Assert.ThrowsExceptionAsync<IOException>(() =>
            WirelessControllerReader.RunAsync(stream, states.Add, CancellationToken.None, companion: true));
        CollectionAssert.AreEqual(new[] { WirelessControllerState.Unavailable }, states);
    }
}
