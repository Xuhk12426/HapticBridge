using HapticBridge.UI.Views;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public class GameFeatureCompatibilityTests
{
    [TestMethod]
    public void FileHintsAndSavedSettingsAreNotClaimedAsPhysicalCompatibility()
    {
        var rows=GameFeatureCompatibility.Describe(new(false,true,false,false,true,true,true,false,true,true,true,1,true));
        var status=rows.ToDictionary(x=>x.Feature,x=>x.Status);
        StringAssert.Contains(status["Game-authored native haptics"],"unverified");
        StringAssert.Contains(status["Spatial audio fallback"],"experimental");
        StringAssert.Contains(status["Developer / middleware events"],"runtime unverified");
        StringAssert.Contains(status["Custom PC profile"],"physical fidelity unverified");
        StringAssert.Contains(status["Optional local AI"],"model performance unverified");
        StringAssert.Contains(status["Remote play"],"mapping");
    }

    [TestMethod]
    public void InvalidatedBuildDoesNotReportLaunchCompatibility()
    {
        var rows=GameFeatureCompatibility.Describe(new(false,true,true,true,true,true,true,true,true,true,false,1,true));
        var status=rows.ToDictionary(x=>x.Feature,x=>x.Status);
        StringAssert.Contains(status["PC launch"],"Build changed");
        StringAssert.Contains(status["Spatial audio fallback"],"Unavailable");
        StringAssert.Contains(status["Custom PC profile"],"Build must be available");
        StringAssert.Contains(status["Game-authored native haptics"],"unverified");
    }
}
