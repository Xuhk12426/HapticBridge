using HapticBridge.Core.Spatial;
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

    [TestMethod]
    public void WireEvidenceDoesNotQualifyRuntimeIsolationGameplayOrHardware()
    {
        var layout=new UnityRuntimeLayout("2019.4.40f1","Mono",true,true,"static layout");
        var runtime=new RuntimeDiscovery("Windows x64",[new RuntimeImport("Unity","UnityPlayer.dll","PE dependency")],UnityLayout:layout);
        var evidence=new FeedGenerationEvidence(4,true,5,3,100,100);
        var inputs=new GameFeatureCompatibility.Inputs(false,true,false,false,true,true,true,true,true,true,true,0,false,runtime,evidence);
        var rows=GameFeatureCompatibility.Describe(inputs).ToDictionary(x=>x.Feature);
        Assert.AreEqual("Candidate layout",rows["Runtime candidate"].Status);
        Assert.AreEqual("✓",rows["Runtime candidate"].Symbol);
        Assert.AreEqual("✓",rows["Source metadata"].Symbol);
        Assert.AreEqual(5L,rows["Source metadata"].ReportedCount);
        Assert.AreEqual("Spectrum reported",rows["Individual live sources"].Status);
        Assert.AreEqual(3L,rows["Individual live sources"].ReportedCount);
        foreach(string feature in new[]{"Loaded runtime","API / ABI","Individual live sources","Gameplay integration","Automatic integration","Physical controller"})
            Assert.AreEqual("?",rows[feature].Symbol,feature);
        StringAssert.Contains(rows["Individual live sources"].Detail,"not independently verified");
        Assert.AreEqual("Not qualified",rows["Automatic integration"].Status);

        var metadataOnly=GameFeatureCompatibility.Describe(inputs with{FeedEvidence=evidence with{PositiveSpectrumRecords=0}}).ToDictionary(x=>x.Feature);
        Assert.AreEqual("✓",metadataOnly["Source metadata"].Symbol);
        Assert.AreEqual("Unverified",metadataOnly["Individual live sources"].Status);
        Assert.IsNull(metadataOnly["Individual live sources"].ReportedCount);
        foreach(var invalid in new[]{inputs with{FeedEvidence=evidence with{Connected=false}},
            inputs with{FeedEvidence=null},inputs with{ExplicitFeed=false}})
        {
            var status=GameFeatureCompatibility.Describe(invalid).ToDictionary(x=>x.Feature);
            Assert.AreEqual("Unverified",status["Source metadata"].Status);
            Assert.AreEqual("Unverified",status["Individual live sources"].Status);
            Assert.IsNull(status["Source metadata"].ReportedCount);
        }
        var unavailable=GameFeatureCompatibility.Describe(inputs with{Invalidated=true}).ToDictionary(x=>x.Feature);
        Assert.AreEqual("Unavailable",unavailable["Source metadata"].Status);
        Assert.AreEqual("Unavailable",unavailable["Individual live sources"].Status);
        Assert.IsNull(unavailable["Source metadata"].ReportedCount);
        var desktop=GameFeatureCompatibility.Describe(inputs with{Desktop=true}).ToDictionary(x=>x.Feature);
        Assert.AreEqual("Not applicable",desktop["Runtime candidate"].Status);
        Assert.AreEqual("Not applicable",desktop["Source metadata"].Status);
        Assert.AreEqual("Not applicable",desktop["Physical controller"].Status);
    }

    [TestMethod]
    public void CurrentSessionRequiresExactSelectedGameBuildAndProcess()
    {
        var game=new Game("local-game","Game","test.exe","build-1");
        Assert.IsTrue(GameFeatureCompatibility.MatchesCurrentSession(game,game,101,game.Id,game.Build,101));
        Assert.IsFalse(GameFeatureCompatibility.MatchesCurrentSession(game,game with{Build="build-2"},101,game.Id,game.Build,101));
        Assert.IsFalse(GameFeatureCompatibility.MatchesCurrentSession(game,game with{Id="other"},101,game.Id,game.Build,101));
        Assert.IsFalse(GameFeatureCompatibility.MatchesCurrentSession(game,game,102,game.Id,game.Build,101));
        Assert.IsFalse(GameFeatureCompatibility.MatchesCurrentSession(game,game,101,game.Id,"old-build",101));
        Assert.IsFalse(GameFeatureCompatibility.MatchesCurrentSession(game,null,101,game.Id,game.Build,101));
        Assert.IsFalse(GameFeatureCompatibility.MatchesCurrentSession(game,game,null,game.Id,game.Build,null));
        Assert.IsFalse(GameFeatureCompatibility.MatchesCurrentSession(game,game,101,null,null,null));
    }
}
