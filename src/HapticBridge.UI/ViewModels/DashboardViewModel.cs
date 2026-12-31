using System.Collections.ObjectModel;
using HapticBridge.UI.Themes;
using HapticBridge.Core.Models;
using HapticBridge.Core.Services;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Setup.Engine;
using System.Windows.Input;

namespace HapticBridge.UI.ViewModels;

public class DashboardViewModel : ViewModelBase
{
    internal enum DashboardPage { Wireless, Apollo, Testing, PcSetup, Games }
    public PcSetupViewModel PcSetup { get; }
    public bool IsPcSetup => page == DashboardPage.PcSetup;
    public ICommand ShowPcSetupCommand { get; }
    private readonly IAudioEndpointService audio;
    private readonly IControllerDetectionService controllers;
    private readonly SetupRepairEngine? setup;
    private readonly WasapiStereoPlayback playback;
    private DispatcherTimer? timer;
    private DashboardPage page = DashboardPage.Games;
    private AudioEndpointModel? selected;
    private string? preferred;
    private string audioStatus = "";
    private int volume;
    private bool refreshing, updating, canSelect, canAdjust, repairing;
    private SetupRepairPlan? hidPlan;
    private string hidStatus = "Checking HidHide…";

    public DashboardViewModel(IAudioEndpointService audio, IControllerDetectionService controllers,
        WasapiStereoPlayback playback, SetupRepairEngine? setup = null,
        ControllerSessionViewModel? controllerSession = null, ApolloSettingsViewModel? apolloSettings = null,
        UpdatesViewModel? updates = null, PcSetupViewModel? pcSetup = null)
    {
        PcSetup = pcSetup ?? new();
        this.audio = audio;
        this.controllers = controllers;
        this.playback = playback;
        this.setup = setup;
        ControllerSession = controllerSession;
        ApolloSettings = apolloSettings;
        Updates = updates;
        Testing = new GameFreeTestingViewModel(audio, controllers, controllerSession, () => CanSelectAudioOutput ? selected : null)
        {
            ControllerTestBlocked = () => PcSetup.Verifying
        };
        ShowGamesCommand = Track(new AsyncRelayCommand(() => SwitchPageAsync(DashboardPage.Games), () => !IsGames, AsyncRelayCommandOptions.AllowConcurrentExecutions));
        ShowPcSetupCommand = Track(new AsyncRelayCommand(() => SwitchPageAsync(DashboardPage.PcSetup), () => !IsPcSetup));
        ShowWirelessCommand = Track(new AsyncRelayCommand(() => SwitchPageAsync(DashboardPage.Wireless), () => page != DashboardPage.Wireless, CommunityToolkit.Mvvm.Input.AsyncRelayCommandOptions.AllowConcurrentExecutions));
        ShowTestingCommand = Track(new AsyncRelayCommand(() => SwitchPageAsync(DashboardPage.Testing), () => page != DashboardPage.Testing, CommunityToolkit.Mvvm.Input.AsyncRelayCommandOptions.AllowConcurrentExecutions));
        ShowApolloCommand = Track(new AsyncRelayCommand(() => SwitchPageAsync(DashboardPage.Apollo), () => page != DashboardPage.Apollo && ApolloSettings is not null, CommunityToolkit.Mvvm.Input.AsyncRelayCommandOptions.AllowConcurrentExecutions));
        RefreshCommand = Track(new AsyncRelayCommand(() => IsApollo ? ApolloSettings!.RefreshAsync() : RefreshAllAsync()));
        OpenDiagnosticsCommand = Track(new RelayCommand(() => RequestOpenDiagnostics?.Invoke()));
        RepairHidHideCommand = Track(new AsyncRelayCommand(RepairHidHideAsync, () => !WirelessOwnsController && !PcSetup.Verifying && !repairing && hidPlan?.HasHidHideRepair == true));
        PcSetup.PropertyChanged += (_, e) =>
        {
            if (e.PropertyName == nameof(PcSetupViewModel.Verifying)) RefreshCommands();
        };
        if (controllerSession is not null) controllerSession.PropertyChanged += (_, e) =>
        {
            if (e.PropertyName == nameof(ControllerSessionViewModel.IsRunning)) RefreshCommands();
        };
    }

