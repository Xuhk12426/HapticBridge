using System.ComponentModel;
using System.Diagnostics;

using System.Windows.Input;
using HapticBridge.Integrations.Apollo;
using HapticBridge.UI.Views;

namespace HapticBridge.UI.ViewModels;

public enum ApolloManagementPage { Devices, Audio, Stop }
public enum ApolloConnectionMode { PcHotspot, LocalNetwork, Auto }

public sealed class ApolloSettingsViewModel : ViewModelBase
{
    private readonly Func<Task<ApolloHostStatus>> _inspect;
    private readonly Action<Uri> _open;
    private readonly Action? _start;
    private readonly Action<ApolloHostStatus, bool>? _configureHost;
    private readonly Func<Task<bool>> _confirmRestart;
    private readonly Func<Task>? _startHotspot;
    private readonly Func<Task<(string NetworkName, string Password)>>? _readHotspotCredentials;
    private readonly Action<string> _copy;
    private ApolloHostStatus? _host;
    private string _status = "Checking Apollo…";
    private bool _checking;
    private bool _starting;
    private bool _restartPending;
    private bool _startingHotspot;
    private int _hotspotCredentialsEpoch;
    private (string NetworkName, string Password)? _hotspotCredentials;
    private volatile ApolloConnectionMode _connectionMode = ApolloConnectionMode.Auto;
    private string _hostStatus = "Checking Apollo…";
    private string _actionStatus = string.Empty;

    public ApolloSettingsViewModel(ApolloHostClient apollo)
        : this(apollo.InspectAsync, uri =>
            Process.Start(new ProcessStartInfo(uri.AbsoluteUri) { UseShellExecute = true })?.Dispose(),
            apollo.StartInstalledHost, startHotspot: apollo.StartMobileHotspotAsync,
            configureHost: ApolloDs4Setup.Configure, readHotspotCredentials: apollo.ReadMobileHotspotCredentialsAsync)
    {
    }

    internal ApolloSettingsViewModel(Func<Task<ApolloHostStatus>> inspect, Action<Uri> open,
        Action? start = null, Action<string>? copy = null, Func<Task>? startHotspot = null,
        Action<ApolloHostStatus, bool>? configureHost = null, Func<bool>? confirmRestart = null,
        Func<Task<(string NetworkName, string Password)>>? readHotspotCredentials = null)
    {
        _inspect = inspect;
        _open = open;
        _start = start;
        _configureHost = configureHost;
        _confirmRestart = confirmRestart is not null ? () => Task.FromResult(confirmRestart()) : (() => NoticeWindow.Confirm(App.Main, "Set up Apollo",
            "Apollo setup needs to restart the host. End any active streams before continuing.",
            "Continue"));
        _startHotspot = startHotspot;
        _readHotspotCredentials = readHotspotCredentials;
        _copy = copy ?? (value => _ = App.Main?.Clipboard?.SetTextAsync(value));
        StartHostCommand = Track(new AsyncRelayCommand(StartHostAsync, () => CanStart));
        OpenPairingCommand = Track(new RelayCommand(() => Manage(ApolloManagementPage.Devices),
            () => HostReady && ControllerReady && !_starting));
        StopHostCommand = Track(new RelayCommand(() => Manage(ApolloManagementPage.Stop), () => HostReady));
        CopyAddressCommand = Track(new RelayCommand<object?>(CopyAddress, parameter => parameter is ApolloNetworkAddress || SelectedAddress is not null));
        StartIntegratedHostCommand = Track(new AsyncRelayCommand(StartIntegratedHostAsync, () =>
            !_starting && _start is not null && _host is { CanStart: true, IsRunning: false }));
        OpenIntegratedPairingCommand = Track(new RelayCommand(() =>
        {
            if (HostReady) ManagementRequested?.Invoke(_host!, ApolloManagementPage.Devices);
        }, () => HostReady && !_starting));
        StartHotspotCommand = Track(new AsyncRelayCommand(StartHotspotAsync, () => CanStartHotspot));
        ToggleHotspotCredentialsCommand = Track(new AsyncRelayCommand(ToggleHotspotCredentialsAsync, () => CanShowHotspotCredentials));
        OpenHotspotSettingsCommand = Track(new RelayCommand(() => Open(new Uri("ms-settings:network-mobilehotspot"))));
        OpenModeSettingsCommand = Track(new RelayCommand(() => Manage(ApolloManagementPage.Audio), () =>
            _host?.AudioMode is ApolloAudioMode.Enabled or ApolloAudioMode.Available));
        OpenWebUiCommand = Track(new RelayCommand(() => Open(_host!.WebUi), () => !_checking && _host is not null &&
            (_host.IsInstalled || _host.AudioMode != ApolloAudioMode.Unreachable)));
    }

