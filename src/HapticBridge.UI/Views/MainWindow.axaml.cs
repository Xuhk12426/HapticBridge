using System.IO;
using System.Security.Cryptography;
using HapticBridge.Integrations.Apollo;
using HapticBridge.Audio.Wasapi;
using HapticBridge.UI.ViewModels;

namespace HapticBridge.UI.Views;

public partial class MainWindow : Window
{
    internal Task PageTransition { get; private set; } = Task.CompletedTask;

    // Keep focus and layout untouched during navigation. Respect the Windows
    // animation preference; headless and reduced-motion sessions switch instantly.
    internal static bool AllowEntranceAnimation() =>
        OperatingSystem.IsWindows() && WindowsMenuAnimationsEnabled();
    // Prevent JIT resolution of WinForms when the headless Linux UI fixture
    // invokes the guarded helper using its core-only runtime.
    [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]
    private static bool WindowsMenuAnimationsEnabled() =>
        System.Windows.Forms.SystemInformation.IsMenuAnimationEnabled;
    internal static async Task AnimateEntrance(Control content, CancellationToken token)
    {
        if (!AllowEntranceAnimation()) return;
        var enter = new Avalonia.Animation.Animation
        {
            Duration = TimeSpan.FromMilliseconds(140),
            Easing = new Avalonia.Animation.Easings.CubicEaseOut(),
            Children =
            {
                new Avalonia.Animation.KeyFrame
                {
                    Cue = new Avalonia.Animation.Cue(0),
                    Setters = { new Avalonia.Styling.Setter(OpacityProperty, .85d) }
                },
                new Avalonia.Animation.KeyFrame
                {
                    Cue = new Avalonia.Animation.Cue(1),
                    Setters = { new Avalonia.Styling.Setter(OpacityProperty, 1d) }
                }
            }
        };
        try { await enter.RunAsync(content, token); }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
    }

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
        LatencyStop.IsVisible = selected != 0;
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

    internal async Task ShutdownWirelessAsync()
    {
        gamesStop.Cancel();
#if HB_EXPERIMENTAL_NEXT_LAUNCH_HOST
        await nextLaunch.DisposeAsync();
#endif
        await switchLock.WaitAsync();
        try
        {
            await WirelessPanel.ShutdownAsync();
            await EndSpatial();
        }
        finally { switchLock.Release(); }
        try { await playGate.Barrier(); } catch (Exception) when (!HapticBridge.Core.Spatial.LocalWorker.Alive) { }
        playGate.Dispose();
    }

    private void OpenSettings(object? sender, RoutedEventArgs args)
    {
        if (Application.Current is App app)
            new AppearanceWindow(app.Appearance) { DataContext = DataContext }.ShowDialog(this);
    }

    internal string SessionReport() => WirelessPanel.SessionReport();

    public MainWindow(DashboardViewModel viewModel) : this(viewModel, null) { }

    internal MainWindow(DashboardViewModel viewModel,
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
            if (!AllowEntranceAnimation()) { PageTransition=Task.CompletedTask; return; }
            transition = new CancellationTokenSource();
            PageTransition = AnimateEntrance(PageBody, transition.Token);
        }
        foreach (var option in new[] { PadChoice, PlaybackChoice, TimingChoice })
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
        ControllerTester.ShowWireless = () => viewModel.ShowWirelessCommand.Execute(null);
        WirelessPanel.ShowTesting = () =>
        {
            PadChoice.IsChecked = true;
            viewModel.ShowTestingCommand.Execute(null);
        };
        if (apolloHost is not null) WirelessPanel.ReadLocalApolloIdentity = token =>
            apolloHost.ReadLocalIdentityAsync(token, WirelessPanel.RecordApolloStage);
        WirelessPanel.HasActiveTest = () => viewModel.HasActiveControllerTest;
        var ownership = new ControllerModeOwnership();
        WirelessPanel.Ownership = ownership;
        viewModel.PcSetup.ReserveVerification = () => SetupVerificationReservation.Acquire(playGate, ownership,
            () => viewModel.HasActiveControllerTest || WirelessPanel.RemoteActive || activeGameCount != 0 ||
                localOutput is { IsCompleted: false });
        WirelessPanel.BeforeStreaming=playGate.RequireLaunchReady;
        WirelessPanel.ControllerStateChanged = state => viewModel.ControllerSession?.ObserveWireless(state);
        WirelessPanel.ControllerOwnershipChanged = viewModel.SetWirelessOwnership;
        if (apolloHost is not null) WirelessPanel.DirectNetwork = async token =>
        {
            if (viewModel.ApolloSettings?.PreferPcHotspot != true) return null;
            await viewModel.ApolloSettings.WaitForPreferredStartAsync().WaitAsync(token);
            if (viewModel.ApolloSettings?.PreferPcHotspot != true) return null;
            var offer = await apolloHost.PrepareDirectAsync(token);
            return viewModel.ApolloSettings?.PreferPcHotspot == true ? offer : null;
        };
        if (apolloHost is not null) Loaded += (_, _) =>
        {
            _ = viewModel.ApolloSettings?.StartPreferredNetworkAsync();
            WirelessPanel.StartListener();
        };
        if (apolloHost is not null) Loaded += (_, _) => StartLibrary();

