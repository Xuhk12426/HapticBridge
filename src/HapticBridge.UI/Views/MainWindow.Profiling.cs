using HapticBridge.UI.Themes;
using HapticBridge.Core.Spatial;

namespace HapticBridge.UI.Views;

public partial class MainWindow
{
    internal async Task ShowProfilingProgress(string title, Func<CancellationToken, Action<string>, Task> action)
    {
        var stage = new TextBlock { Text = UiLocale.Text("Preparing…"), TextWrapping = TextWrapping.Wrap };
        var note = new TextBlock { Text = UiLocale.Text("Please wait for adaptive profiling to finish before starting a game."),
            TextWrapping = TextWrapping.Wrap, Classes = { "copy" } };
        var cancel = new Button { Content = UiLocale.Text("Cancel job"), HorizontalAlignment = HorizontalAlignment.Right };
        var progress = new ProgressBar { IsIndeterminate = true, Height = 5 };
        var window = new Window
        {
            Title = UiLocale.Text(title), Width = 460, MinWidth = 320, MaxWidth = 600,
            SizeToContent = SizeToContent.Height, CanResize = false, WindowStartupLocation = WindowStartupLocation.CenterOwner,
            Content = new StackPanel { Margin = new Thickness(24), Spacing = 16,
                Children = { Heading(UiLocale.Text(title)), note, progress, stage, cancel } }
        };
        bool finished = false, cancelling = false;
        void RequestCancel()
        {
            if (finished || cancelling) return;
            cancelling = true;
            cancel.IsEnabled = false;
            stage.Text = UiLocale.Text("Stopping safely…");
            playGate.Cancel();
        }
        cancel.Click += (_, _) => RequestCancel();
        window.Closing += (_, args) => { if (!finished) { args.Cancel = true; RequestCancel(); } };
        void Report(string message) => Dispatcher.UIThread.Post(() =>
        {
            if (finished || cancelling) return;
            // Show the actual phase, not untrusted model-generated raw tool JSON.
            string phase = message.StartsWith("Replay ", StringComparison.Ordinal) ? "Validating candidate profile…" :
                message.StartsWith("Retrieved ", StringComparison.Ordinal) ? "Retrieving setup guidance…" :
                message.StartsWith("Inspect ", StringComparison.Ordinal) ? "Inspecting game installation…" : message;
            stage.Text = UiLocale.Display(phase.Length > 240 ? phase[..240] + "…" : phase);
        });
        Task job = playGate.Profile(token => action(token, Report));
        Task dialog = window.ShowDialog(this);
        try { await job; }
        finally
        {
            finished = true;
            window.Close();
            await dialog;
        }
    }
}