    internal bool HasHostMutation => _starting || _startingHotspot;

    public ICommand OpenModeSettingsCommand { get; }
    public ICommand OpenWebUiCommand { get; }
    public ICommand StartHostCommand { get; }
    public ICommand StopHostCommand { get; }
    public ICommand OpenPairingCommand { get; }
    public ICommand CopyAddressCommand { get; }
    public ICommand StartIntegratedHostCommand { get; }
    public ICommand OpenIntegratedPairingCommand { get; }
    public ICommand StartHotspotCommand { get; }
    public ICommand ToggleHotspotCredentialsCommand { get; }
    public ICommand OpenHotspotSettingsCommand { get; }
    public string Status { get => _status; private set => SetProperty(ref _status, value); }
    public string HostStatus { get => _hostStatus; private set => SetProperty(ref _hostStatus, value); }
    public string ActionStatus { get => _actionStatus; private set => SetProperty(ref _actionStatus, value); }
    public ApolloConnectionMode ConnectionMode
    {
        get => _connectionMode;
        set
        {
            if (!SetProperty(ref _connectionMode, value)) return;
            HideHotspotCredentials();
            OnPropertyChanged(nameof(UsesHotspot));
            OnPropertyChanged(nameof(ConnectionInstructions));
            OnPropertyChanged(nameof(Addresses));
            OnPropertyChanged(nameof(AddressRows));
            OnPropertyChanged(nameof(AddressHint));
            RefreshHostCommands();
        }
    }

    public bool UsesHotspot => ConnectionMode == ApolloConnectionMode.PcHotspot;
    public string ConnectionInstructions => ConnectionMode == ApolloConnectionMode.Auto
        ? "Connect in Wireless first. Approve the direct Wi-Fi connection on Android if offered. Otherwise, stay on your existing network." : UsesHotspot
        ? "Connect your phone to the PC hotspot first. Then enter the address below in Artemis under Add PC (+)."
        : "Use the same network on both devices. Open Stream to phone to find this PC.";
    public string? HotspotNetworkName => _hotspotCredentials?.NetworkName;
    public string? HotspotPassword => _hotspotCredentials?.Password;
    public bool HotspotCredentialsVisible => _hotspotCredentials.HasValue;
    public string HotspotCredentialsButtonText => HotspotCredentialsVisible ? "Hide hotspot password" : "Show hotspot password";
    private bool CanShowHotspotCredentials => UsesHotspot && _host?.HotspotAddress is not null && _readHotspotCredentials is not null;
    public string Addresses => UsesHotspot
        ? _host?.HotspotAddress ?? "Start the hotspot to get its address."
        : _host is { Addresses.Count: > 0 } host
            ? string.Join("  •  ", host.Addresses)
            : "No Wi-Fi or Ethernet IPv4 address found.";
    public string AddressHint => AddressRows.Count == 0 ? Addresses : "";
    public IReadOnlyList<ApolloNetworkAddress> AddressRows => _host is not { } host ? [] : UsesHotspot
        ? host.HotspotNetworkAddress is { } hotspot ? [hotspot] : host.HotspotAddress is { } fallback
            ? [ParseAddress(fallback, "PC hotspot", host.WebUi.Port - 1)] : []
        : host.NetworkAddresses.Count > 0 ? host.NetworkAddresses
            : host.Addresses.Select(address => ParseAddress(address, "Home network", host.WebUi.Port - 1)).ToArray();

    private static ApolloNetworkAddress ParseAddress(string value, string adapter, int port)
    {
        if (System.Net.IPEndPoint.TryParse(value, out var endpoint) && endpoint.Port != 0)
            return new(adapter, endpoint.Address.ToString(), endpoint.Port);
        return new(adapter, value, port);
    }

    private string? SelectedAddress => UsesHotspot ? _host?.HotspotAddress : _host?.Addresses.FirstOrDefault();
    private bool CanStartHotspot => UsesHotspot && !_startingHotspot && _startHotspot is not null &&
        _host?.HotspotAddress is null;
    private bool HostReady => _host is not null && _host.AudioMode != ApolloAudioMode.Unreachable;
    private bool ControllerReady => _host?.UsesDualShock4 == true && !_restartPending;
    public string StartHostLabel => ControllerReady ? "Start Apollo" : "Set up Apollo";
    private bool CanStart => !_starting && _start is not null && _host is { CanStart: true } host &&
        (!host.IsRunning || (HostReady && !ControllerReady && _configureHost is not null && host.TrustedInstalledExecutable is not null));

