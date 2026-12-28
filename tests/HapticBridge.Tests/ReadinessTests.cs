using HapticBridge.Audio.Wasapi;
using HapticBridge.Core.Models;
using HapticBridge.Core.Services;
using HapticBridge.Integrations.Apollo;
using HapticBridge.UI.ViewModels;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public class ReadinessTests
{
    [TestMethod]
    public async Task WirelessAndHapticsKeepNativeAudioWithoutAccessingExternalTools()
    {
        var audio = new MockAudioEndpointService();
        var speakers = new AudioEndpointModel { Id = "speakers", FriendlyName = "Speakers", IsDefault = true, IsMuted = false };
        var headset = new AudioEndpointModel { Id = "headset", FriendlyName = "Headset", IsMuted = false };
        audio.RenderEndpoints.AddRange([speakers, headset]);
        using var playback = new WasapiStereoPlayback();
        var dashboard = new DashboardViewModel(audio, new ControllerSnapshot(), playback);

        await dashboard.RefreshAllAsync();
        Assert.IsTrue(dashboard.IsGames);
        await dashboard.SwitchPageAsync(DashboardViewModel.DashboardPage.Wireless);
        Assert.IsTrue(dashboard.IsWireless);
        Assert.AreSame(speakers, dashboard.SelectedAudioDevice);
        Assert.AreEqual(100, dashboard.ListeningVolume);
        dashboard.ListeningVolume = 39;

        await dashboard.SwitchPageAsync(DashboardViewModel.DashboardPage.Testing);
        await dashboard.SwitchPageAsync(DashboardViewModel.DashboardPage.Wireless);
        Assert.IsFalse(dashboard.UsesExternalTools);
        Assert.AreSame(speakers, dashboard.SelectedAudioDevice);
        Assert.AreEqual(39, dashboard.ListeningVolume);
        CollectionAssert.AreEqual(new[] { ("speakers", 39) }, audio.PlaybackVolumeRequests);
    }

    [TestMethod]
    public async Task NativeVolumeShowsWindowsMuteAndCanRestoreTheSelectedOutput()
    {
        var audio = new MockAudioEndpointService();
        var speakers = new AudioEndpointModel
        {
            Id = "speakers", FriendlyName = "Speakers", IsDefault = true, VolumeLevel = 0.2f, IsMuted = true
        };
        audio.RenderEndpoints.Add(speakers);
        using var playback = new WasapiStereoPlayback();
        var dashboard = new DashboardViewModel(audio, new ControllerSnapshot(), playback);

        await dashboard.RefreshAllAsync();
        Assert.IsTrue(dashboard.CanAdjustListeningVolume);
        Assert.AreEqual(0, dashboard.ListeningVolume);
        StringAssert.Contains(dashboard.AudioOutputStatus, "Windows has muted");
        Assert.IsEmpty(audio.PlaybackVolumeRequests);

        dashboard.ListeningVolume = 30;
        CollectionAssert.AreEqual(new[] { ("speakers", 30) }, audio.PlaybackVolumeRequests);
        Assert.AreEqual(false, speakers.IsMuted);
        Assert.AreEqual(30, dashboard.ListeningVolume);

        // The endpoint service returns new snapshots on subsequent Windows reads.
        audio.RenderEndpoints[0] = new AudioEndpointModel
        {
            Id = "speakers", FriendlyName = "Speakers", IsDefault = true, VolumeLevel = 0.12f, IsMuted = false
        };
        await dashboard.RefreshAllAsync();
        Assert.AreEqual(12, dashboard.ListeningVolume);
        audio.AcceptPlaybackVolume = false;
        dashboard.ListeningVolume = 50;
        Assert.AreEqual(12, dashboard.ListeningVolume);
        Assert.IsFalse(dashboard.CanAdjustListeningVolume);
        await dashboard.RefreshAllAsync();
        Assert.IsTrue(dashboard.CanAdjustListeningVolume);
        Assert.AreEqual(12, dashboard.ListeningVolume);
    }

    [TestMethod]
    public async Task FailedDeviceReadDisablesStaleAudioControlsUntilARefreshSucceeds()
    {
        var audio = new MockAudioEndpointService();
        audio.RenderEndpoints.Add(new AudioEndpointModel { Id = "speakers", IsDefault = true, IsMuted = false });
        var controllers = new ControllerSnapshot();
        using var playback = new WasapiStereoPlayback();
        var dashboard = new DashboardViewModel(audio, controllers, playback);
        await dashboard.RefreshAllAsync();
        Assert.IsTrue(dashboard.CanAdjustListeningVolume);
        controllers.FailInspection = true;
        await dashboard.RefreshAllAsync();
        Assert.IsFalse(dashboard.CanSelectAudioOutput);
        Assert.IsFalse(dashboard.Testing.PlaySpeakersCommand.CanExecute(null));
        dashboard.ListeningVolume = 77;
        Assert.IsEmpty(audio.PlaybackVolumeRequests);
        StringAssert.Contains(dashboard.AudioOutputStatus, "Refresh");
        controllers.FailInspection = false;
        await dashboard.RefreshAllAsync();
        Assert.IsTrue(dashboard.CanAdjustListeningVolume);
        Assert.IsTrue(dashboard.Testing.PlaySpeakersCommand.CanExecute(null));
    }

    private sealed class ControllerSnapshot : IControllerDetectionService
    {
        public bool FailInspection { get; set; }
        public ControllerDetectionResult DetectControllers() => FailInspection
            ? throw new InvalidOperationException("Inspection interrupted.") : new()
        {
            IsVirtualDualSenseDetected = true,
            PipelineStatus = new ControllerPipelineStatus { IsDualSenseAudioEndpointPresent = true }
        };
    }

}
