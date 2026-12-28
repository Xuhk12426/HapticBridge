using HapticBridge.Audio.Wasapi;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class CompanionGameControlTests
{
    [TestMethod]
    public void AppliesOnlyBoundedCommandsAfterTransportDelegateAccepts()
    {
        var received = new List<CompanionGameControl.Update>();
        var enabled=CompanionGameControl.IsEnabledForDevice;
        var previous = CompanionGameControl.Apply;
        try
        {
            CompanionGameControl.IsEnabledForDevice = id => id=="paired-phone";
            CompanionGameControl.Apply = update => { received.Add(update); return true; };
            Assert.IsTrue(CompanionGameControl.TryApplyAuthenticated("paired-phone", "steam-42", .6, true, 1));
            Assert.AreEqual(1, received.Count);
            Assert.AreEqual("steam-42", received[0].GameId);
            Assert.IsFalse(CompanionGameControl.TryApplyAuthenticated("paired-phone", "../profile", .6, true, 2));
            Assert.IsFalse(CompanionGameControl.TryApplyAuthenticated("paired-phone", "steam-42", double.NaN, true, 2));
            Assert.IsFalse(CompanionGameControl.TryApplyAuthenticated("paired-phone", "steam-42", 1.01, true, 2));
            Assert.IsFalse(CompanionGameControl.TryApplyAuthenticated("paired-phone", "steam-42", .6, true, -1));
            CompanionGameControl.Apply = _ => false;
            Assert.IsFalse(CompanionGameControl.TryApplyAuthenticated("paired-phone", "steam-42", .6, false, 2));
            Assert.AreEqual(1, received.Count);
        }
        finally { CompanionGameControl.IsEnabledForDevice=enabled; CompanionGameControl.Apply = previous; }
    }
}