    public event Action<ApolloHostStatus, ApolloManagementPage>? ManagementRequested;

    private void Manage(ApolloManagementPage page)
    {
        if (HostReady && (page != ApolloManagementPage.Devices || ControllerReady && !_starting))
            ManagementRequested?.Invoke(_host!, page);
    }

    internal async Task<bool> WaitForHostStopAsync()
    {
        for (int attempt = 0; attempt < 10; attempt++)
        {
            await RefreshAsync();
            if (_host is { IsRunning: false, AudioMode: ApolloAudioMode.Unreachable }) return true;
            await Task.Delay(500);
        }
        return false;
    }

    internal async Task RefreshAsync()
    {
        if (_checking) return;
        _checking = true;
        RefreshHostCommands();
        try
        {
            var host = await Task.Run(_inspect);
            if (host.HotspotAddress != _host?.HotspotAddress) HideHotspotCredentials();
            _host = host;
            OnPropertyChanged(nameof(Addresses));
            OnPropertyChanged(nameof(AddressRows));
            OnPropertyChanged(nameof(AddressHint));
            OnPropertyChanged(nameof(StartHostLabel));
            HostStatus = HostReady
                ? string.IsNullOrWhiteSpace(_host.HostName) ? "Apollo is ready to pair" : $"Apollo is online · {_host.HostName}"
                : _host.IsRunning ? "Apollo is running but hasn’t responded"
                : !_host.CanStart ? "Apollo wasn’t found"
                : "Apollo is stopped";
            Status = _host.AudioMode switch
            {
                ApolloAudioMode.Enabled => "Controller + Audio is on. Launch Remote Input in Artemis.",
                ApolloAudioMode.Available => "Configure Controller + Audio here, then restart Apollo between sessions to apply it.",
                ApolloAudioMode.Unsupported => "This Apollo host needs the Controller + Audio test build to stream audio in Remote Input.",
                _ => "Start Apollo to check Controller + Audio."
            };
        }
        catch (Exception exception) when (exception is System.IO.IOException or UnauthorizedAccessException or
            Win32Exception or InvalidOperationException)
        {
            _host = null;
            HideHotspotCredentials();
            OnPropertyChanged(nameof(Addresses));
            OnPropertyChanged(nameof(AddressRows));
            OnPropertyChanged(nameof(AddressHint));
            OnPropertyChanged(nameof(StartHostLabel));
            HostStatus = "Apollo status unavailable. Select Refresh to try again.";
            Status = string.Empty;
        }
        finally
        {
            _checking = false;
            RefreshHostCommands();
        }
    }

    private void RefreshHostCommands()
    {
        OnPropertyChanged(nameof(Pending));
        OnPropertyChanged(nameof(DisplayStatus));
        OnPropertyChanged(nameof(IntegratedLabel));
        RefreshCommands();
    }

    public string DisplayStatus => Pending ? "Starting Apollo…" : HostStatus;
    public bool Pending => _starting;
    public string IntegratedLabel => Pending ? "Starting Apollo…" : HostReady ? "Apollo ready" :
        _host?.IsRunning == true ? "Awaiting Apollo response" : "Start Apollo";

    private async Task StartIntegratedHostAsync()
    {
        if (_starting || HostReady || _host is not { CanStart: true, IsRunning: false } || _start is null) return;
        _starting = true;
        RefreshHostCommands();
        ActionStatus = "Starting Apollo…";
        try
        {
            await Task.Run(_start!);
            var elapsed = Stopwatch.StartNew();
            while (elapsed.Elapsed < TimeSpan.FromSeconds(30))
            {
                await RefreshAsync();
                if (HostReady) { ActionStatus = ""; return; }
                await Task.Delay(500);
            }
            ActionStatus = "Apollo did not respond within 30 seconds. Check ApolloService and its logs, then refresh.";
        }
        catch (Exception exception) when (exception is Win32Exception or InvalidOperationException or System.IO.IOException or UnauthorizedAccessException)
        {
            ActionStatus = $"Apollo could not start. {exception.Message}";
        }
        finally
        {
            _starting = false;
            RefreshHostCommands();
        }
    }

