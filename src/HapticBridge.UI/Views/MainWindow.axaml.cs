using System.IO;
using System.Security.Cryptography;
using HapticBridge.Integrations.Apollo;
using HapticBridge.Audio.Wasapi;
using HapticBridge.UI.ViewModels;

namespace HapticBridge.UI.Views;

public partial class MainWindow : Window
{
    internal Task PageTransition { get; private set; } = Task.CompletedTask;
    private bool _audioHostBusy;
    private bool _closingControllerMonitoring;
    private ControllerModeOwnership.Lease? _externalLegacyLease;
    private WirelessLatency? _overviewSource;
    private long _overviewGeneration = -1;
    private WirelessLatency.OverviewReading? _stoppedInput, _stoppedHaptic;

    private void StartLatency(object? sender, RoutedEventArgs args)
    {
        var latency = WirelessPanel.Latency;
        latency.Selected = (latency.CanMeasureInput && MeasureInputLatency.IsChecked == true ? 1 : 0) |
            (latency.MeasurementAvailable && MeasureHapticLatency.IsChecked == true ? 2 : 0);
        RefreshLatency();
    }

    private void ChangeLatencySelection(object? sender, RoutedEventArgs args)
    {
        if (WirelessPanel.Latency.Selected != 0) StartLatency(sender, args);
        else RefreshLatency();
    }

    private void RefreshLatencyDetails(object? sender, RoutedEventArgs args) => RefreshLatency();

    private void ResizeConnectionSteps(object? sender, SizeChangedEventArgs args)
    {
        var narrow = args.NewSize.Width < 720;
        Grid.SetColumnSpan(NetworkStep, narrow ? 2 : 1);
        Grid.SetColumnSpan(PairingStep, narrow ? 2 : 1);
        Grid.SetColumn(PairingStep, narrow ? 0 : 1);
        Grid.SetRow(PairingStep, narrow ? 1 : 0);
    }

    private void ResizeLatencySummary(object? sender, SizeChangedEventArgs args) =>
        LatencySummaryGrid.Columns = args.NewSize.Width >= 560 ? 2 : 1;

    private void StopLatency(object? sender, RoutedEventArgs args)
    {
        var latency = WirelessPanel.Latency;
        SyncOverviewWindow(latency);
        _stoppedInput = LastRecorded(latency, haptic: false);
        _stoppedHaptic = LastRecorded(latency, haptic: true);
        latency.Selected = 0;
        RefreshLatency();
    }

    private void ResetLatency(object? sender, RoutedEventArgs args)
    {
        WirelessPanel.Latency.Reset();
        RefreshLatency();
    }

    private void PlayLatencyCue(object? sender, RoutedEventArgs args)
    {
        if (!WirelessPanel.TestStatus().CanPlayWirelessTests)
        {
            HapticLatencyHeadline.Text = "Connect Mobile to a Standalone or Haptic Testing Only session first.";
            return;
        }
        WirelessPanel.PlayCue(HapticBridge.Audio.Wasapi.WirelessDiagnosticCue.Pulse);
    }