    public ControllerSessionViewModel? ControllerSession { get; }
    public ApolloSettingsViewModel? ApolloSettings { get; }
    public UpdatesViewModel? Updates { get; }
    public GameFreeTestingViewModel Testing { get; }
    public ICommand ShowGamesCommand { get; }
    public bool IsGames => page == DashboardPage.Games;
    public bool IsWireless => page == DashboardPage.Wireless;
    public bool IsApollo => page == DashboardPage.Apollo;
    public bool IsTesting => page == DashboardPage.Testing;
    public bool UsesNativeAudio => true;
    public bool UsesExternalTools => false;
    public string PageTitle => UiLocale.Text(IsGames ? "Game library" : IsWireless ? "Wireless" : IsApollo ? "Remote play" : IsPcSetup ? "PC Setup" : "Controller tests");
    public bool WirelessOwnsController { get; private set; }
    internal bool HasActiveControllerTest => repairing || Testing.UsesControllerDuringTest || PcSetup.Verifying;
    internal void SetWirelessOwnership(bool owned)
    {
        WirelessOwnsController = owned;
        OnPropertyChanged(nameof(WirelessOwnsController));
        OnPropertyChanged(nameof(ListeningControlsAvailable));
        RefreshCommands();
    }
    public bool ListeningControlsAvailable => true;
    public ObservableCollection<AudioEndpointModel> PhysicalAudioDevices { get; } = new();
    public bool CanSelectAudioOutput { get => canSelect; private set => SetProperty(ref canSelect, value); }
    public bool CanAdjustListeningVolume { get => canAdjust; private set { if (SetProperty(ref canAdjust, value)) OnPropertyChanged(nameof(ListeningVolumeText)); } }
    public string ListeningVolumeText => canAdjust ? $"{volume}%" : "—";
    public string AudioOutputStatus { get => audioStatus; private set => SetProperty(ref audioStatus, value); }
    public string HidHideStatus { get => hidStatus; private set => SetProperty(ref hidStatus, value); }
    public string ControllerMainStatus { get; private set; } = "";
    public string ControllerSubtitle { get; private set; } = "";
    public AudioEndpointModel? SelectedAudioDevice
    {
        get => selected;
        set
        {
            if (updating || !canSelect || value is null || selected?.Id == value.Id) return;
            preferred = value.Id;
            SetProperty(ref selected, value);
            UpdateListening(value);
        }
    }
    public int ListeningVolume
    {
        get => volume;
        set
        {
            if (updating || !canAdjust || selected is null || value is < 0 or > 100 || value == volume) return;
            if (audio.SetPhysicalPlaybackVolume(selected.Id, value) is { } result)
            {
                selected.VolumeLevel = result.Level;
                selected.IsMuted = result.IsMuted;
                UpdateListening(selected);
                if (value != volume) OnPropertyChanged();
            }
            else { CanAdjustListeningVolume = false; AudioOutputStatus = $"Windows could not change the volume for {selected.FriendlyName}."; OnPropertyChanged(); }
        }
    }
    public ICommand OpenDiagnosticsCommand { get; }
    public ICommand RefreshCommand { get; }
    public ICommand RepairHidHideCommand { get; }
    public ICommand ShowWirelessCommand { get; }
    public ICommand ShowTestingCommand { get; }
    public ICommand ShowApolloCommand { get; }
    public event Action? RequestOpenDiagnostics;

