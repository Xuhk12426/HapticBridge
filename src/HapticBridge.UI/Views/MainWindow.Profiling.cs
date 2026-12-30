using HapticBridge.UI.Themes;
using HapticBridge.Core.Spatial;
using System.Diagnostics;

namespace HapticBridge.UI.Views;

public partial class MainWindow
{
    internal static string LastResponseLabel(ProfilerProgressMetrics m)
    {
        if(m.RequestsCompleted<=0)return UiLocale.Text("No completed model response yet");
        var parts=new List<string>();
        if(m.LastCompletionTokensPerSecond is double rate&&double.IsFinite(rate)&&rate>0&&rate<=1_000_000)
            parts.Add(UiLocale.Format("{0:0.0} tok/s",rate));
        if(m.LastCompletionTokens is long tokens&&tokens is >=0 and <=1024)
            parts.Add(UiLocale.Format("{0} completion tokens",tokens));
        return UiLocale.Format("Last response: {0}",parts.Count==0?UiLocale.Text("Timing / token usage not reported"):string.Join(" · ",parts));
    }
    internal static string? SourceSelectionLabel(ProfilerProgressMetrics m)
        =>m.PendingSourceIdentities is int pending&&m.SourcesInJob is int selected&&pending>=0&&selected>=0&&selected<=pending
            ?UiLocale.Format("Sources selected for review: {0} of {1} initially pending",selected,pending):null;
    internal static string? ReviewProgressLabel(ProfilerProgressMetrics m)
        =>m.ReviewedThisRun is int reviewed&&m.CurrentlyPendingSourceIdentities is int pending&&reviewed>=0&&pending>=0
            ?UiLocale.Format("Reviewed this run: {0} · Still pending: {1}",reviewed,pending):null;
    internal static string? LastResponseTimingLabel(ProfilerProgressMetrics m)
    {
        if(m.RequestsCompleted<=0)return null;
        var parts=new List<string>();
        if(m.LastPromptProcessingTime is TimeSpan prompt&&prompt>=TimeSpan.Zero&&prompt<=TimeSpan.FromMinutes(5))
            parts.Add(UiLocale.Format("Prompt processing: {0:0.00} s",prompt.TotalSeconds));
        if(m.LastGenerationTime is TimeSpan generation&&generation>TimeSpan.Zero&&generation<=TimeSpan.FromMinutes(5))
            parts.Add(UiLocale.Format("Generation: {0:0.00} s",generation.TotalSeconds));
        return parts.Count==0?null:UiLocale.Format("Last response timing: {0}",string.Join(" · ",parts));
    }

    internal Task ShowProfilingProgress(string title,Func<CancellationToken,Action<string>,Task> action)
        =>ShowProfilingProgress(title,(token,report,_)=>action(token,report),false);
    internal Task ShowProfilingProgress(string title,Func<CancellationToken,Action<string>,Action<ProfilerProgressMetrics>,Task> action)
        =>ShowProfilingProgress(title,action,true);

