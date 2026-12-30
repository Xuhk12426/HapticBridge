using HapticBridge.UI.Views;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public class GameFeatureCompatibilityTests
{
    [TestMethod]
    public void CompactStatesDoNotClaimUnverifiedCompatibility()
    {
        var rows=GameFeatureCompatibility.Describe(new(false,true,false,false,true,true,true,false,true,true,true,1,true));
        var status=rows.ToDictionary(x=>x.Feature);
        Assert.AreEqual("?",status["Native game haptics"].Symbol);
        Assert.AreEqual("Configured",status["Spatial haptics"].Status);
        StringAssert.Contains(status["Spatial haptics"].Detail,"Universal stereo fallback");
        Assert.AreEqual("?",status["Game event integration"].Symbol);
        Assert.AreEqual("Not qualified",status["Automatic integration"].Status);
        Assert.AreEqual("Deferred · unavailable",status["AI audio separation"].Status);
        StringAssert.Contains(status["Game haptic profile"].Detail,"physical fidelity unverified");
        Assert.AreEqual("?",status["AI adaptive profiling"].Symbol);
        Assert.AreEqual("Files present",status["AI adaptive profiling"].Status);
        StringAssert.Contains(status["AI adaptive profiling"].Detail,"performance is unverified");
        Assert.AreEqual("Host reachable",status["Remote play"].Status);
        StringAssert.Contains(status["Remote play"].Detail,"separately");
        Assert.IsTrue(rows.All(x=>x.Status.Length<=24));
    }

    [TestMethod]
    public void InvalidatedBuildDoesNotReportLaunchCompatibility()
    {
        var rows=GameFeatureCompatibility.Describe(new(false,true,true,true,true,true,true,true,true,true,false,1,true));
        var status=rows.ToDictionary(x=>x.Feature);
        Assert.AreEqual("Refresh required",status["PC launch"].Status);
        Assert.AreEqual("!",status["PC launch"].Symbol);
        Assert.AreEqual("Unavailable",status["Spatial haptics"].Status);
        Assert.AreEqual("Unavailable",status["Game haptic profile"].Status);
        Assert.AreEqual("Unverified",status["Native game haptics"].Status);
        Assert.AreEqual("Unavailable",status["Phone game controls"].Status);
        Assert.AreEqual("Unavailable",status["AI adaptive profiling"].Status);
    }

    [TestMethod]
    public void UnfamiliarGameDoesNotRequireLocalAiOrProfile()
    {
        var status=GameFeatureCompatibility.Describe(new(false,true,false,false,true,true,false,false,false,true,false,0,false)).ToDictionary(x=>x.Feature);
        Assert.AreEqual("Configured",status["Spatial haptics"].Status);
        Assert.AreEqual("Not required",status["Game haptic profile"].Status);
        Assert.AreEqual("Not applicable",status["AI adaptive profiling"].Status);
    }

    [TestMethod]
    public void DesktopDoesNotSuggestGameSpecificAiOrPhoneApproval()
    {
        var status=GameFeatureCompatibility.Describe(new(true,true,false,false,true,false,false,false,false,false,true,0,false)).ToDictionary(x=>x.Feature);
        Assert.AreEqual("Not applicable",status["PC launch"].Status);
        Assert.AreEqual("Not applicable",status["AI adaptive profiling"].Status);
        Assert.AreEqual("Not applicable",status["Phone game controls"].Status);
        Assert.AreEqual("Off",status["Spatial haptics"].Status);
        Assert.AreEqual("?",status["Remote play"].Symbol);
    }
}