    public void StartMonitoring()
    {
        if (timer is not null) return;
        timer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(3) };
        timer.Tick += async (_, _) =>
        {
            if (IsApollo) await ApolloSettings!.RefreshAsync();
            else if (IsWireless && ApolloSettings is { } network) await network.RefreshPreferredHotspotAddressAsync();
            await RefreshAllAsync();
        };
        timer.Start();
        _ = PcSetup.RefreshAsync();
        _ = RefreshAllAsync();
    }
    public void StopMonitoring() { timer?.Stop(); timer = null; Testing.Stop(); }
    internal async Task SwitchPageAsync(DashboardPage target)
    {
        if (target == page || target == DashboardPage.Apollo && ApolloSettings is null) return;
        if (IsTesting) Testing.Stop();
        if (IsApollo) ApolloSettings?.HideHotspotCredentials();
        page = target;
        OnPropertyChanged(nameof(IsTesting)); OnPropertyChanged(nameof(IsApollo)); OnPropertyChanged(nameof(IsWireless));
        OnPropertyChanged(nameof(IsPcSetup)); OnPropertyChanged(nameof(IsGames));
        OnPropertyChanged(nameof(PageTitle)); RefreshCommands();
        if (IsApollo) await ApolloSettings!.RefreshAsync(); else await RefreshAllAsync();
    }
    public async Task RefreshAllAsync()
    {
        if (refreshing) return;
        refreshing = true;
        try
        {
            var result = await Task.Run(() => (controllers.DetectControllers(), audio.GetPhysicalPlaybackEndpoints(), setup?.InspectHidHide()));
            ControllerMainStatus = result.Item1.MainStatus;
            ControllerSubtitle = result.Item1.Subtitle;
            if (!repairing && result.Item3 is { } plan)
            {
                hidPlan = plan;
                HidHideStatus = plan.Items.FirstOrDefault()?.Detail ?? "HidHide unavailable";
            }
            updating = true;
            try
            {
                var endpoints = result.Item2;
                bool changed = !PhysicalAudioDevices.Select(x => (x.Id, x.FriendlyName)).SequenceEqual(endpoints.Select(x => (x.Id, x.FriendlyName)));
                if (changed) { PhysicalAudioDevices.Clear(); foreach (var endpoint in endpoints) PhysicalAudioDevices.Add(endpoint); }
                else for (int i = 0; i < endpoints.Count; i++)
                {
                    PhysicalAudioDevices[i].VolumeLevel = endpoints[i].VolumeLevel;
                    PhysicalAudioDevices[i].IsMuted = endpoints[i].IsMuted;
                    PhysicalAudioDevices[i].IsDefault = endpoints[i].IsDefault;
                }
                var choice = PhysicalAudioDevices.FirstOrDefault(x => x.Id == preferred)
                    ?? PhysicalAudioDevices.FirstOrDefault(x => x.IsDefault)
                    ?? (PhysicalAudioDevices.Count == 1 ? PhysicalAudioDevices[0] : null);
                if (!SetProperty(ref selected, choice, nameof(SelectedAudioDevice)) && changed) OnPropertyChanged(nameof(SelectedAudioDevice));
                UpdateListening(choice);
            }
            finally { updating = false; }
        }
        catch (Exception exception)
        {
            System.Diagnostics.Trace.TraceWarning("Status refresh failed: {0}", exception);
            CanSelectAudioOutput = CanAdjustListeningVolume = false;
            AudioOutputStatus = "The device check was interrupted. Select Refresh to check again.";
        }
        finally { refreshing = false; RefreshCommands(); }
    }
    private void UpdateListening(AudioEndpointModel? device)
    {
        bool active = ControllerSession?.IsRunning == true;
        playback.SelectOutput(active ? device?.Id : null);
        CanSelectAudioOutput = PhysicalAudioDevices.Count > 0;
        CanAdjustListeningVolume = device?.IsMuted is not null;
        if (device?.IsMuted is bool muted)
        {
            if (SetProperty(ref volume, muted ? 0 : Math.Clamp((int)Math.Round(device.VolumeLevel * 100), 0, 100), nameof(ListeningVolume)))
                OnPropertyChanged(nameof(ListeningVolumeText));
        }
        AudioOutputStatus = device switch
        {
            null => "Connect speakers or headphones to hear game audio.",
            _ when device.IsMuted is null => $"Windows could not read the volume for {device.FriendlyName}.",
            _ when device.IsMuted == true => $"Windows has muted {device.FriendlyName}. Raise Listening volume to unmute it.",
            _ when volume == 0 => $"Windows volume for {device.FriendlyName} is at 0%.",
            _ when !active => "Ready for the speaker test.",
            _ when playback.Error is string error => $"Could not play game audio on {device.FriendlyName}. {error}",
            _ when playback.RenderedFrames == 0 => $"Waiting for game audio on {device.FriendlyName}.",
            _ => $"Playing DualSense game audio on {device.FriendlyName}."
        };
    }
    private async Task RepairHidHideAsync()
    {
        if (WirelessOwnsController || PcSetup.Verifying || setup is null || hidPlan is not { HasHidHideRepair: true } plan || repairing) return;
        repairing = true;
        try { HidHideStatus = (await Task.Run(() => setup.Apply(plan, onlyHidHide: true))).Single().Detail; hidPlan = null; }
        finally { repairing = false; RefreshCommands(); }
    }
}
