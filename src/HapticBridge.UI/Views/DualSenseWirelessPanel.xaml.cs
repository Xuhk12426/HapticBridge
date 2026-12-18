using System.Net;
using System.Net.NetworkInformation;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using HapticBridge.Audio.Services;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Integrations.Apollo;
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
    internal Func<CancellationToken, Task<ApolloHostIdentity?>>? ReadLocalApolloIdentity { get; set; }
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
            WirelessMode.HapticTesting => "Send cues from Studio without creating a virtual controller.",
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
            server.AssociationProvider = (uuid, pin, stop) =>
            {
                var readIdentity = ReadLocalApolloIdentity;
                if (readIdentity is null)
                    return Task.FromResult(new WirelessAssociationResponse(WirelessAssociationStatus.Unsupported));
                return ApolloAssociationResponder.RespondAsync(server, readIdentity, uuid, pin, stop);
            };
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
        bool native = view.Ownership == ControllerMode.NativeDualSense;
        bool integrated = native && controller?.Artemis is ArtemisSessionStage.Preparing or ArtemisSessionStage.Streaming;
        bool streaming = integrated && controller?.Artemis == ArtemisSessionStage.Streaming;
        bool inputReady = session.Paired && (controller?.InputReady ?? session.Physical);
        bool acquired = session.Paired && session.VirtualReady;
        bool feedback = session.Paired && controller is { Attached: true } &&
            (controller.SensaHdSupported ? controller.SensaHdInitialized : controller.HapticsInitialized);
        void Step(System.Windows.Controls.TextBlock label, System.Windows.Shapes.Path light,
                  bool ready, string done, string waiting)
        {
            string value = ready ? "✓  " + done : waiting;
            if (label.Text == value) return;
            label.Text = value;
            label.SetResourceReference(ForegroundProperty, ready ? "AccentBrush" : "TextSecondaryBrush");
            light.Stroke = (System.Windows.Media.Brush)new System.Windows.Media.BrushConverter()
                .ConvertFromString(ready ? "#5BEACA" : "#49616F")!;
        }
        if (legacy)
        {
            Step(PairStep, LinkLight, view.LegacyInput, "Artemis", "01   Open Artemis");
            Step(InputStep, GripLights, view.LegacyInput, "Input live", "02   Press a button");
            Step(FeedbackStep, SignalLight, false, "", "External Cortex");
        }
        else
        {
            Step(PairStep, LinkLight, session.Paired, "Phone paired", "01   Pair phone");
            Step(InputStep, GripLights, inputReady, "Input live",
                controller is { Attached: true } ? "02   Check input" : "02   Attach USB");
            Step(FeedbackStep, SignalLight, feedback, "Haptics initialized", "03   Check haptics");
        }
        string missing = !session.Paired ? (session.Running ? "Awaiting an authenticated phone" : "Wireless paused")
            : controller is { Attached: false } ? "Waiting for controller"
            : controller is { Attached: true, InputReady: false } ? "Waiting for controller input or USB permission"
            : view.Error is not null ? "Controller acquisition needs attention"
            : !acquired ? "Waiting for virtual DualSense"
            : !view.Capturing ? "Waiting for capture endpoint"
            : controller != null && !feedback ? "Waiting for haptic initialization"
            : "Ready";
        ConnectionHeadline.Text = !session.Running && view.Error is not null ? "Wireless could not start"
            : legacy && view.LegacyInput ? "Legacy controller connected"
            : inputReady && acquired ? "Controller ready"
            : session.Paired ? "Phone connected"
            : session.Running ? "Ready to pair" : "Wireless paused";
        StatusDot.Fill = (System.Windows.Media.Brush)FindResource(view.Error is not null ? "ErrorBrush"
            : inputReady && acquired || legacy && view.LegacyInput ? "SuccessBrush"
            : session.Paired ? "WarningBrush" : "TextSecondaryBrush");
        ConnectionDetails.Text = session.Paired
            ? string.Join("  ·  ", new[] { "Authenticated phone", view.PhoneName ?? "HapticBridge Mobile", view.PhoneAddress }
                .Where(text => !string.IsNullOrWhiteSpace(text)))
            : legacy ? "Legacy / Cortex uses the external Artemis client."
            : session.Running ? "Join the same network. On Mobile, open Play → Connect, select this PC and follow the PIN prompt."
            : "Resume wireless to accept a connection from Mobile.";
        SessionButton.Content = session.Running ? "Pause wireless" : "Resume wireless";
        var actionStyle = session.Running ? "SecondaryButtonStyle" : "PrimaryButtonStyle";
        if (!ReferenceEquals(SessionButton.Style, FindResource(actionStyle)))
            SessionButton.SetResourceReference(StyleProperty, actionStyle);
        DevicesButton.IsEnabled = session.Running;
        ConnectionError.Text = view.Error ?? "";
        ConnectionError.Visibility = view.Error is null ? Visibility.Collapsed : Visibility.Visible;
        OperatingStatus.Text = legacy ? "Legacy / Cortex"
            : view.Mode == WirelessMode.HapticTesting ? "Haptic testing only"
            : view.Mode == WirelessMode.ApolloCompatibility ? "Apollo / Artemis compatibility"
            : integrated ? "Native DualSense — Integrated Artemis"
            : native ? "Native DualSense — Standalone" : "Automatic";
        OperatingDetails.Text = legacy ? "Apollo controller input · external Cortex haptics"
            : integrated ? streaming ? "Artemis streaming · Apollo gamepads suppressed for this stream"
                : "Artemis is establishing the stream"
            : native ? $"HapticBridge input · {missing}"
            : view.Mode == WirelessMode.HapticTesting ? "Controlled haptic playback from Studio"
            : missing;
        bool attached = controller is { Attached: true };
        bool physicalPresent = legacy ? view.LegacyInput : attached || inputReady;
        var artwork = PhysicalControllerArtwork.Resolve(physicalPresent,
            !legacy && attached ? controller?.VendorId : null, !legacy && attached ? controller?.ProductId : null);
        if (PhysicalArtwork.Source != artwork) PhysicalArtwork.Source = artwork;
        PhysicalName.Text = legacy ? view.LegacyInput ? "Physical model unknown" : "Waiting for Apollo input"
            : controller is { Attached: true } liveController ? ControllerName(liveController)
            : controller is not null ? "No controller attached"
            : inputReady ? "Physical model unknown"
            : session.Paired ? "Controller unavailable" : "No controller connected";
        PhysicalStatus.Text = legacy ? view.LegacyInput ? "Apollo input ready" : "Legacy / Cortex"
            : controller is { Attached: true } physical
            ? $"{physical.Connection ?? "Connection type unknown"}\n" + (inputReady ? "Input ready" : "Waiting for input")
            : controller is not null ? "Waiting for USB"
            : view.Mode == WirelessMode.ApolloCompatibility ? "Handled by Apollo / Artemis"
            : view.Mode == WirelessMode.HapticTesting ? "Required for playback on Mobile"
            : inputReady ? "Input received"
            : session.Paired ? "Controller details unavailable" : "Waiting for Mobile";
        VirtualStatus.Text = legacy ? view.LegacyIsExternal ? "Existing legacy controller" : "VIIPER DualSense · Legacy / Cortex"
            : acquired ? "VIIPER DualSense · acquired"
            : view.Mode == WirelessMode.HapticTesting ? "Unused in this mode"
            : view.Error is not null ? "Acquisition unavailable · see session status"
            : session.Paired ? "Waiting for virtual DualSense" : "Waiting for Mobile";
        CaptureStatus.Text = legacy ? "Managed by external Cortex client"
            : view.Capturing ? "Windows capture active"
            : session.Generating ? "Sending a test cue"
            : session.Paired ? "Waiting for capture endpoint" : "Waiting for Mobile";
        HapticStatus.Text = legacy ? "Cortex · playback managed by external client"
            : controller is { Attached: true }
            ? (controller.SensaHdSupported
                ? controller.SensaHdInitialized ? "Sensa HD frame acknowledged" : "Waiting for Sensa HD initialization"
                : controller.HapticsInitialized ? "HyperSense initialized" :
                controller.HyperSenseSupported ? "Waiting for haptic initialization" : "HyperSense unavailable") +
                (controller.Renderer is { } renderer ? $"\n{renderer} · {controller.Strength}%" : "")
            : view.Capturing || session.Generating ? "Mobile delivery status unavailable"
            : view.Mode == WirelessMode.HapticTesting && session.Paired ? "Play a cue from Studio"
            : session.Paired ? controller is null ? "Mobile readiness unavailable" : "Waiting for a USB controller"
            : "Waiting for Mobile";
        CompanionStatus.Text = legacy ? "Managed by external client"
            : view.Mode != WirelessMode.Standalone ? "Unavailable in this mode"
            : integrated ? "Motion forwarded when gameplay has focus"
            : inputReady && acquired ? "Touchpad available · motion managed on Mobile"
            : "Waiting for controller readiness";
        AudioStatus.Text = legacy ? "External legacy audio · check Artemis / Cortex"
            : integrated ? streaming ? "Artemis game audio · playback status unavailable"
                : "Artemis game audio · stream starting"
            : session.AudioError ?? (session.Listening
                ? session.Paired ? "Standalone listening enabled · volume on Mobile" : "Standalone listening enabled · waiting for Mobile"
                : view.AudioRequested ? "Select a physical Windows playback device" : "Standalone listening off · optional");
    }

    private void ResizeReadiness(object sender, SizeChangedEventArgs args)
    {
        ReadinessGrid.Columns = args.NewSize.Width >= 690 ? 3 : args.NewSize.Width >= 440 ? 2 : 1;
    }

    private static string ControllerName(WirelessControllerMetadata controller)
    {
        string model = (controller.VendorId, controller.ProductId) switch
        {
            (0x1532, 0x071a) => "Kishi Ultra",
            (0x1532, 0x0724) => "Kishi V3 Pro",
            (0x1532, 0x0727 or 0x0729) => "Kishi V3 Pro XL",
            _ => controller.Model ?? "Physical model unknown"
        };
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