        DataContext = viewModel;
        LibraryPage.Content = CreateGameLibrary();
        void SyncAudio() => AudioOutput.IsVisible =
            (viewModel.IsTesting && PlaybackChoice.IsChecked == true);
        PlaybackChoice.IsCheckedChanged += (_, _) => SyncAudio();
        SyncAudio();
        viewModel.PropertyChanged += OnPageChanged;
        Closed += (_, _) => viewModel.PropertyChanged -= OnPageChanged;

        if (viewModel.ApolloSettings is { } apollo)
        {
            ApolloAdminClient? pairing = null;
            ApolloHostStatus? current = null;
            void UpdatePairing(object? sender, System.ComponentModel.PropertyChangedEventArgs args)
            {
                if (args.PropertyName != nameof(apollo.ReadyHost) && args.PropertyName != nameof(viewModel.IsApollo)) return;
                CompanionClient.Text = WirelessPanel.CompanionName is { } name
                    ? $"HapticBridge connected · {name}" : "No phone connected to HapticBridge";
                var host = viewModel.IsApollo ? apollo.ReadyHost : null;
                if (current != null && host != null && current.WebUi == host.WebUi &&
                    current.CertificatePath == host.CertificatePath &&
                    current.TrustedInstalledExecutable == host.TrustedInstalledExecutable) return;
                pairing?.Dispose();
                pairing = null;
                current = null;
                InlineAccount.Content = null;
                InlinePairing.Content = null;
                if (host == null) return;
                try
                {
                    pairing = new ApolloAdminClient(host);
                    var management = new ApolloManagementWindow(pairing, host, ApolloManagementPage.Devices,
                        apollo.WaitForHostStopAsync);
                    InlineAccount.Content = management.DetachAccount();
                    InlinePairing.Content = management;
                    current = host;
                }
                catch (Exception error) when (error is IOException or UnauthorizedAccessException or CryptographicException or ArgumentException)
                {
                    InlinePairing.Content = new TextBlock { Text = "Check the Apollo certificate and refresh." };
                }
            }
            apollo.PropertyChanged += UpdatePairing;
            viewModel.PropertyChanged += UpdatePairing;
            Closed += (_, _) =>
            {
                apollo.PropertyChanged -= UpdatePairing;
                viewModel.PropertyChanged -= UpdatePairing;
                pairing?.Dispose();
            };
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
            var panel = new ApolloManagementWindow(localSession, host, page, async () =>
            {
                if (!await viewModel.ApolloSettings!.WaitForHostStopAsync()) return false;
                return true;
            });
            var dialog = new Window
            {
                Title = "Apollo", Width = 590, Height = 650, MinWidth = 460, MinHeight = 430,
                WindowStartupLocation = WindowStartupLocation.CenterOwner,
                Content = panel, Padding = new Thickness(18), Background = (Brush)this.FindResource("BgBrush")!
            };
            dialog.Closing += (_, args) => args.Cancel = panel.Busy;
            await dialog.ShowDialog(this);
        }
    }
}
