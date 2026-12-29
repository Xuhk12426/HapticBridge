using System.Diagnostics;
using System.IO;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Integrations.VIIPER;
using HapticBridge.UI.ViewModels;

namespace HapticBridge.UI.Views;

public partial class ControllerTestPanel : UserControl
{
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromMilliseconds(16) };
    private ControllerTestDisplayState? _state;
    private Action<DualSenseDiagnosticReport?>? _generated;
    private CancellationTokenSource? _hid;
    private CancellationTokenSource? _audio;
    private string? _audioError;
    private bool _drawingAvailable, _wirelessWasReady, _testActionsAvailable;
    internal DualSenseWirelessPanel? WirelessPanel { get; set; }
    internal Func<bool>? HasLocalController { get; set; }
    internal Action? ShowWireless { get; set; }

    public ControllerTestPanel()
    {
        InitializeComponent();
        _timer.Tick += (_, _) => RenderLive();
        Loaded += (_, _) => SetObserving(IsEffectivelyVisible);
        Unloaded += (_, _) => SetObserving(false);
        PropertyChanged += (_, e) => { if (e.Property == IsVisibleProperty) SyncVisibility(); };
        SizeChanged += (_, change) =>
        {
            if (!change.WidthChanged) return;
            bool compact = change.NewSize.Width < 610;
            VisualPanel.Height = compact ? 180 : 255;
            VisualPanel.ColumnDefinitions[1].Width = new GridLength(compact ? 165 : 212);
            Motion.Height = compact ? 130 : 175;
            MotionStatus.IsVisible = !compact;
        };
    }

    internal void SyncVisibility() => SetObserving(IsLoaded && IsEffectivelyVisible);

    private void SetObserving(bool observe)
    {
        if (observe && _state is null)
        {
            var state = _state = new ControllerTestDisplayState();
            _generated = value => state.Update(ControllerTestSource.Generated, value, Stopwatch.GetTimestamp());
            ViiperControllerTest.DiagnosticReport += _generated;
            var stop = _hid = new CancellationTokenSource();
            _ = WatchAsync(state, stop);
            _timer.Start();
            RenderLive();
        }
        else if (!observe && _state is not null)
        {
            _timer.Stop();
            ViiperControllerTest.DiagnosticReport -= _generated;
            _generated = null;
            // The watcher owns disposal. Clear our reference before asking
            // it to stop so a completed older watcher cannot clear a new one.
            var stop = _hid;
            _hid = null;
            stop?.Cancel();
            _audio?.Cancel();
            WirelessPanel?.StopTest();
            _state = null;
        }
    }

    private async Task WatchAsync(ControllerTestDisplayState state, CancellationTokenSource stop)
    {
        try
        {
            // Native HID enumeration is only available on Windows. Other
            // platforms (including headless UI verification) can still show
            // generated diagnostic reports and exercise navigation.
            if (!OperatingSystem.IsWindows()) return;
            await DualSenseHidMonitor.WatchAsync(value =>
                state.Update(ControllerTestSource.WindowsHid, value, Stopwatch.GetTimestamp()), stop.Token);
        }
        catch (OperationCanceledException) when (stop.IsCancellationRequested) { }
        catch (Exception error) when (error is DllNotFoundException or EntryPointNotFoundException or PlatformNotSupportedException)
        {
            // HID readback is optional; the rest of the diagnostic UI stays usable.
            state.Update(ControllerTestSource.WindowsHid, null, Stopwatch.GetTimestamp());
        }
        finally
        {
            // Await resumes on the UI context. Never retain a disposed source
            // if enumeration exits before the user navigates away.
            if (ReferenceEquals(_hid, stop)) _hid = null;
            stop.Dispose();
        }
    }

    private void RenderLive()
    {
        if (_state is not { } state) return;
        var status = WirelessPanel?.TestStatus() ?? default;

        RenderSample(state, status, Stopwatch.GetTimestamp());
        // Keep live reports at display rate. An empty monitor only needs to poll for a source.
        var interval = TimeSpan.FromMilliseconds(Drawing.Frame.Source == ControllerTestSource.None &&
            !status.Paired && HasLocalController?.Invoke() != true ? 150 : 16);
        if (_timer.Interval != interval) _timer.Interval = interval;
    }

    internal void RenderSample(ControllerTestDisplayState state, WirelessTestStatus status, long now)
    {
        StopCueButton.IsVisible = status.Generating;
        bool local = HasLocalController?.Invoke() == true;
        bool waitingForWirelessController = status.Independent && (status.Paired || status.VirtualReady) && !status.ControllerReady;
        if (!local && (waitingForWirelessController || (_wirelessWasReady && !status.ControllerReady))) state.Reset();
        _wirelessWasReady = status.ControllerReady;
        Drawing.Display(state, now);
        var frame = Drawing.Frame;
        bool available = frame.Source != ControllerTestSource.None;
        if (_drawingAvailable != available)
        {
            _drawingAvailable = available;
            Drawing.Opacity = available ? 1 : 0.79;
        }
        Motion.Display(frame.Report, available);
        Update(Source, frame.Source switch
        {
            ControllerTestSource.WindowsHid => "Source · Windows HID readback",
            ControllerTestSource.Generated => "Source · Report sent to VIIPER · HID readback unavailable",
            _ => status.Paired && status.Independent ? "Phone connected · waiting for controller input" : "Controller not connected"
        });
        Update(MotionStatus, available ? "Reported values · nominal units" : "Motion unavailable");
        string mobile = status.Paired ? "Mobile paired" : status.Running ? "Waiting for Mobile" : "Mobile disconnected";
        string controller = status.Independent ? status.Physical ? "Kishi detected" : "Kishi input unavailable" : "Kishi status unavailable";
        string virtualDs = status.VirtualReady || available ? "Virtual DualSense available" : "Virtual DualSense unavailable";
        Update(Connection, $"{mobile}  ·  {controller}  ·  {virtualDs}");
        if (_testActionsAvailable && !status.CanPlayWirelessTests)
        {
            WirelessPanel?.StopTest();
            _audio?.Cancel();
        }
        bool direct = CueRoute.SelectedIndex == 1;
        string? issue = direct ? null : WirelessPanel?.EndpointIssue;
        CueRoute.IsEnabled = !status.Generating;
        _testActionsAvailable = status.CanPlayWirelessTests;
        HapticActions.IsEnabled = status.Generating || (_testActionsAvailable && issue is null && _audio is null);
        LeftPeak.Value = status.LeftPeak;
        RightPeak.Value = status.RightPeak;
        Update(HapticStatus, status.Generating ? (direct ? "Direct wireless · generating PCM" : "DualSense playback · meters show PCM sent")
            : status.Paired && issue != null ? issue
            : !direct && status.Paired && WirelessPanel?.TestMessage is { } message ? message
            : status.CanPlayWirelessTests ? "Meters show PCM sent · Mobile playback unconfirmed"
            : status.Paired ? "Waiting for the controller to test haptics" : "Connect Mobile to test wireless haptics");
        AudioButton.IsEnabled = !status.Generating && status.CanPlayWirelessTests && status.Listening && _audio is null;
        Update(AudioStatus, _audioError ?? status.AudioError ??
            (status.Listening ? "Game audio enabled · volume on Mobile" : "Game audio off"));
    }

    private static void Update(TextBlock label, string text)
    {
        if (label.Text != text) label.Text = text;
    }

    private void OpenWireless(object? sender, RoutedEventArgs args) => ShowWireless?.Invoke();
    private void StopCue(object? sender, RoutedEventArgs args)
    {
        _audio?.Cancel();
        WirelessPanel?.StopTest();
    }

    private void PlayCue(object? sender, RoutedEventArgs args)
    {
        if (_audio is null && sender is Button { Tag: string value } &&
            Enum.TryParse<WirelessDiagnosticCue>(value, out var cue)) WirelessPanel?.PlayCue(cue, CueRoute.SelectedIndex == 1);
    }

    private async void PlayAudio(object? sender, RoutedEventArgs args)
    {
        if (_audio is not null || WirelessPanel is not { } wireless) return;
        using var stop = _audio = new CancellationTokenSource();
        _audioError = null;
        try { await wireless.PlayAudioTestAsync(stop.Token); }
        catch (OperationCanceledException) when (stop.IsCancellationRequested) { }
        catch (Exception error) when (error is IOException or InvalidOperationException or NotSupportedException or
            System.Runtime.InteropServices.COMException) { _audioError = error.Message; }
        finally { _audio = null; }
    }
}
