using HapticBridge.UI.Themes;
using Avalonia.Platform.Storage;
using HapticBridge.Core.Spatial;
using HapticBridge.Audio.Services;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Core.Models;

namespace HapticBridge.UI.Views;

public partial class MainWindow
{
    private async Task ShowLab(Window owner, SpatialProfile profile) =>
        await CreateSpatialLab(profile).ShowDialog(owner);

    internal Window CreateSpatialLab(SpatialProfile profile)
    {
        var window = new Window { Width = 680, Height = 840, MinWidth = 340, MinHeight = 320, Title = UiLocale.Text("Spatial Lab"), WindowStartupLocation = WindowStartupLocation.CenterOwner };
        var hz = new Slider { Minimum = 0, Maximum = 3, Value = Math.Log10(90d / 20), };
        double SourceHz() => Math.Round(20 * Math.Pow(10, hz.Value));
        var level = new Slider { Minimum = 0, Maximum = 50, Value = 15 };
        var sweep = new CheckBox { Content = "Sweep source frequency (20 Hz–20 kHz)" };
        var second = new CheckBox { Content = "Add simultaneous right source" };
        var renderer = new ComboBox { ItemsSource = new[] {$"Current profile · V{profile.Version}", "V2 coarse steering", "V2 fine steering", "Original V1 bass renderer"}, SelectedIndex = 0 };
        var output = new ComboBox { ItemsSource=new[]{"Preview only (digital PCM)","Local DualSense rear lanes","Paired phone · actual WASAPI/provider path"},
            SelectedIndex=0,HorizontalAlignment=HorizontalAlignment.Stretch };
        var status = new TextBlock { TextWrapping = TextWrapping.Wrap, Text = UiLocale.Text("Choose a source to preview the current renderer.") };
        var label = new TextBlock();
        var strengthLabel = new TextBlock();
        Avalonia.Automation.AutomationProperties.SetName(hz,"Source frequency, logarithmic");
        Avalonia.Automation.AutomationProperties.SetName(level,"Output strength percentage");
        void Sync()
        {
            label.Text = $"Moving source · {SourceHz():F0} Hz input";
            strengthLabel.Text = $"Output strength · {level.Value:F0}%";
        }
        hz.ValueChanged += (_, _) => Sync(); level.ValueChanged += (_, _) => Sync(); Sync();
        var motion = new Button { Content = UiLocale.Text("Run motion") };
        var wav = new Button { Content = UiLocale.Text("Load stereo WAV") };
        var cue = new Button { Content = UiLocale.Text("Replay cue") };
        var repeat = new Button { Content=UiLocale.Text("Repeat last input"), IsEnabled=false };
        var directPulse = new Button { Content = UiLocale.Text("Test carrier pulse") };
        var spatialPulse = new Button { Content = UiLocale.Text("Test spatial pulse") };
        var carrier = new ComboBox { ItemsSource = new[]{"45 Hz", "80 Hz", "120 Hz", "160 Hz", "200 Hz"},
            SelectedIndex = 2, HorizontalAlignment = HorizontalAlignment.Stretch };
        var grip = new ComboBox { ItemsSource = new[]{"Left", "Both", "Right"}.Select(UiLocale.Text).ToArray(),
            SelectedIndex = 1, HorizontalAlignment = HorizontalAlignment.Stretch };
        Avalonia.Automation.AutomationProperties.SetName(carrier, "Diagnostic carrier frequency");
        Avalonia.Automation.AutomationProperties.SetName(grip, "Diagnostic grip direction");
        bool lastDirect = false;
        var checkedRenderers = new HashSet<int>();
        var firstUse = Copy("");
        void SyncCheck()
        {
            firstUse.Text = checkedRenderers.Contains(renderer.SelectedIndex)
                ? UiLocale.Text("Spatial pulse checked in this session. This is digital verification, not physical calibration.")
                : UiLocale.Text("Optional first-use check for this renderer: test a spatial pulse before playback. Default profile behavior is unchanged if skipped.");
        }
        renderer.SelectionChanged += (_, _) => SyncCheck(); SyncCheck();
        short[]? lastInput=null; double? lastProjection=null;
        var pan = new Slider { Minimum = -1, Maximum = 1, Value = 0 };
        Avalonia.Automation.AutomationProperties.SetName(pan,"Cue projection, left to right");
        ProgressBar Meter(string name)
        {
            var bar = new ProgressBar { Maximum = 60, MinWidth = 0, Height = 9, VerticalAlignment = VerticalAlignment.Center };
            Avalonia.Automation.AutomationProperties.SetName(bar, name + " · 0 to 60 dB above −60 dBFS");
            return bar;
        }
        static double Scale(int peak) => Math.Clamp(60 + 20 * Math.Log10(Math.Max(1, peak) / 32768d), 0, 60);
        var left = Meter("Rendered left");
        var right = Meter("Rendered right");
        var inputLeft = Meter("Input left");
        var inputRight = Meter("Input right");
        var meters = Copy("Rendered PCM · idle");
        var inputMeters = Copy("Input PCM · idle");
        var balance = new Grid { Height = 22 };
        var marker = new Border { Classes = { "gameBadge" }, Width = 18, Height = 18,
            HorizontalAlignment = HorizontalAlignment.Left, IsVisible = false };
        marker.Padding = new Thickness(0);
        marker.Child = new TextBlock { Text = "●", Classes = { "gameAccent" }, HorizontalAlignment = HorizontalAlignment.Center };
        balance.Children.Add(new Border { Classes = { "gameBadge" }, Height = 4, Padding = new Thickness(0) });
        balance.Children.Add(marker);
        var direction = Heading(UiLocale.Text("Output balance"));
        Avalonia.Automation.AutomationProperties.SetName(renderer, "Comparison renderer");
        Avalonia.Automation.AutomationProperties.SetName(output, "Output destination");
        renderer.HorizontalAlignment = HorizontalAlignment.Stretch;
        var cancel = new Button { Content = UiLocale.Text("Stop"), IsEnabled=false };
        CancellationTokenSource? stop = null;
        window.Closed += (_, _) => stop?.Cancel();
        cancel.Click += (_, _) => stop?.Cancel();
        Control[] sources = [motion, cue, wav, renderer, output, level, hz, sweep, second, pan, directPulse, spatialPulse, carrier, grip];
        async Task Run(bool import, bool replay = false, bool repeatInput=false, bool carrierTest=false, bool spatialTest=false)
        {
            if (stop != null) return;
            using var session = new CancellationTokenSource();
            stop = session;
            cancel.IsEnabled=true;
            repeat.IsEnabled = false;
            foreach (var control in sources)
                control.IsEnabled = false;
            try
            {
                var selected = renderer.SelectedIndex switch
                {
                    1 => (profile.Version == 2 ? profile : SpatialProfile.Universal) with { Graph = (profile.Graph ?? ProgramGraph.Universal) with { FineSteering = false } },
                    2 => (profile.Version == 2 ? profile : SpatialProfile.Universal) with { Graph = (profile.Graph ?? ProgramGraph.Universal) with { FineSteering = true } },
                    3 => SpatialProfile.Default,
                    _ => profile
                };
                var p = selected with { Strength = level.Value / 100 };
                short[] data;
                double? projection = replay ? pan.Value : null;
                bool direct = carrierTest;
                if (repeatInput) direct=lastDirect;
                if(repeatInput)
                {
                    data=lastInput??throw new InvalidOperationException("Run or import an input first.");
                    projection=lastProjection;
                }
                else if (carrierTest || spatialTest)
                {
                    double frequency = carrierTest ? new[]{45d,80,120,160,200}[Math.Max(0,carrier.SelectedIndex)] : SourceHz();
                    data = DiagnosticLab.CalibrationPulse(frequency, carrierTest ? level.Value / 100 : .5, grip.SelectedIndex - 1);
                }
                else if (replay) data = new short[48000 * 6];
                else if (import)
                {
                    var file = (await window.StorageProvider.OpenFilePickerAsync(new() { Title = "Choose mono/stereo PCM or float WAV (up to 30 seconds)" })).FirstOrDefault()?.TryGetLocalPath();
                    if (file == null) return;
                    data = await Task.Run(() => DiagnosticLab.Wave(file));
                }
                else data = DiagnosticLab.Motion(sweep.IsChecked == true ? 0 : SourceHz(), second.IsChecked == true, fullSweep: true);
                lastInput=data;lastProjection=projection; lastDirect=direct;
                status.Text = UiLocale.Text(direct ? "Preparing bounded carrier pulse…" : "Rendering input…");
                var result = direct
                    ? (Output:data, Summary:$"Direct carrier PCM · L {DiagnosticLab.Peaks(data).Left} R {DiagnosticLab.Peaks(data).Right} · renderer bypassed")
                    : await Task.Run(() => DiagnosticLab.Render(p, data, projection, session.Token));
                session.Token.ThrowIfCancellationRequested();
                int cursor = 0;
                void Display(int end, string caption)
                {
                    end=Math.Min(data.Length,Math.Max(0,end))&~1;
                    int from = Math.Min(cursor, end);
                    var sourcePeaks=DiagnosticLab.Peaks(data.AsSpan(from,end-from));
                    inputLeft.Value = Scale(sourcePeaks.Left); inputRight.Value = Scale(sourcePeaks.Right);
                    inputMeters.Text=$"Input PCM · L {sourcePeaks.Left} / R {sourcePeaks.Right}";
                    var peaks = DiagnosticLab.Peaks(result.Output.AsSpan(from, end - from));
                    cursor = end;
                    left.Value = Scale(peaks.Left);
                    right.Value = Scale(peaks.Right);
                    int total = peaks.Left + peaks.Right;
                    marker.IsVisible = total > 0;
                    double share = total == 0 ? .5 : peaks.Right / (double)total;
                    marker.Margin = new Thickness(Math.Max(0, balance.Bounds.Width - marker.Width) * share, 0, 0, 0);
                    direction.Text = total == 0 ? "Output · silent" : $"Balance   L {(1-share)*100:F0}%   /   R {share*100:F0}%";
                    meters.Text = $"{caption} · L {peaks.Left} / R {peaks.Right}";
                }
                status.Text = "Simulated · " + result.Summary;
                if (output.SelectedIndex == 0)
                {
                    var watch = System.Diagnostics.Stopwatch.StartNew();
                    while (cursor < result.Output.Length)
                    {
                        await Task.Delay(40, session.Token);
                        Display((int)Math.Min(result.Output.Length, watch.ElapsedMilliseconds * 96), "Preview PCM");
                    }
                    if (spatialTest) { checkedRenderers.Add(renderer.SelectedIndex); SyncCheck(); }
                    return;
                }
                if (localOutput!=null || activeGameCount!=0 || playGate.Profiling)
                    throw new InvalidOperationException("Stop game output and profiling before diagnostic playback.");
                int queued=0;
                Action<int> progress=frames=>System.Threading.Volatile.Write(ref queued,frames*2);
                using var lease=output.SelectedIndex==1
                    ? WirelessPanel.Ownership?.TryAcquire(ControllerMode.NativeDualSense) : null;
                Task<int> playback;
                if(output.SelectedIndex==1)
                {
                    if(WirelessPanel.RemoteActive || lease==null)throw new InvalidOperationException("Stop wireless output; controller must be free for local playback.");
                    var endpoint=new WindowsAudioEndpointService().GetAllRenderEndpoints().Single(x=>x.IsActive&&x.EndpointType==AudioEndpointType.VirtualDualSense);
                    status.Text="Sending local PCM · "+result.Summary;
                    playback=WasapiTestSignal.PlaySpatialAsync(endpoint.Id,result.Output,session.Token,progress);
                }
                else
                {
                    status.Text=$"Sending via actual WASAPI · phone renderer: {WirelessPanel.ActiveMobileRenderer??"not reported"} · "+result.Summary;
                    playback=WirelessPanel.PlaySpatialLabAsync(result.Output,session.Token,progress);
                }
                while (!playback.IsCompleted)
                {
                    await Task.WhenAny(playback, Task.Delay(40));
                    Display(System.Threading.Volatile.Read(ref queued), "Queued PCM");
                }
                await playback;
                if (spatialTest) { checkedRenderers.Add(renderer.SelectedIndex); SyncCheck(); }
                status.Text = "PCM submitted · "+result.Summary+(output.SelectedIndex==2?$" · reported phone renderer: {WirelessPanel.ActiveMobileRenderer??"unknown"}; physical response requires grip test.":"");
            }
            catch (OperationCanceledException) { status.Text = "Stopped"; }
            catch (Exception e) { status.Text = e.Message; }
            finally
            {
                stop = null;
                cancel.IsEnabled = false;
                foreach (var control in sources)
                    control.IsEnabled = true;
                repeat.IsEnabled = lastInput != null;
                marker.IsVisible = false;
                direction.Text = UiLocale.Text("Output balance");
                inputMeters.Text = "Input PCM · idle";
                meters.Text = "Rendered PCM · idle";
                inputLeft.Value = inputRight.Value = left.Value = right.Value = 0;
            }
        }
        motion.Click += async (_, _) => await Run(false);
        cue.Click += async (_, _) => await Run(false, true);
        wav.Click += async (_, _) => await Run(true);
        repeat.Click += async (_,_)=>await Run(false,repeatInput:true);
        directPulse.Click += async (_, _) => await Run(false, carrierTest:true);
        spatialPulse.Click += async (_, _) => await Run(false, spatialTest:true);
        motion.Classes.Add("primary");
        Grid Channels(ProgressBar l, ProgressBar r)
        {
            var grid = new Grid { ClipToBounds = true, ColumnDefinitions = new ColumnDefinitions("22,*,32,*") };
            foreach (var item in new Control[] { Copy("L"), l, new TextBlock { Text = "R", HorizontalAlignment = HorizontalAlignment.Center }, r })
            {
                Grid.SetColumn(item, grid.Children.Count);
                grid.Children.Add(item);
            }
            return grid;
        }
        var header = new DockPanel { Margin = new Thickness(18,12,12,8) };
        DockPanel.SetDock(cancel, Dock.Right);
        header.Children.Add(cancel);
        header.Children.Add(new TextBlock { Text = UiLocale.Text("Spatial Lab"), FontSize = 24, FontWeight = FontWeight.SemiBold,
            VerticalAlignment = VerticalAlignment.Center });
        DockPanel.SetDock(header, Dock.Top);
        var body = new StackPanel { Margin = new Thickness(18,0,18,18), Spacing = 12, Children = {
            Copy("Digital PCM peaks only. Physical vibration requires a connected device and separate verification."),
            Card(direction, balance, inputMeters, Channels(inputLeft, inputRight), meters, Channels(left, right),
                Copy("Bars · −60 to 0 dBFS     /     Values · PCM16 peaks"), status),
            new WrapPanel { Children = { motion, wav, cue, repeat } },
            Card(Heading(UiLocale.Text("Compare renderers")), renderer, Copy(UiLocale.Text("Output destination")), output, strengthLabel, level),
            Card(Heading(UiLocale.Text("Calibration pulses")), firstUse,
                Copy(UiLocale.Text("One short pulse, then silence. Carrier tests bypass spatial rendering to isolate the selected output path; spatial tests use the source frequency in Motion and replay and the selected renderer.")),
                Copy(UiLocale.Text("Carrier frequency")), carrier, Copy(UiLocale.Text("Grip")), grip,
                new WrapPanel { Children = { directPulse, spatialPulse } },
                Copy(UiLocale.Text("Strength is bounded to 50%. Preview measures digital PCM only. Playback is optional and requires the existing safe output route; motor response and perceived strength must be verified separately."))),
            Card(Heading(UiLocale.Text("Motion and replay")), label, hz, sweep, second, Copy(UiLocale.Text("Cue projection · left to right (V2)")), pan)
        } };
        window.Content = new DockPanel { Children = { header, new ScrollViewer { Content = body } } };
        return window;
    }
}
