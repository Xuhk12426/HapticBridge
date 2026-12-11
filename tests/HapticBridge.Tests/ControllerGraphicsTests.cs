using System.Buffers.Binary;
using System.Diagnostics;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Integrations.Apollo;
using HapticBridge.Integrations.VIIPER;
using HapticBridge.UI.ViewModels;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class ControllerGraphicsTests
{
    [TestMethod]
    public void GeneratedAndUsbDecodersExposeComparableState()
    {
        var input = new Ds4ReportEx
        {
            Buttons = 0x4361, SpecialButtons = 3, ThumbLX = 0, ThumbLY = 255, ThumbRX = 143,
            ThumbRY = 111, TriggerL = 41, TriggerR = 255, GyroX = -160, AccelZ = 8192,
            Touch1Active = true, Touch1TrackingId = 9, Touch1X = 1919, Touch1Y = 1079
        };
        byte[] v5 = new byte[ViiperV5InputFrame.Size];
        ViiperV5InputFrame.Write(input, 10, v5);
        byte[] usb = new byte[64];
        usb[0] = 1;
        usb[1] = 0; usb[2] = 255; usb[3] = 143; usb[4] = 111;
        usb[5] = 41; usb[6] = 255;
        usb[8] = 0x61; usb[9] = 0x43; usb[10] = 3;
        BinaryPrimitives.WriteInt16LittleEndian(usb.AsSpan(16), -160);
        BinaryPrimitives.WriteInt16LittleEndian(usb.AsSpan(26), 8192);
        usb[33] = 9; usb[34] = 0x7f; usb[35] = 0x77; usb[36] = 0x43;
        usb[37] = 0x80;
        Assert.IsTrue(DualSenseDiagnosticReport.TryReadUsb(usb, out var decoded));
        Assert.AreEqual(ViiperV5InputFrame.Describe(v5), decoded);
        usb[36] = 0x50;
        Assert.IsFalse(DualSenseDiagnosticReport.TryReadUsb(usb, out _));
    }

    [TestMethod]
    public void ShortPressesAndTouchIdentitiesSurviveRefreshWithoutJoiningGestures()
    {
        var display = new ControllerTestDisplayState();
        var marks = new TouchSegment[ControllerTestDisplayState.TrailCapacity];
        var neutral = DualSenseDiagnosticReport.Neutral;
        var first = new DiagnosticTouch(true, 9, 200, 110);
        var second = new DiagnosticTouch(true, 4, 1200, 750);
        long now = 10 * Stopwatch.Frequency;
        var down = neutral with { Buttons = 0x20120, Hat = 1, First = first, Second = second };
        display.Update(ControllerTestSource.Generated, down, now);
        display.Update(ControllerTestSource.Generated, down with
        {
            First = first with { X = 250 }, Second = second with { Y = 730 }
        }, now + 1);
        display.Update(ControllerTestSource.Generated, neutral, now + 2);
        display.Update(ControllerTestSource.Generated, neutral with { First = first with { X = 1000 } }, now + 3);
        var frame = display.Sample(now + 4, marks);
        Assert.AreEqual(0x20120u, frame.Pressed);
        Assert.AreEqual(3, frame.Directions);
        Assert.AreEqual(2, frame.Segments);
        Assert.AreEqual(0, marks[0].Slot);
        Assert.AreEqual(1, marks[1].Slot);
        Assert.AreEqual(0u, display.Sample(now + 5, marks).Pressed);
        display.Update(ControllerTestSource.WindowsHid, neutral, now + 6);
        Assert.AreEqual(ControllerTestSource.WindowsHid, display.Sample(now + 7, marks).Source);
        var stale = display.Sample(now + Stopwatch.Frequency, marks);
        Assert.AreEqual(ControllerTestSource.None, stale.Source);
        Assert.AreEqual(0, stale.Segments);
        Assert.AreEqual(neutral, stale.Report);
    }

    [TestMethod]
    public void ReleasedTrailsExpireWhileSourceRemainsConnected()
    {
        var display = new ControllerTestDisplayState();
        var marks = new TouchSegment[ControllerTestDisplayState.TrailCapacity];
        var neutral = DualSenseDiagnosticReport.Neutral;
        var contact = new DiagnosticTouch(true, 7, 120, 190);
        long now = Stopwatch.Frequency;
        display.Update(ControllerTestSource.WindowsHid, neutral with { First = contact }, now - 1);
        display.Update(ControllerTestSource.WindowsHid, neutral with { First = contact with { X = 200 } }, now);
        display.Update(ControllerTestSource.WindowsHid, neutral, now + 1);
        display.Update(ControllerTestSource.WindowsHid, neutral, now + Stopwatch.Frequency * 4 / 10);
        display.Update(ControllerTestSource.WindowsHid, neutral, now + Stopwatch.Frequency * 8 / 10);
        long expiration = now + ControllerTestDisplayState.TrailLifetime;
        var fading = display.Sample(expiration - 1, marks);
        Assert.AreEqual(1, fading.Segments);
        Assert.IsFalse(fading.Report.First.Active);
        var expired = display.Sample(expiration, marks);
        Assert.AreEqual(0, expired.Segments);
        Assert.AreEqual(ControllerTestSource.WindowsHid, expired.Source);
    }

    [TestMethod]
    public void DiagnosticStereoAndCalibrationCuesKeepChannelsIndependent()
    {
        byte[] left = WirelessHapticCueSource.BuildCue(WirelessDiagnosticCue.Left);
        byte[] right = WirelessHapticCueSource.BuildCue(WirelessDiagnosticCue.Right);
        byte[] stereo = WirelessHapticCueSource.BuildCue(WirelessDiagnosticCue.Stereo);
        for (int i = 0; i < stereo.Length; i += 4)
        {
            Assert.AreEqual(BinaryPrimitives.ReadInt16LittleEndian(left.AsSpan(i)),
                BinaryPrimitives.ReadInt16LittleEndian(stereo.AsSpan(i)));
            Assert.AreEqual(BinaryPrimitives.ReadInt16LittleEndian(right.AsSpan(i + 2)),
                BinaryPrimitives.ReadInt16LittleEndian(stereo.AsSpan(i + 2)));
        }
        foreach (var cue in new[] { WirelessDiagnosticCue.Pulse, WirelessDiagnosticCue.Sweep })
        {
            byte[] data = WirelessHapticCueSource.BuildCue(cue);
            bool playedLeft = false, playedRight = false;
            for (int i = 0; i < data.Length; i += 4)
            {
                int a = BinaryPrimitives.ReadInt16LittleEndian(data.AsSpan(i));
                int b = BinaryPrimitives.ReadInt16LittleEndian(data.AsSpan(i + 2));
                if (Math.Abs(a) > 4000 || Math.Abs(b) > 4000 || (a != 0 && b != 0))
                    Assert.Fail("The diagnostic cue exceeded its safe level or overlapped grips.");
                playedLeft |= a != 0;
                playedRight |= b != 0;
            }
            Assert.IsTrue(playedLeft && playedRight);
        }
    }
}
