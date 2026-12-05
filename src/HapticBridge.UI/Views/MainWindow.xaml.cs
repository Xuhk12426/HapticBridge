using System.IO;
using System.Security.Cryptography;
using System.Windows;
using HapticBridge.Integrations.Apollo;
using HapticBridge.UI.ViewModels;

namespace HapticBridge.UI.Views;

public partial class MainWindow : Window
{
    private bool _audioHostBusy;
    private bool _closingControllerMonitoring;
    private ControllerModeOwnership.Lease? _externalLegacyLease;
    private void StartLatency(object sender, RoutedEventArgs args)
    {
        WirelessPanel.Latency.Selected = (MeasureInputLatency.IsChecked == true ? 1 : 0) |
            (MeasureHapticLatency.IsChecked == true ? 2 : 0);
        RefreshLatency();
    }

    private void StopLatency(object sender, RoutedEventArgs args)
    {
        WirelessPanel.Latency.Selected = 0;
        RefreshLatency();
    }

    private void ResetLatency(object sender, RoutedEventArgs args)
    {
        WirelessPanel.Latency.Reset();
        RefreshLatency();
    }

    private void PlayLatencyCue(object sender, RoutedEventArgs args)
    {
        if (!WirelessPanel.TestStatus().CanPlayWirelessTests)
        {
            HapticLatencyHeadline.Text = "Connect Mobile to a Standalone or Haptic Testing Only session first.";
            return;
        }
        WirelessPanel.PlayCue(HapticBridge.Audio.Wasapi.WirelessDiagnosticCue.Pulse);
    }

    private void ExportLatency(object sender, RoutedEventArgs args)
    {
        var dialog = new Microsoft.Win32.SaveFileDialog
        {
            FileName = $"hapticbridge-latency-{DateTime.Now:yyyyMMdd-HHmmss}.txt",
            Filter = "Text files (*.txt)|*.txt"
        };
        if (dialog.ShowDialog(this) != true) return;
        try { File.WriteAllText(dialog.FileName, WirelessPanel.Latency.Summary(export: true)); }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            NoticeWindow.Inform(this, "Latency export failed", error.Message);
        }
    }

    private void RefreshLatency()
    {
        var latency = WirelessPanel.Latency;
        LatencyCue.IsEnabled = WirelessPanel.TestStatus().CanPlayWirelessTests;
        InputLatencyHeadline.Text = latency.Headline(haptic: false);
        HapticLatencyHeadline.Text = latency.Headline(haptic: true);
        if (LatencyStages.IsExpanded) LatencyBreakdown.Text = latency.StageBreakdown();
        if (LatencyAdvanced.IsExpanded) LatencyResults.Text = latency.Summary();
    }

    internal Task ShutdownWirelessAsync()
    {
        _closingControllerMonitoring = true;
        _externalLegacyLease?.Dispose();
        _externalLegacyLease = null;
        return WirelessPanel.ShutdownAsync();
    }

    private void OpenSettings(object sender, RoutedEventArgs args)
    {
        if (Application.Current is App app)
            new AppearanceWindow(app.Appearance) { Owner = this }.ShowDialog();
    }

    public MainWindow(DashboardViewModel viewModel) : this(viewModel, null) { }

    internal MainWindow(DashboardViewModel viewModel, Func<Task<LegacyConnection>>? detectLegacy)
    {
        InitializeComponent();
        ControllerTester.WirelessPanel = WirelessPanel;
        var latencyTimer = new System.Windows.Threading.DispatcherTimer { Interval = TimeSpan.FromSeconds(1) };
        latencyTimer.Tick += (_, _) => { if (viewModel.IsTesting) RefreshLatency(); };
        latencyTimer.Start();
        Closed += (_, _) => latencyTimer.Stop();
        ControllerTester.HasLocalController = () => viewModel.ControllerSession?.IsRunning == true;
        ControllerTester.ShowWireless = () => viewModel.ShowWirelessCommand.Execute(null);
        WirelessPanel.ShowTesting = () => viewModel.ShowTestingCommand.Execute(null);
        WirelessPanel.HasLegacySession = () => viewModel.ControllerSession?.IsRunning == true ||
            viewModel.ApolloSettings?.HasHostMutation == true || viewModel.HasLegacyMaintenance || _audioHostBusy ||
            OwnedWindows.Cast<Window>().Any(window => window is SetupRepairWindow or PrerequisitesWindow or ApolloManagementWindow);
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
                var timer = new System.Windows.Threading.DispatcherTimer { Interval = TimeSpan.FromSeconds(2) };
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
        Loaded += (_, _) => WirelessPanel.StartListener();

        DataContext = viewModel;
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
            if (args.PropertyName is nameof(viewModel.IsWireless) or nameof(viewModel.IsTesting) or
                nameof(viewModel.IsApollo) or nameof(viewModel.IsNative) or nameof(viewModel.IsExternalTools))
                DashboardScroll.ScrollToTop();
        }

        void OpenManagement(ApolloHostStatus host, ApolloManagementPage page)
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
            new ApolloManagementWindow(localSession, host, page, async () =>
            {
                if (!await viewModel.ApolloSettings!.WaitForHostStopAsync()) return false;
                if (viewModel.ControllerSession is { IsRunning: true } controller) await controller.StopAsync();
                return true;
            }) { Owner = this }.ShowDialog();
        }
    }


    private void RefreshAudioHostButtons()
    {
        bool imported = ApolloAudioTestHost.IsImported;
        ImportAudioHostButton.IsEnabled = !imported;
        StartAudioHostButton.IsEnabled = imported;
    }

    private async void ImportAudioHost_Click(object sender, RoutedEventArgs args)
    {
        var dialog = new Microsoft.Win32.OpenFileDialog
        {
            Title = "Select the Controller + Audio test host ZIP",
            Filter = "ZIP archives (*.zip)|*.zip"
        };
        if (dialog.ShowDialog(this) != true) return;
        await RunAudioHostActionAsync("Verifying and importing the test host…",
            () => ApolloAudioTestHost.Import(dialog.FileName),
            "Test host imported. Stop your regular Apollo host before starting this copy.");
    }

    private async void StartAudioHost_Click(object sender, RoutedEventArgs args)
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
