using Avalonia.Platform.Storage;
using HapticBridge.Core.Spatial;
using HapticBridge.Audio.Services;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Core.Models;

namespace HapticBridge.UI.Views;

public partial class MainWindow
{
    private async Task ShowLab(Window owner, SpatialProfile profile)
    {
        var window = new Window { Width = 540, Height = 490, Title = "Spatial lab", WindowStartupLocation = WindowStartupLocation.CenterOwner };
        var hz = new Slider { Minimum = 40, Maximum = 220, Value = 90 };
        var level = new Slider { Minimum = 0, Maximum = 50, Value = 15 };
        var sweep = new CheckBox { Content = "Sweep frequency and intensity" };
        var second = new CheckBox { Content = "Add simultaneous right source" };
        var baseline = new CheckBox { Content = "A/B · use original bass renderer" };
        var output = new CheckBox { Content = "Send to local DualSense rear lanes" };
        var status = new TextBlock { TextWrapping = TextWrapping.Wrap, Text = "Simulation only until local output is selected." };
        var label = new TextBlock();
        void Sync() => label.Text = $"Moving left → right · {hz.Value:F0} Hz · {level.Value:F0}% strength";
        hz.ValueChanged += (_, _) => Sync(); level.ValueChanged += (_, _) => Sync(); Sync();
        var motion = new Button { Content = "Run motion" };
        var wav = new Button { Content = "Load stereo WAV" };
        var cancel = new Button { Content = "Stop" };
        CancellationTokenSource? stop = null;
        window.Closed += (_, _) => stop?.Cancel();
        cancel.Click += (_, _) => stop?.Cancel();
        async Task Run(bool import)
        {
            if (stop != null) return;
            using var session = new CancellationTokenSource();
            stop = session;
            try
            {
                var p = (baseline.IsChecked == true ? SpatialProfile.Default : profile) with { Strength = level.Value / 100 };
                short[] data;
                if (import)
                {
                    var file = (await window.StorageProvider.OpenFilePickerAsync(new() { Title = "PCM16 48 kHz stereo WAV" })).FirstOrDefault()?.TryGetLocalPath();
                    if (file == null) return;
                    data = await Task.Run(() => DiagnosticLab.Wave(file));
                }
                else data = DiagnosticLab.Motion(sweep.IsChecked == true ? 0 : hz.Value, second.IsChecked == true);
                var result = await Task.Run(() => DiagnosticLab.Render(p, data));
                status.Text = "Simulated · " + result.Summary;
                if (output.IsChecked != true) return;
                if (localOutput != null || WirelessPanel.RemoteActive) throw new InvalidOperationException("Stop game and wireless output first.");
                using var lease = WirelessPanel.Ownership?.TryAcquire(ControllerMode.NativeDualSense)
                    ?? throw new InvalidOperationException("Controller busy");
                var endpoint = new WindowsAudioEndpointService().GetAllRenderEndpoints().Single(x => x.IsActive && x.EndpointType == AudioEndpointType.VirtualDualSense);
                status.Text = "Sending PCM · " + result.Summary;
                await WasapiTestSignal.PlaySpatialAsync(endpoint.Id, result.Output, session.Token);
                status.Text = "Sent · " + result.Summary;
            }
            catch (OperationCanceledException) { status.Text = "Stopped"; }
            catch (Exception e) { status.Text = e.Message; }
            finally { stop = null; }
        }
        motion.Click += async (_, _) => await Run(false);
        wav.Click += async (_, _) => await Run(true);
        window.Content = new ScrollViewer
        {
            Content = new StackPanel
            {
                Margin = new Thickness(18),
                Spacing = 8,
                Children ={
            label,hz,level,sweep,second,baseline,output,new WrapPanel{Children={motion,wav,cancel}},status}
            }
        };
        await window.ShowDialog(owner);
    }
}