    private void ExportLatency(object? sender, RoutedEventArgs args)
    {
        var dialog = new System.Windows.Forms.SaveFileDialog
        {
            FileName = $"hapticbridge-latency-{DateTime.Now:yyyyMMdd-HHmmss}.txt",
            Filter = "Text files (*.txt)|*.txt"
        };
        if (dialog.ShowDialog() != System.Windows.Forms.DialogResult.OK) return;
        try { File.WriteAllText(dialog.FileName, WirelessPanel.Latency.Summary(export: true)); }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            NoticeWindow.Inform(this, "Latency export failed", error.Message);
        }
    }

    private void SyncOverviewWindow(WirelessLatency latency)
    {
        long generation = latency.DisplayWindow;
        if (_overviewSource == latency && _overviewGeneration == generation && latency.MeasurementAvailable) return;
        _overviewSource = latency;
        _overviewGeneration = generation;
        _stoppedInput = _stoppedHaptic = null;
    }

    private static WirelessLatency.OverviewReading? LastRecorded(WirelessLatency latency, bool haptic)
    {
        if (!latency.IsMeasuring(haptic ? WirelessLatency.Haptic : WirelessLatency.Input)) return null;
        var result = latency.Overview(haptic, stoppedWindow: true);
        return result.Boundary.Length == 0 ? null : result;
    }

    private void RefreshLatency()
    {
        var latency = WirelessPanel.Latency;
        int selected = latency.Selected;
        MeasureInputLatency.IsEnabled = latency.CanMeasureInput;
        MeasureHapticLatency.IsEnabled = latency.MeasurementAvailable;
        LatencyStart.IsEnabled = selected == 0 && (
            latency.CanMeasureInput && MeasureInputLatency.IsChecked == true ||
            latency.MeasurementAvailable && MeasureHapticLatency.IsChecked == true);
        LatencyStop.IsEnabled = selected != 0;
        LatencyMeasurementState.Text = latency.MeasurementState;
        LatencyCue.IsEnabled = WirelessPanel.TestStatus().CanPlayWirelessTests;
        SyncOverviewWindow(latency);
        bool stopped = selected == 0 && !latency.IsMeasuring(WirelessLatency.Input) && !latency.IsMeasuring(WirelessLatency.Haptic);
        if (stopped && (_stoppedInput is not null || _stoppedHaptic is not null))
            LatencyMeasurementState.Text = "Measurement stopped · Last recorded results";
        var input = stopped && _stoppedInput is not null ? _stoppedInput : latency.Overview(haptic: false);
        var haptic = stopped && _stoppedHaptic is not null ? _stoppedHaptic : latency.Overview(haptic: true);
        double peak = Math.Max(input.P95Ms, haptic.P95Ms);
        double scale = Math.Max(20, Math.Ceiling(peak / 20) * 20);
        ScaleLabel.Text = peak > 0 ? $"0–{scale:0} ms   ·   Solid shows median, tint extends to P95" : "";
        InputMeter.IsVisible = input.P95Ms > 0 ? true : false;
        HapticMeter.IsVisible = haptic.P95Ms > 0 ? true : false;
        ((ScaleTransform)InputMedian.RenderTransform!).ScaleX = input.MedianMs / scale;
        ((ScaleTransform)InputTail.RenderTransform!).ScaleX = input.P95Ms / scale;
        ((ScaleTransform)HapticMedian.RenderTransform!).ScaleX = haptic.MedianMs / scale;
        ((ScaleTransform)HapticTail.RenderTransform!).ScaleX = haptic.P95Ms / scale;
        InputLatencyHeadline.Text = input.Value;
        InputLatencyDetails.Text = input.Statistics;
        InputLatencyBoundary.Text = input.Boundary;
        HapticLatencyHeadline.Text = haptic.Value;
        HapticLatencyDetails.Text = haptic.Statistics;
        HapticLatencyBoundary.Text = haptic.Boundary;
        LatencyScope.Text = stopped && (_stoppedInput is not null || _stoppedHaptic is not null)
            ? "Last recorded five-second window for each measurement."
            : "Overview uses the last 5 seconds of retained samples.";
        if (LatencyStages.IsExpanded) LatencyBreakdown.ItemsSource = latency.StageBreakdown();
        if (LatencyAdvanced.IsExpanded)
        {
            LatencyTechnical.ItemsSource = latency.AdvancedTiming();
            string text = latency.Summary();
            const string timing = "Timing statistics and uncertainty";
            int boundary = text.IndexOf(timing, StringComparison.Ordinal);
            LatencyResults.Text = boundary < 0 ? text : text[..boundary].TrimEnd();
        }
    }

    internal Task ShutdownWirelessAsync()
    {
        _closingControllerMonitoring = true;
        _externalLegacyLease?.Dispose();
        _externalLegacyLease = null;
        return WirelessPanel.ShutdownAsync();
    }

    private void OpenSettings(object? sender, RoutedEventArgs args)
    {
        if (Application.Current is App app)
            new AppearanceWindow(app.Appearance) { DataContext = DataContext }.ShowDialog(this);
    }

    public MainWindow(DashboardViewModel viewModel) : this(viewModel, null, null) { }

    internal MainWindow(DashboardViewModel viewModel, Func<Task<LegacyConnection>>? detectLegacy)
        : this(viewModel, detectLegacy, null) { }

    internal MainWindow(DashboardViewModel viewModel, Func<Task<LegacyConnection>>? detectLegacy,
        ApolloHostClient? apolloHost)
    {
        InitializeComponent();
        SizeChanged += (_, e) => Rail.Classes.Set("compact", e.NewSize.Width < 880);
        var offsets = new Dictionary<string, Vector>();
        var previous = viewModel.PageTitle;
        CancellationTokenSource? transition = null;
        Closed += (_, _) =>
        {
            transition?.Cancel();
            transition?.Dispose();
        };
        void Reveal()
        {
            transition?.Cancel();
            transition?.Dispose();
            transition = null;
            if (!System.Windows.Forms.SystemInformation.IsMenuAnimationEnabled) return;
            transition = new CancellationTokenSource();
            var enter = new Avalonia.Animation.Animation
            {
                Duration = TimeSpan.FromMilliseconds(160),
                Easing = new Avalonia.Animation.Easings.CubicEaseOut(),
                Children =
                {
                    new Avalonia.Animation.KeyFrame
                    {
                        Cue = new Avalonia.Animation.Cue(0),
                        Setters = { new Avalonia.Styling.Setter(OpacityProperty, 0.68),
                            new Avalonia.Styling.Setter(TranslateTransform.YProperty, 9d) }
                    },
                    new Avalonia.Animation.KeyFrame
                    {
                        Cue = new Avalonia.Animation.Cue(1),
                        Setters = { new Avalonia.Styling.Setter(OpacityProperty, 1d),
                            new Avalonia.Styling.Setter(TranslateTransform.YProperty, 0d) }
                    }
                }
            };
            PageTransition = enter.RunAsync(PageBody, transition.Token);
        }
        foreach (var option in new[] { PadChoice, PlaybackChoice, TimingChoice, PhoneDisplay, PcDisplay })
            option.IsCheckedChanged += (_, _) =>
            {
                if (option.IsChecked == true) Reveal();
            };

        ControllerTester.WirelessPanel = WirelessPanel;
        var latencyTimer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(1) };
        latencyTimer.Tick += (_, _) => RefreshLatency();
        void SyncLatencyView()
        {
            bool visible = IsVisible && WindowState != WindowState.Minimized &&
                viewModel.IsTesting && TimingChoice.IsChecked == true;
            latencyTimer.IsEnabled = visible;
            if (visible) RefreshLatency();
        }
        TimingChoice.IsCheckedChanged += (_, _) => SyncLatencyView();
        PropertyChanged += (_, e) =>
        {
            if (e.Property == IsVisibleProperty || e.Property == WindowStateProperty) SyncLatencyView();
        };
        Closed += (_, _) => latencyTimer.Stop();
        ControllerTester.HasLocalController = () => viewModel.ControllerSession?.IsRunning == true;
        ControllerTester.ShowWireless = () => viewModel.ShowWirelessCommand.Execute(null);
        WirelessPanel.ShowTesting = () =>
        {
            PadChoice.IsChecked = true;
            viewModel.ShowTestingCommand.Execute(null);
        };
        if (apolloHost is not null) WirelessPanel.ReadLocalApolloIdentity = apolloHost.ReadLocalIdentityAsync;
        WirelessPanel.HasLegacySession = () => viewModel.ControllerSession?.IsRunning == true ||
            viewModel.ApolloSettings?.HasHostMutation == true || viewModel.HasLegacyMaintenance || _audioHostBusy ||
            ((IClassicDesktopStyleApplicationLifetime)Application.Current!.ApplicationLifetime!).Windows.Any(window => window is SetupRepairWindow or PrerequisitesWindow or ApolloManagementWindow);
        var ownership = new ControllerModeOwnership();
        WirelessPanel.Ownership = ownership;
        WirelessPanel.ControllerOwnershipChanged = viewModel.SetWirelessOwnership;
        if (viewModel.ControllerSession is { } legacy)
        {
            legacy.Ownership = ownership;
            legacy.BlockStart = () => ownership.Mode != ControllerMode.Idle || viewModel.WirelessOwnsController;
            WirelessPanel.LegacyStatus = () => (legacy.HasInput || _externalLegacyLease is not null,
                _externalLegacyLease is not null);
            if (detectLegacy is not null)
            {
                var timer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(2) };
                bool probing = false, handled = false;
                timer.Tick += async (_, _) =>
                {
                    if (probing || _closingControllerMonitoring || ownership.Mode == ControllerMode.NativeDualSense) return;
                    probing = true;
                    try
                    {
                        LegacyConnection source = await detectLegacy();
                        if (_closingControllerMonitoring || ownership.Mode == ControllerMode.NativeDualSense) return;
                        if (source != LegacyConnection.External)
                        {
                            _externalLegacyLease?.Dispose();
                            _externalLegacyLease = null;
                        }
                        if (source == LegacyConnection.None) handled = false;
                        else if (source == LegacyConnection.External && _externalLegacyLease is null)
                            _externalLegacyLease = ownership.TryAcquire(ControllerMode.LegacyCortex);
                        else if (source == LegacyConnection.ApolloGamepad && !handled && !legacy.IsRunning &&
                                 ownership.Mode == ControllerMode.Idle && WirelessPanel.HasLegacySession?.Invoke() != true)
                        {
                            handled = true;
                            _ = legacy.StartAsync(automatic: true);
                        }
                    }
                    catch (Exception error) when (error is IOException or InvalidOperationException or UnauthorizedAccessException)
                    {
                        System.Diagnostics.Trace.TraceWarning("Legacy controller observation failed: {0}", error.Message);
                    }
                    finally { probing = false; }
                };
                Loaded += (_, _) => timer.Start();
                Closed += (_, _) => timer.Stop();
            }
        }
        if (detectLegacy is not null) Loaded += (_, _) => WirelessPanel.StartListener();

        DataContext = viewModel;
        void SyncAudio() => AudioOutput.IsVisible = viewModel.IsNative || viewModel.IsExternalTools ||
            (viewModel.IsTesting && PlaybackChoice.IsChecked == true);
        PlaybackChoice.IsCheckedChanged += (_, _) => SyncAudio();
        SyncAudio();
        viewModel.PropertyChanged += OnPageChanged;
        Closed += (_, _) => viewModel.PropertyChanged -= OnPageChanged;
        RefreshAudioHostButtons();
        if (viewModel.ApolloSettings is { } apollo)
        {
            apollo.ManagementRequested += OpenManagement;
            Closed += (_, _) => apollo.ManagementRequested -= OpenManagement;
        }

        void OnPageChanged(object? sender, System.ComponentModel.PropertyChangedEventArgs args)
        {
            if (args.PropertyName == nameof(viewModel.IsTesting))
            {
                SyncLatencyView();
                Dispatcher.UIThread.Post(ControllerTester.SyncVisibility);
            }
            if (args.PropertyName == nameof(viewModel.PageTitle))
            {
                offsets[previous] = DashboardScroll.Offset;
                previous = viewModel.PageTitle;
                SyncAudio();
                var target = offsets.GetValueOrDefault(previous);
                DashboardScroll.Offset = default;
                if (target != default)
                {
                    var destination = previous;
                    Dispatcher.UIThread.Post(() =>
                    {
                        if (destination == previous) DashboardScroll.Offset = target;
                    }, DispatcherPriority.Loaded);
                }
                Reveal();
            }
        }

        async void OpenManagement(ApolloHostStatus host, ApolloManagementPage page)
        {
            if (host.CertificatePath is null && host.TrustedInstalledExecutable is null)
            {
                NoticeWindow.Inform(this, "Apollo certificate unavailable",
                    "Check the Apollo host configuration or open Apollo web UI.");
                return;
            }

            ApolloAdminClient session;
            try
            {
                session = new ApolloAdminClient(host);
            }
            catch (Exception exception) when (exception is IOException or UnauthorizedAccessException or CryptographicException or ArgumentException)
            {
                NoticeWindow.Inform(this, "Could not read the Apollo certificate",
                    "Check the Apollo host configuration, then try again.");
                return;
            }

            using var localSession = session;
            await new ApolloManagementWindow(localSession, host, page, async () =>
            {
                if (!await viewModel.ApolloSettings!.WaitForHostStopAsync()) return false;
                if (viewModel.ControllerSession is { IsRunning: true } controller) await controller.StopAsync();
                return true;
            }).ShowDialog(this);
        }
    }


    private void RefreshAudioHostButtons()
    {
        bool imported = ApolloAudioTestHost.IsImported;
        ImportAudioHostButton.IsEnabled = !imported;
        StartAudioHostButton.IsEnabled = imported;
    }

    private async void ImportAudioHost_Click(object? sender, RoutedEventArgs args)
    {
        var dialog = new System.Windows.Forms.OpenFileDialog
        {
            Title = "Select the Controller + Audio test host ZIP",
            Filter = "ZIP archives (*.zip)|*.zip"
        };
        if (dialog.ShowDialog() != System.Windows.Forms.DialogResult.OK) return;
        await RunAudioHostActionAsync("Verifying and importing the test host…",
            () => ApolloAudioTestHost.Import(dialog.FileName),
            "Test host imported. Stop your regular Apollo host before starting this copy.");
    }

    private async void StartAudioHost_Click(object? sender, RoutedEventArgs args)
    {
        await RunAudioHostActionAsync("Starting the test host…", ApolloAudioTestHost.Start,
            "Test host launched. When Apollo is online, select Configure Controller + Audio.");
        if (DataContext is DashboardViewModel { ApolloSettings: { } apollo }) await apollo.RefreshAsync();
    }

    private async Task RunAudioHostActionAsync(string progress, Action action, string success)
    {
        _audioHostBusy = true;
        ImportAudioHostButton.IsEnabled = StartAudioHostButton.IsEnabled = false;
        AudioHostNotice.Text = progress;
        try
        {
            await Task.Run(action);
            AudioHostNotice.Text = success;
        }
        catch (Exception exception) when (exception is IOException or InvalidDataException or UnauthorizedAccessException or
            InvalidOperationException or System.ComponentModel.Win32Exception)
        {
            AudioHostNotice.Text = exception.Message;
        }
        finally { _audioHostBusy = false; RefreshAudioHostButtons(); }
    }
}
