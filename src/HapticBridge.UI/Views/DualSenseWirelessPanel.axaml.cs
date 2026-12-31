using HapticBridge.UI.Themes;
using HapticBridge.Core.Spatial;
using System.Net;
using System.Net.NetworkInformation;
using HapticBridge.Audio.Services;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Integrations.Apollo;
using HapticBridge.Core.Models;
using HapticBridge.Integrations.VIIPER;
using HapticBridge.UI.ViewModels;

namespace HapticBridge.UI.Views;

internal enum WirelessMode { Standalone, HapticTesting }

internal readonly record struct WirelessTestStatus(bool Running, bool Paired, bool Independent, bool VirtualReady,
    bool Physical, bool Generating, int LeftPeak, int RightPeak, bool Listening, string? AudioError, bool Primary=false, bool ExternalReady=false, bool ExternalInput=false)
{
    internal bool ControllerReady => Paired && (VirtualReady || ExternalReady) && Physical;
    internal bool CanPlayWirelessTests => Paired && (!Independent || ControllerReady);
}

internal readonly record struct WirelessPageStatus(WirelessTestStatus Session, WirelessMode Mode, string? PhoneName = null,
    string? PhoneAddress = null, bool Capturing = false, bool AudioRequested = false, string? Error = null,
    WirelessControllerMetadata? Controller = null, ControllerMode Ownership = ControllerMode.Idle,
    WirelessDiscoveryHealth? Discovery = null, bool Accepting = true);