    internal async Task StartHostAsync()
    {
        if (!CanStart) return;
        var host = _host!;
        if (host.IsRunning && !await _confirmRestart()) return;
        _starting = true;
        ActionStatus = ControllerReady ? "Starting Apollo…" :
            "Preparing Apollo for haptics. Approve the Windows administrator prompt if shown.";
        try
        {
            if (host.IsRunning) _restartPending = true;
            if (_configureHost is not null && !ControllerReady)
                await Task.Run(() => _configureHost(host, host.IsRunning));
            if (!host.IsRunning) await Task.Run(_start!);
            _restartPending = false;
            for (int attempt = 0; attempt < 6; attempt++)
            {
                await RefreshAsync();
                if (HostReady && ControllerReady)
                {
                    ActionStatus = string.Empty;
                    return;
                }
                if (attempt < 5) await Task.Delay(1000);
            }
            ActionStatus = HostReady
                ? "Apollo is online, but its DualShock 4 setting could not be verified."
                : "Apollo hasn’t responded yet. Check its startup window, then select Refresh.";
        }
        catch (Exception exception) when (exception is Win32Exception or InvalidOperationException or System.IO.IOException or UnauthorizedAccessException)
        {
            ActionStatus = $"Apollo setup couldn’t finish. {exception.Message}";
            await RefreshAsync();
        }
        finally
        {
            _starting = false;
            RefreshHostCommands();
        }
    }

    internal async Task StartHotspotAsync()
    {
        if (!CanStartHotspot) return;
        _startingHotspot = true;
        ActionStatus = "Starting Windows Mobile hotspot…";
        try
        {
            await _startHotspot!();
            for (int attempt = 0; attempt < 5; attempt++)
            {
                await RefreshAsync();
                if (_host?.HotspotAddress is not null)
                {
                    ActionStatus = "PC hotspot is ready. Join it on your phone.";
                    return;
                }
                if (attempt < 4) await Task.Delay(800);
            }
            ActionStatus = "Windows started the hotspot, but its address isn’t ready. Check Hotspot settings, then select Refresh.";
        }
        catch (Exception exception) when (exception is Win32Exception or InvalidOperationException or System.IO.IOException or UnauthorizedAccessException)
        {
            ActionStatus = $"Could not start the hotspot. {exception.Message}";
        }
        finally
        {
            _startingHotspot = false;
            RefreshHostCommands();
        }
    }

    private void CopyAddress(object? parameter)
    {
        if ((parameter as ApolloNetworkAddress)?.Endpoint is not string address)
        {
            if (SelectedAddress is not string selected) return;
            address = selected;
        }
        try
        {
            _copy(address);
            ActionStatus = UsesHotspot
                ? "Address copied. Join the PC hotspot on your phone first, then add the address in Artemis."
                : $"Copied {address}. Enter it in Artemis under Add PC.";
        }
        catch (System.Runtime.InteropServices.ExternalException)
        {
            ActionStatus = "Couldn’t copy the address. Enter it manually in Artemis.";
        }
    }

    internal async Task ToggleHotspotCredentialsAsync()
    {
        if (!CanShowHotspotCredentials) return;
        if (HotspotCredentialsVisible)
        {
            HideHotspotCredentials();
            return;
        }

        int requestEpoch = _hotspotCredentialsEpoch;
        try
        {
            var credentials = await _readHotspotCredentials!();
            if (requestEpoch != _hotspotCredentialsEpoch) return;
            _hotspotCredentials = credentials;
            NotifyHotspotCredentialsChanged();
        }
        catch (Exception exception) when (exception is Win32Exception or InvalidOperationException or System.IO.IOException or UnauthorizedAccessException)
        {
            if (requestEpoch == _hotspotCredentialsEpoch)
                ActionStatus = "Couldn’t read the hotspot password. Open Hotspot settings to view it.";
        }
    }

    internal void HideHotspotCredentials()
    {
        _hotspotCredentialsEpoch++;
        if (_hotspotCredentials is null) return;
        _hotspotCredentials = null;
        NotifyHotspotCredentialsChanged();
    }

    private void NotifyHotspotCredentialsChanged()
    {
        OnPropertyChanged(nameof(HotspotNetworkName));
        OnPropertyChanged(nameof(HotspotPassword));
        OnPropertyChanged(nameof(HotspotCredentialsVisible));
        OnPropertyChanged(nameof(HotspotCredentialsButtonText));
    }

    private void Open(Uri uri)
    {
        try { _open(uri); }
        catch (Exception exception) when (exception is Win32Exception or InvalidOperationException)
        {
            ActionStatus = $"Windows could not open Apollo in the browser. Open {uri.AbsoluteUri}";
        }
    }
}
