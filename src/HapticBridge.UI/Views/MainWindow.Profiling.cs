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
        var note = new TextBlock { Text = UiLocale.Text("Game launches paused"),
            TextWrapping = TextWrapping.Wrap, Classes = { "copy" },FontSize=13,VerticalAlignment=VerticalAlignment.Center };
        ToolTip.SetTip(note,UiLocale.Text("Please wait for adaptive profiling to finish before starting a game."));
        var elapsed = new TextBlock { Name="ProfilerElapsedValue", FontSize=18,FontWeight=FontWeight.SemiBold,TextWrapping=TextWrapping.NoWrap };
        var timer=new DispatcherTimer { Interval=TimeSpan.FromMilliseconds(500) };
        void RefreshElapsed()
        {
            elapsed.Text=clock.Elapsed.ToString(@"hh\:mm\:ss");
            Avalonia.Automation.AutomationProperties.SetName(elapsed,UiLocale.Format("Elapsed: {0}",elapsed.Text));
        }
        RefreshElapsed();timer.Tick+=(_,_)=>RefreshElapsed();
        TextBlock Row()=>new(){TextWrapping=TextWrapping.Wrap,Classes={"copy"},IsVisible=false};
        TextBlock Label(string label)=>new(){Text=UiLocale.Text(label),TextWrapping=TextWrapping.Wrap,Classes={"copy"},FontSize=13};
        TextBlock Number(string id,int size)=>new(){Name=id,Text="—",FontSize=size,FontWeight=FontWeight.SemiBold,TextWrapping=TextWrapping.Wrap};
        var rate=Number("ProfilerRateValue",36);rate.Classes.Add("gameAccent");
        var rateCaption=Label("No completed model response yet");
        var rateStack=new StackPanel{Spacing=1,Children={Label("Generation speed (tok/s)"),rate,rateCaption}};
        var timeStack=new StackPanel{Spacing=2,VerticalAlignment=VerticalAlignment.Center,
            Children={Label("Elapsed"),elapsed}};
        var heroContent=new Grid{ColumnDefinitions=new ColumnDefinitions("3*,2*")};
        rateStack.Margin=new Thickness(0,0,8,0);
        heroContent.Children.Add(rateStack);
        if(showMetrics){Grid.SetColumn(timeStack,1);heroContent.Children.Add(timeStack);}
        var rateCard=new Border{Classes={"gameCard"},Padding=new Thickness(10),Child=heroContent};
        // The setup/removal dialog uses the clock only.
        Control headline=showMetrics?rateCard:timeStack;

        var reviewed=Number("ProfilerReviewedValue",24);
        var pending=Number("ProfilerPendingValue",24);
        Grid CountWithLabel(TextBlock number,string caption)
        {
            var row=new Grid{ColumnDefinitions=new ColumnDefinitions("Auto,*")};
            number.VerticalAlignment=VerticalAlignment.Center;number.Margin=new Thickness(0,0,6,0);
            var label=Label(caption);label.VerticalAlignment=VerticalAlignment.Center;label.LineHeight=16;
            Grid.SetColumn(label,1);row.Children.Add(number);row.Children.Add(label);
            return row;
        }
        var reviewedCell=CountWithLabel(reviewed,"Reviewed this run");
        var pendingCell=CountWithLabel(pending,"Still pending");
        var sourceRow=new Grid{ColumnDefinitions=new ColumnDefinitions("*,*")};
        reviewedCell.Margin=new Thickness(0,0,6,0);pendingCell.Margin=new Thickness(6,0,0,0);
        Grid.SetColumn(pendingCell,1);sourceRow.Children.Add(reviewedCell);sourceRow.Children.Add(pendingCell);
        var sourceCards=new Border{Classes={"gameCard"},Padding=new Thickness(8,5),CornerRadius=new CornerRadius(9),Child=sourceRow,IsVisible=showMetrics};
        var scope=Row();var waiting=Row();var last=Row();var timing=Row();var totals=Row();var memory=Row();
        ToolTip.SetTip(scope,UiLocale.Text("Selected source identities are a bounded review window, not a qualification result."));
        ToolTip.SetTip(reviewedCell,UiLocale.Text("Reviewed means a classification or an explicit abstention was validated and checkpointed, not independently proven semantically correct."));
        ToolTip.SetTip(rateCard,UiLocale.Text("Generation speed is from the last completed model response, not an instantaneous rate."));
        var telemetry = new StackPanel { Spacing=4,IsVisible=showMetrics,Children={scope,last,timing,totals,memory} };
        var cancel = new Button { Content = UiLocale.Text("Cancel job"), HorizontalAlignment = HorizontalAlignment.Right };
        var progress = new ProgressBar { IsIndeterminate = true, Height = 5 };
        Avalonia.Automation.AutomationProperties.SetName(progress,UiLocale.Text("Profiling in progress; completion percentage is unknown"));
        stage.FontWeight=FontWeight.SemiBold;stage.FontSize=16;
        var stagePanel=new StackPanel{Spacing=3,Children={Label("Current stage"),stage,progress,waiting}};
        var body=new StackPanel{Spacing=10,Children={Heading(UiLocale.Text(title)),headline,sourceCards,stagePanel,telemetry}};
        var scroll=new ScrollViewer{Content=body,HorizontalScrollBarVisibility=Avalonia.Controls.Primitives.ScrollBarVisibility.Disabled,
            VerticalScrollBarVisibility=Avalonia.Controls.Primitives.ScrollBarVisibility.Auto,MaxHeight=580};
        var layout=new Grid{Margin=new Thickness(20),RowDefinitions=new RowDefinitions("*,Auto")};
        var footer=new Grid{ColumnDefinitions=new ColumnDefinitions("*,Auto"),Margin=new Thickness(0,12,0,0)};
        note.Margin=new Thickness(0,0,8,0);cancel.Margin=new Thickness(0);Grid.SetColumn(cancel,1);
        footer.Children.Add(note);footer.Children.Add(cancel);
        Grid.SetRow(footer,1);layout.Children.Add(scroll);layout.Children.Add(footer);
        var window = new Window
        {
            Title = UiLocale.Text(title), Width = 460, MinWidth = 320, MaxWidth = 600,
            SizeToContent = SizeToContent.Height, CanResize = false, WindowStartupLocation = WindowStartupLocation.CenterOwner,
            Content = layout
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
            Display(scope,SourceSelectionLabel(value));
            bool hasRate=requests>0&&value.LastCompletionTokensPerSecond is double speed&&double.IsFinite(speed)&&speed>0&&speed<=1_000_000;
            rate.Text=hasRate?UiLocale.Format("{0:0.0}",value.LastCompletionTokensPerSecond!.Value):"—";
            rateCaption.Text=UiLocale.Text(requests<=0?"No completed model response yet":hasRate?"Last completed response":"Rate not reported");
            Avalonia.Automation.AutomationProperties.SetName(rate,UiLocale.Format("Generation speed: {0} tok/s, last completed response",rate.Text));
            reviewed.Text=value.ReviewedThisRun is int r&&r>=0?r.ToString():"—";
            pending.Text=value.CurrentlyPendingSourceIdentities is int p&&p>=0?p.ToString():"—";
            Avalonia.Automation.AutomationProperties.SetName(reviewed,UiLocale.Format("Reviewed this run: {0}",reviewed.Text));
            Avalonia.Automation.AutomationProperties.SetName(pending,UiLocale.Format("Still pending: {0}",pending.Text));
            Display(waiting,value.AwaitingModelResponse?UiLocale.Text(requests==0?"Waiting for first response (prompt processing / generation)":"Waiting for model response (prompt processing / generation)"):null);
            Display(last,requests>0?(value.LastCompletionTokens is long tokens&&tokens is >=0 and <=1024?
                UiLocale.Format("Last response: {0} completion tokens",tokens):UiLocale.Text("Last response: token usage not reported")):null);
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