public partial class DualSenseWirelessPanel : UserControl
{
    internal Func<CancellationToken, Task<(string Address, string Ssid, string Password, int Security)?>>? DirectNetwork { get; set; }
    internal Func<CancellationToken, Task<ApolloHostIdentity?>>? ReadLocalApolloIdentity { get; set; }
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromMilliseconds(300) };
    private WirelessHapticCueSource? _cues;
    internal WirelessLatency Latency { get; } = new();
    private WirelessHapticServer? _server;
    private volatile ViiperControllerBridge? _bridge;
    private Task? _controllerTask, _stopping;
    private string[] _previousDiagnostics = [];
    private Window? _pairingDialog;
    private bool _shuttingDown, _spatialTransition, _settingsApplying;
    private string? _startupError;
    private volatile bool _mobileController;
    internal HapticBridge.Core.Spatial.SpatialProfile? NextSpatial { get; set; }
    internal bool NextPcInput {get;set;}
    private bool _primaryMode,_externalInput;
    private volatile bool _externalReady;
    internal ILiveEventFeed? DigFeed { get; set; }
    internal Observations? Samples {get;set;}
    internal IReadOnlyList<(string Id,string Name)> Phones => _server?.PairedDevices??[];
    internal Func<Task>? BeforeStreaming {get;set;}
    internal int? GamePid {get;set;}
    internal bool RemoteActive => _server?.IsPaired==true;
    // Stop the old renderer/session before its observation store is
    // disposed or a new profile is prepared. Preserve a deliberately
    // stopped listener, and never resurrect it during app shutdown.
    internal async Task<bool> PauseSpatialListener()
    {
        _spatialTransition=true;
        SessionButton.IsEnabled = ApplyButton.IsEnabled = false;
        bool running = _server != null || _settingsApplying;
        if(running || _stopping is {IsCompleted:false}) await StopAsync();
        return running;
    }
    internal void ResumeSpatialListener(bool wasRunning)
    {
        _spatialTransition=false;
        if(wasRunning && !_shuttingDown) StartListener();
    }
    internal string? ObserveGame { get; set; }
    internal SessionEvidence? LastSession { get; set; }
    private bool _listeningRequested;
    private WirelessMode _mode;
    private IPAddress _listenAddress = IPAddress.Any;
    internal Action? ShowTesting { get; set; }
    internal Func<bool>? HasActiveTest { get; set; }
    internal Action<WirelessControllerState>? ControllerStateChanged { get; set; }
    internal Action<bool>? ControllerOwnershipChanged { get; set; }
    internal ControllerModeOwnership? Ownership { get; set; }

    public DualSenseWirelessPanel()
    {
        InitializeComponent();
        RefreshAddressPicker();
        AddressPicker.DropDownOpened += (_, _) => RefreshAddressPicker();
        _timer.Tick += (_, _) => Refresh();
        PropertyChanged += (_, e) =>
        {
            if (e.Property != IsVisibleProperty) return;
            if (IsEffectivelyVisible) { Refresh(); _timer.Start(); }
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

    private void ModeChanged(object? sender, SelectionChangedEventArgs args)
    {
        if (PhoneAudio is not null) UpdateModeSettings();
    }

    private void UpdateModeSettings()
    {
        PhoneAudio.IsEnabled = SelectedMode == WirelessMode.Standalone;
        ModeDescription.Text = SelectedMode switch
        {
            WirelessMode.HapticTesting => "Send cues from Controller tests without creating a virtual controller.",
            _ => "Authenticated Mobile connections use Native DualSense."
        };
    }

    private void OpenTesting(object? sender, RoutedEventArgs args) => ShowTesting?.Invoke();
    private void OpenDevices(object? sender, RoutedEventArgs args) => ShowDevices();

    private async void ToggleSession(object? sender, RoutedEventArgs args) => await ToggleWirelessAsync();

    internal bool CanToggleWireless => !_spatialTransition && !_settingsApplying && !_shuttingDown && _stopping is not { IsCompleted: false };

    internal async Task ToggleWirelessAsync()
    {
        if (!CanToggleWireless) return;
        if (_server is null) StartListener();
        else if (!_server.AcceptingConnections && !_server.IsPaired)
        {
            await StopAsync();
            if (!_shuttingDown) StartListener();
        }
        else await StopAsync();
        Refresh();
    }

    private async void ApplySettings(object? sender, RoutedEventArgs args)
    {
        if (_spatialTransition || _settingsApplying) return;
        _settingsApplying=true;
        try
        {
            await StopAsync();
            if (!_shuttingDown) StartListener();
        }
        finally { _settingsApplying=false; }
    }

    private void ExportPairing(object? sender, RoutedEventArgs args)
    {
        if (_server is not { LegacyPairingEnabled: true } server || _listenAddress.Equals(IPAddress.Any)) return;
        var dialog = new System.Windows.Forms.SaveFileDialog { FileName = "hapticbridge-pairing.txt", Filter = "Pairing text (*.txt)|*.txt" };
        if (dialog.ShowDialog() != System.Windows.Forms.DialogResult.OK) return;
        try { System.IO.File.WriteAllText(dialog.FileName, $"HB3/{_listenAddress}/{server.Fingerprint}/{server.PairingToken}"); }
        catch (Exception error) when (error is System.IO.IOException or UnauthorizedAccessException)
        { _startupError = error.Message; Refresh(); }
    }

    internal string? CompanionName => _server?.ConnectedPhone?.Name;
    internal void RecordApolloStage(string stage) => _server?.RecordApolloStage(stage);

    internal string SessionReport()
    {
        using var process = System.Diagnostics.Process.GetCurrentProcess();
        var server = _server;
        var entries = server?.SessionDiagnostics() ?? _previousDiagnostics;
        var mobile = server?.ControllerMetadata;
        var dashboard = DataContext as DashboardViewModel;
        var apollo = dashboard?.ApolloSettings;
        (int Left, int Right)? peaks = server?.IsPaired == true ? server.HapticPeaks : null;
        return string.Join(Environment.NewLine, new[] {
            $"Windows · {typeof(App).Assembly.GetName().Version} · {Environment.OSVersion}",
            $".NET {Environment.Version} · {System.Runtime.InteropServices.RuntimeInformation.ProcessArchitecture}",
            $"UTC {DateTimeOffset.UtcNow:O} · CPU time {process.TotalProcessorTime} · working set {process.WorkingSet64 / 1048576} MiB",
            $"Wireless · {ConnectionHeadline.Text} · {OperatingStatus.Text}",
            $"Playing mode {dashboard?.PageTitle ?? "unavailable"} · wireless mode {_mode}",
            $"Apollo {apollo?.IntegratedLabel ?? "unavailable"} · {apollo?.DisplayStatus ?? "unavailable"} · network mode {apollo?.ConnectionMode.ToString() ?? "unavailable"}",
            $"Local route {server?.LocalRoute ?? "unavailable"} · phone authorized {server?.IsPaired == true}",
            $"Controller · {PhysicalStatus.Text} · {VirtualStatus.Text} · ownership {Ownership?.Mode.ToString() ?? "unavailable"} · VIIPER {_bridge?.Status ?? "idle"}",
            $"Android input ready {mobile?.InputReady.ToString() ?? "unavailable"} · haptics initialized {(mobile is null ? "unavailable" : (mobile.HapticsInitialized || mobile.SensaHdInitialized).ToString())}",
            $"Android renderer {mobile?.Renderer ?? "unavailable"} · Artemis {mobile?.Artemis.ToString() ?? "unavailable"}",
            $"Haptic capture active {server?.HapticCaptureActive == true} · listening requested {_listeningRequested} · endpoint available {server?.ListeningEndpoint is not null}",
            $"Recent haptic peaks {(peaks is null ? "unavailable" : $"{peaks.Value.Left}/{peaks.Value.Right}")}",
            $"Listening error {server?.ListeningError is not null} · connection error {ConnectionError.IsVisible}",
            server?.Latency.Summary() ?? "Latency measurements unavailable.",
            "Session events · Windows UTC and Android device time"
        }.Concat(entries));
    }

    private void OpenPinPairing(WirelessPinPairing request)
    {
        if (!request.Ready || _shuttingDown) return;
        var dialog = new Window
        {
            Title = "Incoming pairing request", Width = 385, SizeToContent = SizeToContent.Height,
            WindowStartupLocation = WindowStartupLocation.CenterOwner, CanResize = false
        };
        var page = new StackPanel { Margin = new Thickness(20) };
        _pairingDialog = dialog;
        dialog.Content = page;
        page.Children.Add(new TextBlock
        {
            Text = $"Request from {request.PhoneName}. Enter the six digits shown on your phone.",
            TextWrapping = TextWrapping.Wrap
        });
        var input = new TextBox { MaxLength = 6, Width = 130, HorizontalAlignment = HorizontalAlignment.Left,
            Margin = new Thickness(0, 10, 0, 12) };
        Avalonia.Automation.AutomationProperties.SetName(input, "Six-digit pairing PIN");
        input.TextInput += (_, args) => args.Handled = args.Text?.Any(c => c is < '0' or > '9') == true;
        var confirm = new Button { Content = UiLocale.Text("Pair"), IsDefault = true, IsEnabled = false };
        var reject = new Button { Content = "Reject", IsCancel = true, Margin = new Thickness(0, 0, 8, 0) };
        var feedback = new TextBlock { TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 8, 0, 0) };
        confirm.Classes.Add("primary");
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
            confirm.IsEnabled = request.Ready && input.Text?.Length == 6 && input.Text.All(c => c is >= '0' and <= '9');
            if (submitted || request.Ready) return;
            feedback.Text = request.Expired ? "This PIN expired. Try again on your phone." : "This request ended. Try again on your phone.";
            feedback.Foreground = (Brush)Application.Current!.Resources["ErrorBrush"]!;
            input.IsEnabled = false;
            reject.Content = UiLocale.Text("Close");
        };
        confirm.Click += (_, _) =>
        {
            submitted = request.Confirm(input.Text ?? "");
            feedback.Text = submitted ? "PIN matched. Confirm the match on your phone." :
                "PIN did not match. Try pairing again on your phone.";
            feedback.Foreground = (Brush)Application.Current!.Resources[submitted ? "SuccessBrush" : "ErrorBrush"]!;
            timer.Stop();
            input.Text = "";
            input.IsEnabled = confirm.IsEnabled = false;
            reject.Content = UiLocale.Text("Close");
        };
        dialog.Closed += (_, _) =>
        {
            timer.Stop();
            if (ReferenceEquals(_pairingDialog, dialog)) _pairingDialog = null;
            if (!submitted) request.Cancel();
        };
        dialog.Loaded += (_, _) => input.Focus();
        input.TextChanged += (_, _) => confirm.IsEnabled = request.Ready &&
            input.Text?.Length == 6 && input.Text.All(c => c is >= '0' and <= '9');
        timer.Start();
        if (TopLevel.GetTopLevel(this) is Window { WindowState: WindowState.Minimized } main) main.WindowState = WindowState.Normal;
        dialog.Show((Window)TopLevel.GetTopLevel(this)!);
        dialog.Activate();
    }

    internal void StartListener()
    {
        if (_server is not null || _shuttingDown || _spatialTransition || _stopping is { IsCompleted: false }) return;
        try
        {
            _listenAddress = AddressPicker.SelectedItem as IPAddress ?? IPAddress.Any;
            _mode = SelectedMode;
            _listeningRequested = _mode == WirelessMode.Standalone && PhoneAudio.IsChecked == true;
            _startupError = null;
            var spatial = _mode == WirelessMode.Standalone ? NextSpatial : null;
            _primaryMode=spatial?.Graph?.PreferAuthorizedEffects==true && DigFeed is AuthorizedEventFeed;
            _externalInput=_primaryMode && NextPcInput;
            _externalReady=false;
            var listening = _listeningRequested || spatial is not null ? new WindowsAudioEndpointService().GetDefaultPlaybackEndpoint() : null;
            if (listening is not { IsActive: true, EndpointType: AudioEndpointType.PhysicalPlayback }) listening = null;
            bool cuesOnly = _mode == WirelessMode.HapticTesting;
            _cues = new WirelessHapticCueSource();
            _server = new WirelessHapticServer(_listenAddress) { ListeningEndpoint = _listeningRequested ? listening : null, Latency = Latency,
                Observations = spatial is not null && ObserveGame is string id ? new SessionEvidence(id) : null,
                Samples = Samples, Integrated = DigFeed, GamePid=GamePid, BeforeStreaming=BeforeStreaming,
                SpatialSettings = spatial, SpatialEndpoint = spatial is null ? null : listening,
                DiagnosticCues = cuesOnly ? null : _cues,
                AcquireControllerSession = _mode == WirelessMode.Standalone ? stop=>AcquireControllerAsync(stop,_primaryMode,_externalInput) : null };
            var server = _server;
            server.DirectNetwork = DirectNetwork;
            server.AssociationProvider = (uuid, pin, stop) =>
            {
                var readIdentity = ReadLocalApolloIdentity;
                if (readIdentity is null)
                    return Task.FromResult(new WirelessAssociationResponse(WirelessAssociationStatus.Unsupported));
                return ApolloAssociationResponder.RespondAsync(server, readIdentity, uuid, pin, stop);
            };
            server.PairingRequested += request => Dispatcher.UIThread.Post(() =>
            {
                if (ReferenceEquals(_server, server))
                {
                    _pairingDialog?.Close();
                    OpenPinPairing(request);
                }
            });
            server.Authenticated += () => Dispatcher.UIThread.Post(() =>
            {
                if (ReferenceEquals(_server, server)) _pairingDialog?.Close();
            });
            if (cuesOnly)
                _ = _server.StartCueTestAsync(_cues);
            else if (_primaryMode)
            {
                _ = server.StartPrimaryAsync(state=>
                {
                    if(!_externalInput)_bridge?.ApplyWirelessState(state);
                    _mobileController=state.PhysicalAttached;
                    ControllerStateChanged?.Invoke(state);
                },()=>_externalInput?_externalReady:_bridge?.IsConnected==true);
            }
            else if (_mode == WirelessMode.Standalone)
            {
                _ = server.StartAsync(() => _bridge?.IsConnected == true ? FindEndpoint() :
                    throw new InvalidOperationException(_bridge?.Status ?? "Starting virtual DualSense"), state =>
                {
                    _bridge?.ApplyWirelessState(state);
                    _mobileController = state.PhysicalAttached;
                    ControllerStateChanged?.Invoke(state);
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

    private async Task<WirelessHapticServer.ControllerSession> AcquireControllerAsync(CancellationToken stop,bool primary,bool external)
    {
        bool legacyInput = !external && await Task.Run(()=>ViiperControllerTest.HasLegacyGamepadCandidate()||primary&&ViiperControllerTest.HasLegacyXbox360Gamepad(),stop).ConfigureAwait(false);
        return await Dispatcher.UIThread.InvokeAsync(() =>
        {
            stop.ThrowIfCancellationRequested();
            if (legacyInput || HasActiveTest?.Invoke() == true || !external&&ActiveDualSenseEndpoints().Length != 0)
            {
                _startupError = "Another virtual controller or haptic test is active. End it before connecting.";
                throw new InvalidOperationException(_startupError);
            }
            var lease = Ownership?.TryAcquire(primary?ControllerMode.PrimaryGameEffects:ControllerMode.NativeDualSense);
            if (Ownership is not null && lease is null)
                throw new InvalidOperationException("Another session owns the controller.");
            _startupError = null;
            if(external)
            {
                _externalReady=true;ControllerOwnershipChanged?.Invoke(true);
                return new WirelessHapticServer.ControllerSession(async ()=>{
                    await Dispatcher.UIThread.InvokeAsync(()=>{lease?.Dispose();_externalReady=false;_mobileController=false;ControllerOwnershipChanged?.Invoke(false);ControllerStateChanged?.Invoke(WirelessControllerState.Unavailable);});
                });
            }
            var bridge = _bridge = new ViiperControllerBridge(primary);
            try
            {
                ControllerOwnershipChanged?.Invoke(true);
                Task controller = _controllerTask = bridge.StartAsync();
                return new WirelessHapticServer.ControllerSession(
                    () => Dispatcher.UIThread.InvokeAsync(() => ReleaseControllerAsync(bridge, controller, lease)),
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
                ControllerStateChanged?.Invoke(WirelessControllerState.Unavailable);
                ControllerOwnershipChanged?.Invoke(false);
            }
        }
    }

    private void ShowDevices()
    {
        if (_server is not { } server) return;
        var list = new ListBox { MinHeight = 110, DisplayMemberBinding = new Avalonia.Data.Binding("Name") };
        var revoke = new Button { Content = UiLocale.Text("Revoke selected"), IsEnabled = false };
        var dialog = new Window { Title = UiLocale.Text("Paired devices"), Width = 400,
            SizeToContent = SizeToContent.Height, WindowStartupLocation = WindowStartupLocation.CenterOwner };
        var page = new StackPanel { Margin = new Thickness(20) };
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
        revoke.Click += async (_, _) =>
        {
            if (list.SelectedItem is not PairedPhone phone ||
                !await NoticeWindow.Confirm(dialog, "Revoke pairing", $"Revoke access for {phone.Name}?", "Revoke access")) return;
            try { server.Revoke(phone.Id); RefreshList(); Refresh(); }
            catch (Exception error) when (error is System.IO.IOException or UnauthorizedAccessException)
            { NoticeWindow.Inform(dialog, "Could not revoke pairing", error.Message); }
        };
        RefreshList();
        _ = dialog.ShowDialog((Window)TopLevel.GetTopLevel(this)!);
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
        SpatialStatus.Text = UiLocale.Display(CurrentProcessingStatus());
        var phone = server?.ConnectedPhone;
        string? error = _startupError;
        if (error is null && server?.Status == "Error") error = server.Error;
        if (error is null) error = server?.ListenerError;
        if (error is null && server?.IsPaired == true &&
            _controllerTask is { IsCompleted: true } && _bridge is { IsConnected: false } bridge)
            error = bridge.Status;
        RenderStatus(new(TestStatus(), _mode, phone?.Name, phone?.Address,
            server?.HapticCaptureActive == true || server?.PrimaryEffectsLive==true, _listeningRequested, error,
            server?.ControllerMetadata, Ownership?.Mode ?? ControllerMode.Idle, server?.DiscoveryHealth, server?.AcceptingConnections ?? false));
        bool busy = _spatialTransition || _stopping is { IsCompleted: false };
        SessionButton.IsEnabled = ApplyButton.IsEnabled = !busy && !_shuttingDown;

        SavePairing.IsEnabled = server?.LegacyPairingEnabled == true && !_listenAddress.Equals(IPAddress.Any);
    }

    internal void RenderStatus(WirelessPageStatus view)
    {
        var session = view.Session;
        var controller = view.Controller;
        bool native = view.Ownership == ControllerMode.NativeDualSense;
        bool integrated = native && controller?.Artemis is ArtemisSessionStage.Preparing or ArtemisSessionStage.Streaming;
        bool streaming = integrated && controller?.Artemis == ArtemisSessionStage.Streaming;
        bool inputReady = session.Paired && (session.ExternalInput || (controller?.InputReady ?? session.Physical));
        bool acquired = session.Paired && (session.VirtualReady || session.ExternalReady);
        bool feedback = session.Paired && controller is { Attached: true } &&
            (controller.SensaHdSupported ? controller.SensaHdInitialized : controller.HapticsInitialized);
        void Step(TextBlock label, Avalonia.Controls.Shapes.Path light,
                  bool ready, string done, string waiting)
        {
            string value = ready ? "✓  " + UiLocale.Text(done) : UiLocale.Text(waiting);
            if (label.Text == value) return;
            label.Text = value;
            label.Foreground = (Brush)Application.Current!.Resources[ready ? "TextPrimaryBrush" : "TextSecondaryBrush"]!;
            light.Stroke = (Brush)Avalonia.Media.Brush.Parse(ready ? "#5BEACA" : "#49616F")!;
        }
        {
            Step(PairStep, LinkLight, session.Paired, "Phone paired", "○  Pair phone");
            Step(InputStep, GripLights, inputReady, "Input live",
                controller is { Attached: true } ? "○  Check input" : "○  Attach USB");
            Step(FeedbackStep, SignalLight, feedback, "Haptics initialized", "○  Check haptics");
        }
        string missing = !session.Paired ? (session.Running ? "Awaiting an authenticated phone" : "Wireless paused")
            : controller is { Attached: false } ? "Waiting for controller"
            : !session.ExternalInput && controller is { Attached: true, InputReady: false } ? "Waiting for controller input or USB permission"
            : view.Error is not null ? "Controller acquisition needs attention"
            : !acquired ? session.Primary ? "Waiting for game input" : "Waiting for virtual DualSense"
            : !view.Capturing ? session.Primary ? "Waiting for game effect data" : "Waiting for capture endpoint"
            : controller != null && !feedback ? "Waiting for haptic initialization"
            : "Ready";
        bool listenerUnavailable = session.Running && !session.Paired && !view.Accepting;
        bool discoveryPending = session.Running && !session.Paired && view.Accepting && view.Discovery is { State: DiscoveryState.Starting or DiscoveryState.Retrying or DiscoveryState.Stopped };
        string? discoveryWarning = session.Running && !session.Paired ? view.Discovery?.Error : null;
        ConnectionHeadline.Text = !session.Running && view.Error is not null ? "Wireless could not start"
            : inputReady && acquired ? "Controller ready"
            : session.Paired ? "Phone connected"
            : listenerUnavailable ? "Wireless listener unavailable"
            : discoveryPending ? "Wireless ready · discovery pending"
            : session.Running ? "Ready to pair" : "Wireless paused";
        StatusDot.Fill = (Brush)Application.Current!.Resources[view.Error is not null ? "ErrorBrush"
            : inputReady && acquired ? "SuccessBrush"
            : session.Paired || listenerUnavailable || discoveryPending || discoveryWarning is not null ? "WarningBrush" : "TextSecondaryBrush"]!;
        ConnectionDetails.Text = session.Paired
            ? string.Join("  ·  ", new[] { "Authenticated phone", view.PhoneName ?? "HapticBridge Mobile", view.PhoneAddress }
                .Where(text => !string.IsNullOrWhiteSpace(text)))
            : listenerUnavailable ? "Restart wireless to accept connections."
            : discoveryPending ? "The TCP listener is ready; automatic PC discovery is starting or retrying. Use the PC address in Mobile advanced connection options if needed."
            : session.Running ? "On the same network, open Play → Connect on Mobile and select this PC."
            : "Resume wireless to accept a connection from Mobile.";
        SessionButton.Content = UiLocale.Text(listenerUnavailable ? "Restart wireless" : session.Running ? "Pause wireless" : "Resume wireless");
        var actionStyle = session.Running ? "SecondaryButtonStyle" : "PrimaryButtonStyle";
        SessionButton.Classes.Set("primary", actionStyle == "PrimaryButtonStyle");
        DevicesButton.IsEnabled = session.Running;
        ConnectionError.Text = view.Error ?? discoveryWarning ?? "";
        ConnectionError.IsVisible = view.Error is not null || discoveryWarning is not null;
        OperatingStatus.Text = view.Mode == WirelessMode.HapticTesting ? "Haptic testing only"
            : session.Primary ? "Game-derived spatial haptics"
            : integrated ? "Native DualSense — Integrated Artemis"
            : native ? "Native DualSense — Standalone" : "Automatic";
        OperatingDetails.Text = integrated ? streaming ? "Artemis streaming · Apollo gamepads suppressed for this stream"
                : "Artemis is establishing the stream"
            : session.Primary ? (session.ExternalInput?"Existing PC controller · phone output only":"Standard XInput · ordinary rumble suppressed on owned device")+" · "+missing
            : native ? $"HapticBridge input · {missing}"
            : view.Mode == WirelessMode.HapticTesting ? "Controlled haptic playback from Controller tests"
            : missing;
        bool attached = controller is { Attached: true };
        bool physicalPresent = attached || inputReady;
        var artwork = PhysicalControllerArtwork.Resolve(physicalPresent,
            attached ? controller?.VendorId : null, attached ? controller?.ProductId : null);
        PhysicalArtwork.IsVisible = physicalPresent;
        if (PhysicalArtwork.Source != artwork) PhysicalArtwork.Source = artwork;
        PhysicalName.Text = controller is { Attached: true } liveController ? ControllerName(liveController)
            : controller is not null ? "No controller attached"
            : inputReady ? "Physical model unknown"
            : session.Paired ? "Controller unavailable" : "No controller connected";
        PhysicalStatus.Text = controller is { Attached: true } physical
            ? $"{physical.Connection ?? "Connection type unknown"}\n" + (inputReady ? "Input ready" : "Waiting for input")
            : controller is not null ? "Waiting for USB"
            : view.Mode == WirelessMode.HapticTesting ? "Required for playback on phone"
            : inputReady ? "Input received"
            : session.Paired ? "Controller details unavailable" : "Waiting for phone";
        VirtualTitle.Text = UiLocale.Text(session.Primary ? "Controller input" : "Virtual DualSense");
        VirtualStatus.Text = acquired ? session.Primary ? session.ExternalInput ? "PC input · no virtual controller" : "VIIPER XInput · acquired" : "VIIPER DualSense · acquired"
            : view.Mode == WirelessMode.HapticTesting ? "Unused in this mode"
            : view.Error is not null ? "Acquisition unavailable · see session status"
            : session.Paired ? session.Primary ? "Waiting for input route" : "Waiting for virtual DualSense" : "Waiting for phone";
        CaptureStatus.Text = view.Capturing ? session.Primary ? "Game effect feed active" : "Windows capture active"
            : session.Generating ? "Sending a test cue"
            : session.Paired ? "Waiting for capture endpoint" : "Waiting for phone";
        HapticStatus.Text = controller is { Attached: true }
            ? (controller.SensaHdSupported
                ? controller.SensaHdInitialized ? "Sensa HD frame acknowledged" : "Waiting for Sensa HD initialization"
                : controller.HapticsInitialized ? "HyperSense initialized" :
                controller.HyperSenseSupported ? "Waiting for haptic initialization" : "HyperSense unavailable") +
                (controller.Renderer is { } renderer ? $"\n{renderer} · {controller.Strength}%" : "")
            : view.Capturing || session.Generating ? "Phone delivery status unavailable"
            : view.Mode == WirelessMode.HapticTesting && session.Paired ? "Play a cue from Controller tests"
            : session.Paired ? controller is null ? "Phone readiness unavailable" : "Waiting for a USB controller"
            : "Waiting for phone";
        CompanionStatus.Text = view.Mode != WirelessMode.Standalone ? "Unavailable in this mode"
            : session.Primary ? "Touchpad and motion require Native DualSense mode"
            : integrated ? "Motion forwarded when gameplay has focus"
            : inputReady && acquired ? "Touchpad available · motion managed on phone"
            : "Waiting for controller readiness";
        AudioStatus.Text = integrated ? streaming ? "Artemis game audio · playback status unavailable"
                : "Artemis game audio · stream starting"
            : session.AudioError ?? (session.Listening
                ? session.Paired ? "Standalone listening enabled · volume on phone" : "Standalone listening enabled · waiting for phone"
                : view.AudioRequested ? "Select a physical Windows playback device" : "Standalone listening off · optional");
        foreach (var label in new[]{ConnectionHeadline,ConnectionDetails,OperatingStatus,OperatingDetails,PhysicalName,
                     PhysicalStatus,VirtualStatus,CaptureStatus,HapticStatus,CompanionStatus,AudioStatus})
            label.Text=UiLocale.Display(label.Text??"");
    }

    private void ResizeReadiness(object? sender, SizeChangedEventArgs args)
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
            if (server is not null)
            {
                await server.DisposeAsync();
                if (server.Observations is { Blocks: > 0 } evidence) LastSession = evidence;
            }
        }
        catch (Exception error) { _startupError = error.Message; }
        finally { if (server is not null) _previousDiagnostics = server.SessionDiagnostics(); }
    }

    internal bool NativeHapticsObserved => _server?.NativePriority == true;

    internal string CurrentProcessingStatus()
    {
        var server=_server;
        if(server==null)return "No active haptic session";
        long now=Environment.TickCount64;
        return PlaybackPathPresentation.Describe(server.IsPaired,server.NativePriority,server.DiagnosticCues?.IsActive==true,
            server.PlaybackTelemetry.RecentPath(now),server.PrimaryEffectsConfigured,server.PrimaryEffectsLive,
            server.PlaybackTelemetry.StereoRecent(now),server.SpatialSettings!=null,server.HapticCaptureActive,server.PrimaryEffectsPartial,server.PrimaryEffectsObservationOnly);
    }


    internal string HomeStatus(WirelessTestStatus session)
    {
        if (_startupError is not null) return _startupError;
        if (_server?.Status == "Error") return _server.Error ?? "Open Wireless to check the connection.";
        if (!session.Running) return "Wireless paused · No game or profile required";
        if (!session.Paired) return "Waiting for phone · Open Play → Connect on phone";
        if (session.AudioError != null && !session.Primary) return session.AudioError;
        var controller = _server?.ControllerMetadata;
        if (!session.ExternalInput && !(controller?.InputReady ?? session.Physical)) return "Phone connected · Check controller and USB permission";
        if (!session.VirtualReady && !session.ExternalReady) return "Phone connected · Waiting for input route";
        return "Phone connected · Controller ready";
    }

    internal WirelessTestStatus TestStatus()
    {
        var server = _server;
        var peaks = server?.HapticPeaks ?? default;
        return new(server is not null, server?.IsPaired == true, _mode == WirelessMode.Standalone && (server is not null || _bridge is not null), _bridge?.IsConnected == true,
            _mobileController, _endpointCue != null || _cues?.IsActive == true, peaks.Left, peaks.Right,
            server?.ListeningEndpoint is not null && server.ListeningError is null, server?.ListeningError,_primaryMode,_externalReady,_externalInput);
    }

    private CancellationTokenSource? _endpointCue;
    internal string? TestMessage { get; private set; }
    internal string? EndpointIssue => _server?.HapticCaptureActive == true ? null :
        _server?.Error ?? "Waiting for the virtual DualSense audio endpoint and WASAPI capture.";

    internal async void PlayCue(WirelessDiagnosticCue cue, bool direct = false)
    {
        var server = _server;
        var status = TestStatus();
        if (server is null || !status.CanPlayWirelessTests || status.Generating) return;
        TestMessage = null;
        if (direct || status.Primary) { _cues?.Play(cue); TestMessage=status.Primary?"Direct phone test cue (no virtual DualSense endpoint)":null; return; }
        // Invalidate a queued direct request even before its worker marks it active.
        _cues?.Stop();
        if (_cues?.IsActive == true) return;
        using var stop = _endpointCue = new CancellationTokenSource();
        try
        {
            var frames = await server.PlayEndpointCueAsync(cue, stop.Token);
            TestMessage = $"{frames} frames written to DualSense · check PCM meters and grips";
        }
        catch (OperationCanceledException) { TestMessage = "Endpoint test stopped"; }
        catch (Exception error) { TestMessage = $"Endpoint test unavailable · {error.Message}"; }
        finally
        {
            if (_server != server) TestMessage = null;
            _endpointCue = null;
        }
    }

    internal string? ActiveMobileRenderer=>_server?.ControllerMetadata?.Renderer;
    internal async Task<int> PlaySpatialLabAsync(short[] samples,CancellationToken token,Action<int>? queuedFrames=null)
    {
        var server=_server;
        var status=TestStatus();
        if(server==null || !status.CanPlayWirelessTests || status.Generating || !server.HapticCaptureActive)
            throw new InvalidOperationException("Pair a phone with the ready virtual DualSense endpoint and stop other tests first.");
        _cues?.Stop();
        if(_cues?.IsActive==true)throw new InvalidOperationException("Wait for the previous test to stop.");
        using var stop=_endpointCue=CancellationTokenSource.CreateLinkedTokenSource(token);
        try{return await server.PlayEndpointSpatialAsync(samples,stop.Token,queuedFrames);}
        finally{_endpointCue=null;}
    }

    internal void StopTest()
    {
        _endpointCue?.Cancel();
        _cues?.Stop();
    }

    internal Task<int> PlayAudioTestAsync(CancellationToken stop)
    {
        if (TestStatus().CanPlayWirelessTests && _server is { ListeningEndpoint: { } endpoint, ListeningError: null })
            return WasapiTestSignal.PlayAsync(endpoint.Id, false, stop);
        return Task.FromResult(0);
    }
}
