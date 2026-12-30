using HapticBridge.Audio.Wasapi;
using HapticBridge.UI.Views;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class PlaybackPathPresentationTests
{
    [TestMethod]
    public void EvidenceExpiresAndCannotCreateAProcessingClaim()
    {
        var telemetry = new SpatialPlaybackTelemetry();
        telemetry.ObserveOutput(false, false, 100);
        Assert.AreEqual(SpatialPlaybackTelemetry.Path.None, telemetry.RecentPath(100));
        telemetry.ObserveStereo(120);
        telemetry.ObserveOutput(false, false, 125);
        Assert.AreEqual(SpatialPlaybackTelemetry.Path.Stereo, telemetry.RecentPath(125));
        telemetry.ObserveOutput(true, false, 130);
        Assert.AreEqual(SpatialPlaybackTelemetry.Path.Engine, telemetry.RecentPath(130));
        Assert.AreEqual(SpatialPlaybackTelemetry.Path.None, telemetry.RecentPath(881));
        Assert.IsFalse(telemetry.StereoRecent(881));
        telemetry.ObserveNativeOwnership(true);
        Assert.IsTrue(telemetry.NativeOwned);
        telemetry.Reset();
        Assert.IsFalse(telemetry.NativeOwned);
        Assert.AreEqual(SpatialPlaybackTelemetry.Path.None, telemetry.RecentPath(130));
    }

    [TestMethod]
    public void NativeAndDiagnosticsOverrideSelectedAndEngineRoutes()
    {
        var engine = SpatialPlaybackTelemetry.Path.Engine;
        Assert.AreEqual("No active haptic session", PlaybackPathPresentation.Describe(false, true, true, engine, true, true, true, true, true));
        Assert.AreEqual("Controller test output active", PlaybackPathPresentation.Describe(true, true, true, engine, true, true, true, true, true));
        Assert.AreEqual("Native haptics active", PlaybackPathPresentation.Describe(true, true, false, engine, true, true, true, true, true));
        Assert.AreEqual("Game-derived haptics active", PlaybackPathPresentation.Describe(true, false, false, engine, true, true, true, true, true));
        Assert.IsFalse(PlaybackPathPresentation.Describe(true, false, false, engine, true, false, true, true, true).Contains("active"));
    }

    [TestMethod]
    public void PartialRuntimeNeverAppearsAsCompleteAndNativeRemainsHighest()
    {
        var engine=SpatialPlaybackTelemetry.Path.Engine;
        Assert.AreEqual("Partial game effects active · some effects may be missing",
            PlaybackPathPresentation.Describe(true,false,false,engine,true,true,true,true,true,true));
        Assert.AreEqual("Native haptics active",
            PlaybackPathPresentation.Describe(true,true,false,engine,true,true,true,true,true,true));
        Assert.AreEqual("Partial game effects connected · waiting for rendered output",
            PlaybackPathPresentation.Describe(true,false,false,SpatialPlaybackTelemetry.Path.None,true,true,false,true,true,true));
        Assert.AreEqual("Stereo V2 fallback active · waiting for game effects",
            PlaybackPathPresentation.Describe(true,false,false,SpatialPlaybackTelemetry.Path.Stereo,true,false,true,true,true,true));
        Assert.AreEqual("Stereo V2 active · engine feed observation-only",
            PlaybackPathPresentation.Describe(true,false,false,SpatialPlaybackTelemetry.Path.Stereo,true,false,true,true,true,false,true));
        Assert.AreEqual("Engine feed observation-only · waiting for stereo",
            PlaybackPathPresentation.Describe(true,false,false,SpatialPlaybackTelemetry.Path.None,true,false,false,true,true,false,true));
    }

    [TestMethod]
    public void FallbackAndReadyStatesAreNotMisrepresented()
    {
        Assert.AreEqual("Stereo V2 fallback active · waiting for game effects",
            PlaybackPathPresentation.Describe(true, false, false, SpatialPlaybackTelemetry.Path.Stereo, true, false, true, true, true));
        Assert.AreEqual("Legacy V1 stereo active",
            PlaybackPathPresentation.Describe(true, false, false, SpatialPlaybackTelemetry.Path.LegacyStereo, false, false, true, true, true));
        Assert.AreEqual("Game effects connected · waiting for rendered output",
            PlaybackPathPresentation.Describe(true, false, false, SpatialPlaybackTelemetry.Path.None, true, true, false, true, true));
        Assert.AreEqual("Native / standard output ready",
            PlaybackPathPresentation.Describe(true, false, false, SpatialPlaybackTelemetry.Path.None, false, false, false, false, true));
    }
}
