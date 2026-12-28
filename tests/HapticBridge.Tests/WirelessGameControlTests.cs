using HapticBridge.Audio.Wasapi;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class WirelessGameControlTests
{
    [TestMethod]
    public void GameControlCodecValidatesAndRoundTrips()
    {
        var parsed = WirelessGameControl.Parse(WirelessGameControl.Encode(7, "steam-730", .42, true, true));
        Assert.AreEqual(7L, parsed.Revision);
        Assert.AreEqual("steam-730", parsed.GameId);
        Assert.AreEqual(.42, parsed.Strength, 1e-12);
        Assert.IsTrue(parsed.UniversalSpatial);
        Assert.IsTrue(parsed.Launch);
        Assert.ThrowsException<ArgumentOutOfRangeException>(() => WirelessGameControl.Encode(-1, "steam-1", .4, false));
        Assert.ThrowsException<InvalidDataException>(() => WirelessGameControl.Parse("HBG1"u8.ToArray()));
        byte[] bad = WirelessGameControl.Encode(1, "steam-1", .4, false);
        bad[^1] = 2;
        Assert.ThrowsException<InvalidDataException>(() => WirelessGameControl.Parse(bad));
    }

    [TestMethod]
    public void NegotiatedControllerFrameDispatchesBoundedCommand()
    {
        byte[] command = WirelessGameControl.Encode(4, "steam-42", .75, false);
        byte[] frame = new byte[45 + command.Length];
        frame[9] = 8;
        frame[12] = frame[13] = frame[14] = frame[15] = 128;
        frame[42] = WirelessGameControl.Flag;
        frame[43] = 128; frame[44] = (byte)command.Length;
        command.CopyTo(frame, 45);
        var received = new List<WirelessGameControlRequest>();
        using var input = new MemoryStream(frame);
        Assert.ThrowsExceptionAsync<EndOfStreamException>(() => WirelessControllerReader.RunAsync(input,
            _ => { }, CancellationToken.None, companion: true, latency: new WirelessLatency(),
            gameControlProtocol: true, gameControlRequest: received.Add)).GetAwaiter().GetResult();
        Assert.AreEqual(1, received.Count);
        Assert.AreEqual("steam-42", received[0].GameId);
        Assert.AreEqual(.75, received[0].Strength);
    }

    [TestMethod]
    public void RequiresDesktopPerDeviceOptInAndApplicationAcceptance()
    {
        var enabled = CompanionGameControl.IsEnabledForDevice;
        var apply = CompanionGameControl.Apply;
        try
        {
            CompanionGameControl.IsEnabledForDevice = id => id == "paired-device";
            CompanionGameControl.Apply = _ => true;
            Assert.IsFalse(CompanionGameControl.TryApplyAuthenticated("other", "steam-730", .5, true, 1));
            Assert.IsTrue(CompanionGameControl.TryApplyAuthenticated("paired-device", "steam-730", .5, true, 1));
            CompanionGameControl.Apply = _ => false;
            Assert.IsFalse(CompanionGameControl.TryApplyAuthenticated("paired-device", "steam-730", .5, true, 2));
        }
        finally { CompanionGameControl.IsEnabledForDevice = enabled; CompanionGameControl.Apply = apply; }
    }
}
