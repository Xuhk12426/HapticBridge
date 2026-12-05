using System.Net;
using System.Net.NetworkInformation;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using HapticBridge.Audio.Services;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Core.Models;
using HapticBridge.Integrations.VIIPER;

namespace HapticBridge.UI.Views;

internal enum WirelessMode { Standalone, ApolloCompatibility, HapticTesting }

internal readonly record struct WirelessTestStatus(bool Running, bool Paired, bool Independent, bool VirtualReady,
    bool Physical, bool Generating, int LeftPeak, int RightPeak, bool Listening, string? AudioError)
{
    internal bool ControllerReady => Paired && VirtualReady && Physical;
    internal bool CanPlayWirelessTests => Paired && (!Independent || ControllerReady);
}

internal readonly record struct WirelessPageStatus(WirelessTestStatus Session, WirelessMode Mode, string? PhoneName = null,
    string? PhoneAddress = null, bool Capturing = false, bool AudioRequested = false, string? Error = null,
    WirelessControllerMetadata? Controller = null, ControllerMode Ownership = ControllerMode.Idle,
    bool LegacyInput = false, bool LegacyIsExternal = false);

public partial class DualSenseWirelessPanel : System.Windows.Controls.UserControl
{
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromMilliseconds(300) };
    private WirelessHapticCueSource? _cues;
    internal WirelessLatency Latency { get; } = new();
    private WirelessHapticServer? _server;
    private volatile ViiperControllerBridge? _bridge;
    private Task? _controllerTask, _stopping;
    private string[] _previousDiagnostics = [];
    private Window? _pairingDialog;
    private bool _shuttingDown;
    private string? _startupError;
    private volatile bool _mobileController;
    private bool _listeningRequested;
    private WirelessMode _mode;
    private IPAddress _listenAddress = IPAddress.Any;
    internal Action? ShowTesting { get; set; }
    internal Func<bool>? HasLegacySession { get; set; }
    internal Action<bool>? ControllerOwnershipChanged { get; set; }
    internal ControllerModeOwnership? Ownership { get; set; }
    internal Func<(bool Input, bool External)>? LegacyStatus { get; set; }

    public DualSenseWirelessPanel()
    {
        InitializeComponent();
        RefreshAddressPicker();
        AddressPicker.DropDownOpened += (_, _) => RefreshAddressPicker();
        _timer.Tick += (_, _) => Refresh();
        IsVisibleChanged += (_, _) =>
        {
            if (IsVisible) { Refresh(); _timer.Start(); }
            else _timer.Stop();
        };
        UpdateModeSettings();
        Refresh();
    }

    private void RefreshAddressPicker()
    {
        IPAddress[] addresses;
        try
        {
            addresses = NetworkInterface.GetAllNetworkInterfaces()
                .Where(adapter => adapter.OperationalStatus == OperationalStatus.Up)
                .SelectMany(adapter => adapter.GetIPProperties().UnicastAddresses)
                .Select(entry => entry.Address)
                .Where(WirelessHapticServer.IsLocalAddress)
                .Distinct()
                .ToArray();
        }
        catch (NetworkInformationException)
        {
            if (AddressPicker.Items.Count != 0) return;
            addresses = [];
        }

        SetAddressOptions(addresses);
    }

    internal void SetAddressOptions(IEnumerable<IPAddress> addresses)
    {
        var selected = AddressPicker.SelectedItem as IPAddress;
        AddressPicker.Items.Clear();
        AddressPicker.Items.Add("Automatic (local networks)");
        foreach (var address in addresses) AddressPicker.Items.Add(address);
        AddressPicker.SelectedIndex = selected is not null && AddressPicker.Items.Contains(selected)
            ? AddressPicker.Items.IndexOf(selected) : 0;
    }

    internal Task ShutdownAsync()
    {
        _shuttingDown = true;
        _timer.Stop();
        return StopAsync();
    }

    private WirelessMode SelectedMode => ModePicker.SelectedIndex == 1 ? WirelessMode.HapticTesting : WirelessMode.Standalone;

    private void ModeChanged(object sender, SelectionChangedEventArgs args)
    {
        if (PhoneAudio is not null) UpdateModeSettings();
    }

    private void UpdateModeSettings()
    {
        PhoneAudio.IsEnabled = SelectedMode == WirelessMode.Standalone;
        ModeDescription.Text = SelectedMode switch
        {
            WirelessMode.ApolloCompatibility => "Apollo and Artemis handle video and controller input. HapticBridge sends native haptics to Mobile. Keep one virtual DualSense active.",
            WirelessMode.HapticTesting => "Send cues from the Testing tab without creating a virtual controller.",
            _ => "Authenticated Mobile connections use Native DualSense. Legacy / Cortex uses its existing Apollo controller route."
        };
    }

    private void OpenTesting(object sender, RoutedEventArgs args) => ShowTesting?.Invoke();
    private void OpenDevices(object sender, RoutedEventArgs args) => ShowDevices();

    private async void ToggleSession(object sender, RoutedEventArgs args)
    {
        if (_server is null) StartListener();
        else await StopAsync();
        Refresh();
    }

    private async void ApplySettings(object sender, RoutedEventArgs args)
    {
        await StopAsync();
        if (!_shuttingDown) StartListener();
    }

    private void ExportPairing(object sender, RoutedEventArgs args)
    {
        if (_server is not { LegacyPairingEnabled: true } server || _listenAddress.Equals(IPAddress.Any)) return;
        var dialog = new Microsoft.Win32.SaveFileDialog { FileName = "hapticbridge-pairing.txt", Filter = "Pairing text (*.txt)|*.txt" };
        if (dialog.ShowDialog(Window.GetWindow(this)) != true) return;
        try { System.IO.File.WriteAllText(dialog.FileName, $"HB3/{_listenAddress}/{server.Fingerprint}/{server.PairingToken}"); }
        catch (Exception error) when (error is System.IO.IOException or UnauthorizedAccessException)
        { _startupError = error.Message; Refresh(); }
    }

    private void ExportSessionDiagnostics(object sender, RoutedEventArgs args)
    {
        string[] entries = _server?.SessionDiagnostics() ?? _previousDiagnostics;
        var dialog = new Microsoft.Win32.SaveFileDialog
        {
            FileName = "hapticbridge-wireless-sessions.txt", Filter = "Diagnostic text (*.txt)|*.txt"
        };
        if (dialog.ShowDialog(Window.GetWindow(this)) != true) return;
        try { System.IO.File.WriteAllLines(dialog.FileName, entries); }
        catch (Exception error) when (error is System.IO.IOException or UnauthorizedAccessException)
        { _startupError = error.Message; Refresh(); }
    }
    private void OpenPinPairing(WirelessPinPairing request)
    {
        if (!request.Ready || _shuttingDown) return;
        var dialog = new Window
        {
            Owner = Window.GetWindow(this), Title = "Incoming pairing request", Width = 385, SizeToContent = SizeToContent.Height,
            WindowStartupLocation = WindowStartupLocation.CenterOwner, ResizeMode = ResizeMode.NoResize
        };
        var page = new StackPanel { Margin = new Thickness(20) };
        _pairingDialog = dialog;
        dialog.SetResourceReference(Window.BackgroundProperty, "BgBrush");
        dialog.SetResourceReference(Window.ForegroundProperty, "TextPrimaryBrush");
        dialog.Content = page;
        page.Children.Add(new TextBlock
        {
            Text = $"Request from {request.PhoneName}. Enter the six digits shown on your phone.",
            TextWrapping = TextWrapping.Wrap
        });
        var input = new TextBox { MaxLength = 6, Width = 130, HorizontalAlignment = HorizontalAlignment.Left,
            Margin = new Thickness(0, 10, 0, 12) };
        System.Windows.Automation.AutomationProperties.SetName(input, "Six-digit pairing PIN");
        input.PreviewTextInput += (_, args) => args.Handled = args.Text.Any(c => c is < '0' or > '9');
        var confirm = new Button { Content = "Pair", IsDefault = true, IsEnabled = false };
        var reject = new Button { Content = "Reject", IsCancel = true, Margin = new Thickness(0, 0, 8, 0) };
        var feedback = new TextBlock { TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 8, 0, 0) };
        System.Windows.Automation.AutomationProperties.SetLiveSetting(feedback, System.Windows.Automation.AutomationLiveSetting.Polite);
        confirm.SetResourceReference(StyleProperty, "PrimaryButtonStyle");
        page.Children.Add(input);
        var actions = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
        actions.Children.Add(reject);
        actions.Children.Add(confirm);
        page.Children.Add(actions);
        page.Children.Add(feedback);
        reject.Click += (_, _) => dialog.Close();
        var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(150) };
        bool submitted = false;
        timer.Tick += (_, _) =>
        {
            confirm.IsEnabled = request.Ready && input.Text.Length == 6 && input.Text.All(c => c is >= '0' and <= '9');
            if (submitted || request.Ready) return;
            feedback.Text = request.Expired ? "This PIN expired. Try again on your phone." : "This request ended. Try again on your phone.";
            feedback.SetResourceReference(TextBlock.ForegroundProperty, "ErrorBrush");
            input.IsEnabled = false;
            reject.Content = "Close";
        };
        confirm.Click += (_, _) =>
        {
            submitted = request.Confirm(input.Text);
            feedback.Text = submitted ? "PIN matched. Confirm the match on your phone." :
                "PIN did not match. Try pairing again on your phone.";
            feedback.SetResourceReference(TextBlock.ForegroundProperty, submitted ? "SuccessBrush" : "ErrorBrush");
            timer.Stop();
            input.Clear();
            input.IsEnabled = confirm.IsEnabled = false;
            reject.Content = "Close";
        };
        dialog.Closed += (_, _) =>
        {
            timer.Stop();
            if (ReferenceEquals(_pairingDialog, dialog)) _pairingDialog = null;
            if (!submitted) request.Cancel();
        };
        dialog.Loaded += (_, _) => input.Focus();
        input.TextChanged += (_, _) => confirm.IsEnabled = request.Ready &&
            input.Text.Length == 6 && input.Text.All(c => c is >= '0' and <= '9');
        timer.Start();
        if (dialog.Owner is { WindowState: WindowState.Minimized } main) main.WindowState = WindowState.Normal;
        dialog.Show();
        dialog.Activate();
    }

    internal void StartListener()
    {
        if (_server is not null || _shuttingDown || _stopping is { IsCompleted: false }) return;
        try
        {
            _listenAddress = AddressPicker.SelectedItem as IPAddress ?? IPAddress.Any;
            _mode = SelectedMode;
            _listeningRequested = _mode == WirelessMode.Standalone && PhoneAudio.IsChecked == true;
            _startupError = null;
            var listening = _listeningRequested ? new WindowsAudioEndpointService().GetDefaultPlaybackEndpoint() : null;
            if (listening is not { IsActive: true, EndpointType: AudioEndpointType.PhysicalPlayback }) listening = null;
            bool cuesOnly = _mode == WirelessMode.HapticTesting;
            _cues = new WirelessHapticCueSource();
            _server = new WirelessHapticServer(_listenAddress) { ListeningEndpoint = listening, Latency = Latency,
                DiagnosticCues = cuesOnly ? null : _cues,
                AcquireControllerSession = _mode == WirelessMode.Standalone ? AcquireControllerAsync : null };
            var server = _server;
            server.PairingRequested += request => Dispatcher.BeginInvoke(() =>
            {
                if (ReferenceEquals(_server, server))
                {
                    _pairingDialog?.Close();
                    OpenPinPairing(request);
                }
            });
            server.Authenticated += () => Dispatcher.BeginInvoke(() =>
            {
                if (ReferenceEquals(_server, server)) _pairingDialog?.Close();
            });
            if (cuesOnly)
                _ = _server.StartCueTestAsync(_cues);
            else if (_mode == WirelessMode.Standalone)
            {
                _ = server.StartAsync(() => _bridge?.IsConnected == true ? FindEndpoint() :
                    throw new InvalidOperationException(_bridge?.Status ?? "Starting virtual DualSense"), state =>
                {
                    _bridge?.ApplyWirelessState(state);
                    _mobileController = state.PhysicalAttached;
                }, () => _bridge?.IsConnected == true);
            }
            else
                _ = _server.StartAsync(FindEndpoint);

        }
        catch (Exception error)
        {
            if (_server is { } failed) _ = failed.DisposeAsync();
            _server = null;
            _bridge?.Dispose();
            _bridge = null;
            _cues = null;
            _startupError = error.Message;
        }
        Refresh();
    }

    private async Task<WirelessHapticServer.ControllerSession> AcquireControllerAsync(CancellationToken stop)
    {
        bool legacyInput = await Task.Run(ViiperControllerTest.HasLegacyGamepadCandidate, stop).ConfigureAwait(false);
        return await Dispatcher.InvokeAsync(() =>
        {
            stop.ThrowIfCancellationRequested();
            if (legacyInput || HasLegacySession?.Invoke() == true || ActiveDualSenseEndpoints().Length != 0)
            {
                _startupError = "Another virtual controller or legacy session is active. End that session before connecting Native DualSense.";
                throw new InvalidOperationException(_startupError);
            }
            var lease = Ownership?.TryAcquire(ControllerMode.NativeDualSense);
            if (Ownership is not null && lease is null)
                throw new InvalidOperationException("Legacy / Cortex currently owns the controller.");
            _startupError = null;
            var bridge = _bridge = new ViiperControllerBridge();
            try
            {
                ControllerOwnershipChanged?.Invoke(true);
                Task controller = _controllerTask = bridge.StartAsync();
                return new WirelessHapticServer.ControllerSession(
                    () => Dispatcher.InvokeAsync(() => ReleaseControllerAsync(bridge, controller, lease)).Task.Unwrap(),
                    ObserveControllerAsync(bridge, controller));
            }
            catch
            {
                bridge.Dispose();
                _bridge = null;
                lease?.Dispose();
                ControllerOwnershipChanged?.Invoke(false);
                throw;
            }
        }, DispatcherPriority.Normal, stop);
    }

    private static async Task<string> ObserveControllerAsync(ViiperControllerBridge bridge, Task controller)
    {
        await controller.ConfigureAwait(false);
        return bridge.Status;
    }

    private async Task ReleaseControllerAsync(ViiperControllerBridge bridge, Task controller, ControllerModeOwnership.Lease? lease)
    {
        try
        {
            bridge.ApplyWirelessState(WirelessControllerState.Unavailable);
            bridge.Dispose();
            await controller;
        }
        finally
        {
            lease?.Dispose();
            if (ReferenceEquals(_bridge, bridge))
            {
                _bridge = null;
                _controllerTask = null;
                _mobileController = false;
                ControllerOwnershipChanged?.Invoke(false);
            }
        }
    }

    private void ShowDevices()
    {
        if (_server is not { } server) return;
        var list = new ListBox { MinHeight = 110, DisplayMemberPath = "Name" };
        var revoke = new Button { Content = "Revoke selected", IsEnabled = false };
        var dialog = new Window { Owner = Window.GetWindow(this), Title = "Paired devices", Width = 400,
            SizeToContent = SizeToContent.Height, WindowStartupLocation = WindowStartupLocation.CenterOwner };
        var page = new StackPanel { Margin = new Thickness(20) };
        dialog.SetResourceReference(Window.BackgroundProperty, "BgBrush");
        dialog.SetResourceReference(Window.ForegroundProperty, "TextPrimaryBrush");
        revoke.SetResourceReference(StyleProperty, "SecondaryButtonStyle");
        revoke.Margin = new Thickness(0, 10, 0, 0);
        dialog.Content = page;
        page.Children.Add(list);
        page.Children.Add(revoke);
        void RefreshList()
        {
            list.Items.Clear();
            foreach (var phone in server.PairedDevices) list.Items.Add(new PairedPhone(phone.Id, phone.Name));
            if (server.LegacyPairingEnabled) list.Items.Add(new PairedPhone("legacy", "Legacy 2.2.3 and pairing files"));
        }
        list.SelectionChanged += (_, _) => revoke.IsEnabled = list.SelectedItem is PairedPhone;
        revoke.Click += (_, _) =>
        {
            if (list.SelectedItem is not PairedPhone phone ||
                !NoticeWindow.Confirm(dialog, "Revoke pairing", $"Revoke access for {phone.Name}?", "Revoke access")) return;
            try { server.Revoke(phone.Id); RefreshList(); Refresh(); }
            catch (Exception error) when (error is System.IO.IOException or UnauthorizedAccessException)
            { NoticeWindow.Inform(dialog, "Could not revoke pairing", error.Message); }
        };
        RefreshList();
        dialog.ShowDialog();
    }

    private sealed record PairedPhone(string Id, string Name);

    private static AudioEndpointModel FindEndpoint()
    {
        var endpoints = ActiveDualSenseEndpoints();
        return endpoints is [var endpoint] ? endpoint
            : throw new InvalidOperationException(endpoints.Length == 0
                ? "Pairing is available. Enable the virtual DualSense to start streaming."
                : "Leave one virtual DualSense active to start streaming.");
    }

    private static AudioEndpointModel[] ActiveDualSenseEndpoints() =>
        new WindowsAudioEndpointService().GetAllRenderEndpoints()
            .Where(endpoint => endpoint.IsActive && endpoint.EndpointType == AudioEndpointType.VirtualDualSense)
            .ToArray();

    private void Refresh()
    {
        var server = _server;
        var phone = server?.ConnectedPhone;
        string? error = _startupError;
        if (error is null && server?.Status == "Error") error = server.Error;
        if (error is null && server?.IsPaired == true &&
            _controllerTask is { IsCompleted: true } && _bridge is { IsConnected: false } bridge)
            error = bridge.Status;
        var legacy = LegacyStatus?.Invoke() ?? default;
        RenderStatus(new(TestStatus(), _mode, phone?.Name, phone?.Address,
            server?.HapticCaptureActive == true, _listeningRequested, error,
            server?.ControllerMetadata, Ownership?.Mode ?? ControllerMode.Idle, legacy.Input, legacy.External));
        bool busy = _stopping is { IsCompleted: false };
        SessionButton.IsEnabled = ApplyButton.IsEnabled = !busy && !_shuttingDown;

        SavePairing.IsEnabled = server?.LegacyPairingEnabled == true && !_listenAddress.Equals(IPAddress.Any);
    }

    internal void RenderStatus(WirelessPageStatus view)
    {
        var session = view.Session;
        var controller = view.Controller;
        bool legacy = view.Ownership == ControllerMode.LegacyCortex;
        bool inputReady = session.ControllerReady && (controller?.InputReady ?? true);
        ConnectionHeadline.Text = !session.Running && view.Error is not null ? "Wireless could not start"
            : inputReady ? "Controller ready"
            : legacy && view.LegacyInput ? "Legacy controller connected"
            : session.Paired ? "Phone connected"
            : session.Running ? "Ready to pair" : "Wireless paused";
        StatusDot.Fill = (System.Windows.Media.Brush)FindResource(session.Paired ? "AccentBrush" : "TextSecondaryBrush");
        ConnectionDetails.Text = session.Paired
            ? string.Join("  ·  ", new[] { view.PhoneName ?? "HapticBridge Mobile", view.PhoneAddress }
                .Where(text => !string.IsNullOrWhiteSpace(text)))
            : session.Running ? "On the same network, open HapticBridge Mobile and select this PC. Approve the PIN if prompted."
            : "Resume wireless to accept a connection from Mobile.";
        SessionButton.Content = session.Running ? "Pause wireless" : "Resume wireless";
        var actionStyle = session.Running ? "SecondaryButtonStyle" : "PrimaryButtonStyle";
        if (!ReferenceEquals(SessionButton.Style, FindResource(actionStyle)))
            SessionButton.SetResourceReference(StyleProperty, actionStyle);
        DevicesButton.IsEnabled = session.Running;
        ConnectionError.Text = view.Error ?? "";
        ConnectionError.Visibility = view.Error is null ? Visibility.Collapsed : Visibility.Visible;
        PhysicalStatus.Text = controller is { Attached: true }
            ? $"{ControllerName(controller)} · {controller.Connection ?? "Unknown connection"}\n" +
              (controller.InputReady ? "Input ready" : "Detected · waiting for input")
            : controller is not null ? "Disconnected"
            : legacy ? view.LegacyInput ? "Apollo input · physical model unknown" : "Waiting for legacy input"
            : view.Mode == WirelessMode.ApolloCompatibility ? "Handled by Apollo / Artemis"
            : view.Mode == WirelessMode.HapticTesting ? "Only needed for playback on Mobile"
            : session.Physical ? "Input received · model unknown"
            : session.Paired ? "Controller details unavailable" : "Waiting for Mobile";
        VirtualStatus.Text = legacy ? view.LegacyIsExternal ? "Existing legacy controller" : "VIIPER DualSense · Legacy / Cortex"
            : session.VirtualReady ? "VIIPER DualSense · acquired"
            : view.Mode == WirelessMode.HapticTesting ? "Unused in this mode"
            : session.Paired ? "Waiting for a virtual DualSense" : "Waiting for Mobile";
        HapticStatus.Text = controller is not null
            ? (controller.HapticsInitialized ? "HyperSense initialized" :
                controller.HyperSenseSupported ? "Waiting for HyperSense initialization" : "HyperSense unavailable") +
              $"\n{controller.Renderer ?? "Unknown renderer"} · {controller.Strength}%"
            : legacy ? "Cortex · playback status on client"
            : view.Capturing ? "Capturing · check playback on Mobile"
            : session.Generating ? "Sending a test cue · playback status on Mobile"
            : view.Mode == WirelessMode.HapticTesting && session.Paired ? "Play a cue from Testing"
            : session.Paired ? "Waiting for the game haptic endpoint" : "Waiting for Mobile";
        CompanionStatus.Text = view.Mode != WirelessMode.Standalone ? "Available in DualSense Wireless mode"
            : inputReady ? "Touchpad ready · sensors on Mobile"
            : "Waiting for the controller";
        AudioStatus.Text = session.AudioError ?? (session.Listening
            ? session.Paired ? "Enabled · volume on Mobile" : "Enabled · waiting for Mobile"
            : view.AudioRequested ? "Select a physical Windows playback device" : "Off · optional");
        OperatingStatus.Text = legacy ? "Legacy / Cortex · Apollo controller input" : view.Mode switch
        {
            WirelessMode.ApolloCompatibility => "Apollo / Artemis compatibility",
            WirelessMode.HapticTesting => "Haptic testing only",
            _ when controller?.Artemis == ArtemisSessionStage.Streaming => "Native DualSense · Artemis\nApollo gamepads suppressed for this stream",
            _ when controller?.Artemis == ArtemisSessionStage.Preparing => "Native DualSense · Artemis requested\nWaiting for stream confirmation",
            _ when view.Ownership == ControllerMode.NativeDualSense => "Native DualSense · HapticBridge ownership",
            _ => "Automatic · waiting for connection"
        };
    }

    private static string ControllerName(WirelessControllerMetadata controller)
    {
        string model = controller.Model ?? "Unknown controller";
        return controller.Manufacturer is { } maker && !model.StartsWith(maker, StringComparison.OrdinalIgnoreCase)
            ? $"{maker} {model}" : model;
    }

    private Task StopAsync() => _stopping is { IsCompleted: false } ? _stopping : _stopping = StopCoreAsync();

    private async Task StopCoreAsync()
    {
        var server = _server;
        _server = null;
        _startupError = null;
        _pairingDialog?.Close();
        StopTest();
        _cues = null;
        SessionButton.IsEnabled = ApplyButton.IsEnabled = false;
        try
        {
            if (server is not null) await server.DisposeAsync();
        }
        catch (Exception error) { _startupError = error.Message; }
        finally { if (server is not null) _previousDiagnostics = server.SessionDiagnostics(); }
    }

    internal WirelessTestStatus TestStatus()
    {
        var server = _server;
        var peaks = server?.HapticPeaks ?? default;
        return new(server is not null, server?.IsPaired == true, _mode == WirelessMode.Standalone && (server is not null || _bridge is not null), _bridge?.IsConnected == true || (_mode == WirelessMode.ApolloCompatibility && server?.HapticCaptureActive == true),
            _mobileController, _cues?.IsActive == true, peaks.Left, peaks.Right,
            server?.ListeningEndpoint is not null && server.ListeningError is null, server?.ListeningError);
    }

    internal void PlayCue(WirelessDiagnosticCue cue)
    {
        if (TestStatus().CanPlayWirelessTests) _cues?.Play(cue);
    }

    internal void StopTest() => _cues?.Stop();

    internal Task<int> PlayAudioTestAsync(CancellationToken stop)
    {
        if (TestStatus().CanPlayWirelessTests && _server is { ListeningEndpoint: { } endpoint, ListeningError: null })
            return WasapiTestSignal.PlayAsync(endpoint.Id, false, stop);
        return Task.FromResult(0);
    }
}