    private async Task ShowProfilingProgress(string title,Func<CancellationToken,Action<string>,Action<ProfilerProgressMetrics>,Task> action,bool showMetrics)
    {
        var clock=Stopwatch.StartNew();
        var stage = new TextBlock { Text = UiLocale.Text("Preparing…"), TextWrapping = TextWrapping.Wrap };
        var note = new TextBlock { Text = UiLocale.Text("Please wait for adaptive profiling to finish before starting a game."),
            TextWrapping = TextWrapping.Wrap, Classes = { "copy" } };
        var elapsed = new TextBlock { Classes = { "copy" } };
        var timer=new DispatcherTimer { Interval=TimeSpan.FromMilliseconds(500) };
        void RefreshElapsed()=>elapsed.Text=UiLocale.Format("Elapsed: {0}",clock.Elapsed.ToString(@"hh\:mm\:ss"));
        RefreshElapsed();timer.Tick+=(_,_)=>RefreshElapsed();
        TextBlock Row()=>new(){TextWrapping=TextWrapping.Wrap,Classes={"copy"},IsVisible=false};
        var scope=Row();var review=Row();var waiting=Row();var last=Row();var timing=Row();var totals=Row();var memory=Row();
        ToolTip.SetTip(scope,UiLocale.Text("Selected source identities are a bounded review window, not a qualification result."));
        ToolTip.SetTip(review,UiLocale.Text("Reviewed means a classification or an explicit abstention was validated and checkpointed, not independently proven semantically correct."));
        var telemetry = new StackPanel { Spacing=5,IsVisible=showMetrics,Children={scope,review,waiting,last,timing,totals,memory} };
        var cancel = new Button { Content = UiLocale.Text("Cancel job"), HorizontalAlignment = HorizontalAlignment.Right };
        var progress = new ProgressBar { IsIndeterminate = true, Height = 5 };
        var window = new Window
        {
            Title = UiLocale.Text(title), Width = 460, MinWidth = 320, MaxWidth = 600,
            SizeToContent = SizeToContent.Height, CanResize = false, WindowStartupLocation = WindowStartupLocation.CenterOwner,
            Content = new StackPanel { Margin = new Thickness(24), Spacing = 16,
                Children = { Heading(UiLocale.Text(title)), note, progress, elapsed, stage, telemetry, cancel } }
        };
        bool finished = false, cancelling = false;
        int requests=-1;TimeSpan reportedElapsed=TimeSpan.Zero;
        void RequestCancel()
        {
            if (finished || cancelling) return;
            cancelling = true;
            cancel.IsEnabled = false;
            stage.Text = UiLocale.Text("Stopping safely…");
            waiting.IsVisible=false;
            playGate.Cancel();
        }
        cancel.Click += (_, _) => RequestCancel();
        window.Closing += (_, args) => { if (!finished) { args.Cancel = true; RequestCancel(); } };
        void Report(string message) => Dispatcher.UIThread.Post(() =>
        {
            if (finished || cancelling) return;
            string phase = message.StartsWith("Replay ", StringComparison.Ordinal) ? "Validating candidate profile…" :
                message.StartsWith("Retrieved ", StringComparison.Ordinal) ? "Retrieving setup guidance…" :
                message.StartsWith("Inspect ", StringComparison.Ordinal) ? "Inspecting game installation…" : message;
            // Once typed stages arrive, preserve them instead of replacing
            // the current activity with a model rationale or aggregate JSON.
            if(!showMetrics||requests<0)
                stage.Text = UiLocale.Display(phase.Length > 240 ? phase[..240] + "…" : phase);
        });
        static void Display(TextBlock row,string? value){row.Text=value;row.IsVisible=value!=null;}
        void Metrics(ProfilerProgressMetrics value)=>Dispatcher.UIThread.Post(()=>
        {
            if(finished||cancelling||!showMetrics||value.RequestsCompleted<requests||value.Elapsed<reportedElapsed)return;
            requests=value.RequestsCompleted;reportedElapsed=value.Elapsed;
            stage.Text=UiLocale.Text(value.Stage);
            Display(scope,SourceSelectionLabel(value));Display(review,ReviewProgressLabel(value));
            Display(waiting,value.AwaitingModelResponse?UiLocale.Text(requests==0?"Waiting for first response (prompt processing / generation)":"Waiting for model response (prompt processing / generation)"):null);
            Display(last,requests>0?LastResponseLabel(value):null);
            Display(timing,LastResponseTimingLabel(value));
            Display(totals,requests>=0?UiLocale.Format("{0} model responses completed",requests)+(value.TotalCompletionTokens is long total&&total>=0?" · "+UiLocale.Format("{0} completion tokens total",total):""):null);
            Display(memory,value.PeakWorkingSetBytes>0?UiLocale.Format("Peak worker memory: {0:0.00} GiB",value.PeakWorkingSetBytes/1073741824.0):null);
        });
        Task job = playGate.Profile(token => action(token, Report, Metrics));
        Task dialog = window.ShowDialog(this);
        timer.Start();
        try { await job; }
        finally
        {
            finished = true;timer.Stop();
            window.Close();
            await dialog;
        }
    }
}
