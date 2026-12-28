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
        var window = new Window { Width = 600, Height = 740, MinWidth = 340, MinHeight = 320, Title = "Spatial lab", WindowStartupLocation = WindowStartupLocation.CenterOwner };
        var hz = new Slider { Minimum = 0, Maximum = 3, Value = Math.Log10(90d / 20), };
        double SourceHz() => Math.Round(20 * Math.Pow(10, hz.Value));
        var level = new Slider { Minimum = 0, Maximum = 50, Value = 15 };
        var sweep = new CheckBox { Content = "Sweep source frequency (20 Hz–20 kHz)" };
        var second = new CheckBox { Content = "Add simultaneous right source" };
        var renderer = new ComboBox { ItemsSource = new[] {"Current profile", "V2 coarse steering", "V2 fine steering", "Original V1 bass renderer"}, SelectedIndex = 0 };
        var output = new ComboBox { ItemsSource=new[]{"Preview only (digital PCM)","Local DualSense rear lanes","Paired phone · actual WASAPI/provider path"},
            SelectedIndex=0,HorizontalAlignment=HorizontalAlignment.Stretch };
        var status = new TextBlock { TextWrapping = TextWrapping.Wrap, Text = "Simulation only until local output is selected." };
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
        var motion = new Button { Content = "Run motion" };
        var wav = new Button { Content = "Load stereo WAV" };
        var cue = new Button { Content = "Replay cue" };
        var repeat = new Button { Content="Repeat last input", IsEnabled=false };
        short[]? lastInput=null; double? lastProjection=null;
        var pan = new Slider { Minimum = -1, Maximum = 1, Value = 0 };
        Avalonia.Automation.AutomationProperties.SetName(pan,"Cue projection, left to right");
        var left = new ProgressBar { Maximum = 16000, Height = 10 };
        var right = new ProgressBar { Maximum = 16000, Height = 10 };
        var meters = new TextBlock { Text = "Rendered PCM peaks · left / right" };
        var inputLeft=new ProgressBar { Maximum=32768,Height=8 };
        var inputRight=new ProgressBar { Maximum=32768,Height=8 };
        var inputMeters=new TextBlock { Text="Input PCM peaks · left / right" };
        var cancel = new Button { Content = "Stop", IsEnabled=false };
        CancellationTokenSource? stop = null;
        window.Closed += (_, _) => stop?.Cancel();
        cancel.Click += (_, _) => stop?.Cancel();
        async Task Run(bool import, bool replay = false, bool repeatInput=false)
        {
            if (stop != null) return;
            using var session = new CancellationTokenSource();
            stop = session;
            cancel.IsEnabled=true;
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
                if(repeatInput)
                {
                    data=lastInput??throw new InvalidOperationException("Run or import an input first.");
                    projection=lastProjection;
                }
                else if (replay) data = new short[48000 * 6];
                else if (import)
                {
                    var file = (await window.StorageProvider.OpenFilePickerAsync(new() { Title = "Choose mono/stereo PCM or float WAV (up to 30 seconds)" })).FirstOrDefault()?.TryGetLocalPath();
                    if (file == null) return;
                    data = await Task.Run(() => DiagnosticLab.Wave(file));
                }
                else data = DiagnosticLab.Motion(sweep.IsChecked == true ? 0 : SourceHz(), second.IsChecked == true, fullSweep: true);
                lastInput=data;lastProjection=projection;repeat.IsEnabled=true;
                var result = await Task.Run(() => DiagnosticLab.Render(p, data, projection, session.Token));
                session.Token.ThrowIfCancellationRequested();
                int cursor = 0;
                void Display(int end, string caption)
                {
                    end=Math.Min(data.Length,Math.Max(0,end))&~1;
                    int from = Math.Min(cursor, end);
                    var sourcePeaks=DiagnosticLab.Peaks(data.AsSpan(from,end-from));
                    inputLeft.Value=sourcePeaks.Left;inputRight.Value=sourcePeaks.Right;
                    inputMeters.Text=$"Input PCM · L {sourcePeaks.Left} / R {sourcePeaks.Right}";
                    var peaks = DiagnosticLab.Peaks(result.Output.AsSpan(from, end - from));
                    cursor = end;
                    left.Value = peaks.Left;
                    right.Value = peaks.Right;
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
                status.Text = "PCM submitted · "+result.Summary+(output.SelectedIndex==2?$" · reported phone renderer: {WirelessPanel.ActiveMobileRenderer??"unknown"}; physical response requires grip test.":"");
            }
            catch (OperationCanceledException) { status.Text = "Stopped"; }
            catch (Exception e) { status.Text = e.Message; }
            finally { stop = null; cancel.IsEnabled=false; inputLeft.Value=inputRight.Value=left.Value=right.Value=0; }
        }
        motion.Click += async (_, _) => await Run(false);
        cue.Click += async (_, _) => await Run(false, true);
        wav.Click += async (_, _) => await Run(true);
        repeat.Click += async (_,_)=>await Run(false,repeatInput:true);
        window.Content = new ScrollViewer
        {
            Content = new StackPanel
            {
                Margin = new Thickness(18),
                Spacing = 8,
                Children ={
            label,hz,strengthLabel,level,sweep,second,new TextBlock{Text="Renderer comparison"},renderer,new TextBlock{Text="Output destination"},output,
            new TextBlock{Text="Cue projection · left to right (v2 cue route)"},pan,
            new WrapPanel{Children={motion,wav,cue,repeat,cancel}},status,inputMeters,inputLeft,inputRight,meters,new TextBlock{Text="Left grip (PCM)"},left,new TextBlock{Text="Right grip (PCM)"},right}
            }
        };
        return window;
    }
}
