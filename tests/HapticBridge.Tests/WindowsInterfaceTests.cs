using Avalonia;
using Avalonia.Headless;
using Avalonia.Controls;
using Avalonia.Threading;
using Avalonia.VisualTree;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Core.Models;
using HapticBridge.Core.Services;
using HapticBridge.UI;
using HapticBridge.UI.ViewModels;
using HapticBridge.UI.Views;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class WindowsInterfaceTests
{
    [TestMethod]
    public void HeadlessDashboardAndDiagnosticsRender()
    {
        string? directory = Environment.GetEnvironmentVariable("HB_UI_CAPTURE_DIR");
        if (directory is null) return;
        Directory.CreateDirectory(directory);
        var previousContext = SynchronizationContext.Current;
        try
        {
            AppBuilder.Configure<App>().UseSkia()
                .UseHeadless(new AvaloniaHeadlessPlatformOptions { UseHeadlessDrawing = false })
                .SetupWithoutStarting();
            using var audio = new WasapiStereoPlayback();
            var dashboard = new DashboardViewModel(new MockAudioEndpointService(), new EmptyControllers(), audio,
                apolloSettings: new ApolloSettingsViewModel(new HapticBridge.Integrations.Apollo.ApolloHostClient(
                    new HapticBridge.Integrations.Apollo.ApolloIntegration())));
            var window = new MainWindow(dashboard);
            window.Show();
            Dispatcher.UIThread.RunJobs();
            Assert.IsTrue(dashboard.IsWireless);
            using (var image = window.CaptureRenderedFrame() ?? throw new AssertFailedException("Dashboard did not render."))
                image.Save(Path.Combine(directory, "Windows-Wireless.png"));
            dashboard.ShowPcSetupCommand.Execute(null);
            var setupCheck = dashboard.PcSetup.RefreshAsync();
            for (int i = 0; i < 400 && !setupCheck.IsCompleted; i++) { Dispatcher.UIThread.RunJobs(); Thread.Sleep(25); }
            Assert.IsTrue(setupCheck.IsCompletedSuccessfully);
            Assert.AreEqual(2, dashboard.PcSetup.Required.Count);
            Dispatcher.UIThread.RunJobs();
            Assert.IsTrue(dashboard.IsPcSetup);
            var setupPanel = window.FindDescendantOfType<PcSetupPanel>();
            Assert.IsNotNull(setupPanel);
            foreach (var theme in new[] { HapticBridge.UI.Themes.ThemeChoice.Light, HapticBridge.UI.Themes.ThemeChoice.Dark })
            {
                ((App)Application.Current!).Appearance.Apply(theme);
                foreach (int width in new[] { 640, 1040 })
                {
                    window.Width = width;
                    Dispatcher.UIThread.RunJobs();
                    Assert.IsTrue(setupPanel.IsVisible);
                    Assert.IsTrue(setupPanel.Bounds.Width > 200);
                    using var image = window.CaptureRenderedFrame() ?? throw new AssertFailedException("PC Setup did not render.");
                    image.Save(Path.Combine(directory, $"PC-Setup-{theme}-{width}.png"));
                }
            }
            window.Width = 1040;
            dashboard.ShowWirelessCommand.Execute(null);
            Dispatcher.UIThread.RunJobs();
            var diagnostics = new DiagnosticsWindow(new DiagnosticsViewModel(window.SessionReport));
            diagnostics.Show();
            Dispatcher.UIThread.RunJobs();
            using (var image = diagnostics.CaptureRenderedFrame() ?? throw new AssertFailedException("Diagnostics did not render."))
                image.Save(Path.Combine(directory, "Windows-Diagnostics.png"));
            diagnostics.Close();
            for (int cycle = 0; cycle < 60; cycle++)
            {
                Assert.IsTrue(dashboard.ShowApolloCommand.CanExecute(null));
                dashboard.ShowApolloCommand.Execute(null);
                Dispatcher.UIThread.RunJobs();
                Assert.IsTrue(dashboard.ShowWirelessCommand.CanExecute(null));
                dashboard.ShowWirelessCommand.Execute(null);
                Dispatcher.UIThread.RunJobs();
            }
            dashboard.ShowApolloCommand.Execute(null);
            for (int i = 0; i < 120; i++)
            {
                Dispatcher.UIThread.RunJobs();
                Thread.Sleep(40);
            }
            Assert.IsTrue(dashboard.IsApollo);
            using (var image = window.CaptureRenderedFrame() ?? throw new AssertFailedException("Remote play did not render."))
                image.Save(Path.Combine(directory, "Windows-Remote.png"));
            // Exercise both layouts without signing into or changing a real Apollo account.
            if (window.FindControl<ContentControl>("InlineAccount")?.Content is StackPanel account &&
                window.FindControl<ContentControl>("InlinePairing")?.Content is ApolloManagementWindow management)
            {
                var devices = management.FindControl<StackPanel>("DevicesPanel")!;
                var notice = management.FindControl<TextBlock>("Notice")!;
                foreach (bool signedIn in new[] { false, true })
                {
                    account.IsVisible = !signedIn;
                    devices.IsEnabled = signedIn;
                    notice.Text = signedIn ? "" : "Sign in to continue.";
                    foreach (int width in new[] { 1040, 860 })
                    {
                        window.Width = width;
                        Dispatcher.UIThread.RunJobs();
                        Assert.AreEqual(!signedIn, account.IsVisible);
                        Assert.IsTrue(devices.Bounds.Width > 250);
                        using var frame = window.CaptureRenderedFrame() ?? throw new AssertFailedException();
                        frame.Save(Path.Combine(directory, $"Layout-fixture-{width}-{(signedIn ? "in" : "out")}.png"));
                    }
                }
            }
            window.Close();
            Dispatcher.UIThread.RunJobs();
        }
        finally { SynchronizationContext.SetSynchronizationContext(previousContext); }
    }

    [TestMethod]
    public void HeadlessSpatialDialogsRenderAndInteract()
    {
        string? directory=Environment.GetEnvironmentVariable("HB_UI_CAPTURE_DIR");
        if(directory is null)Assert.Inconclusive("Set HB_UI_CAPTURE_DIR for actual headless rendering.");
        Directory.CreateDirectory(directory!);
        var previous=SynchronizationContext.Current;
        try
        {
            var builder=AppBuilder.Configure<HeadlessSpatialApp>().UseSkia()
                .UseHeadless(new AvaloniaHeadlessPlatformOptions {UseHeadlessDrawing=false});
            if(!OperatingSystem.IsWindows())builder.With(new Avalonia.Media.FontManagerOptions
            {
                DefaultFamilyName="DejaVu Sans",
                FontFamilyMappings=new Dictionary<string,Avalonia.Media.FontFamily>{{"Segoe UI",new("DejaVu Sans")}}
            });
            builder.SetupWithoutStarting();
            using var audio=new WasapiStereoPlayback();
            var dashboard=new DashboardViewModel(new MockAudioEndpointService(),new EmptyControllers(),audio);
            var host=new MainWindow(dashboard);
            var games=host.CreateGameLibraryDialog();
            games.Show(); Dispatcher.UIThread.RunJobs();
            var search=games.GetVisualDescendants().OfType<TextBox>().First(t=>Equals(t.PlaceholderText,"Find a Steam, Epic or local game"));
            var play=games.GetVisualDescendants().OfType<Button>().First(b=>Equals(b.Content,"Apply"));
            search.Text="no-such-game-fixture";
            Dispatcher.UIThread.RunJobs();
            Assert.IsFalse(play.IsEnabled,"no selection disables game actions");
            search.Text="";Dispatcher.UIThread.RunJobs();
            Assert.IsTrue(play.IsEnabled,"selection restored");
            Assert.IsFalse(games.GetVisualDescendants().OfType<Button>().First(b=>Equals(b.Content,"Cancel job")).IsEnabled,"idle cancel disabled");
            Assert.IsFalse(games.GetVisualDescendants().OfType<Button>().First(b=>Equals(b.Content,"Set Up / Optimize Haptics")).IsEnabled,"desktop setup disabled");
            foreach(var theme in new[]{HapticBridge.UI.Themes.ThemeChoice.Light,HapticBridge.UI.Themes.ThemeChoice.Dark})
            {
                ((App)Application.Current!).Appearance.Apply(theme);
                foreach(int width in new[]{420,680})
                {
                    games.Width=width;
                    Dispatcher.UIThread.RunJobs();
                    using var frame=games.CaptureRenderedFrame()??throw new AssertFailedException("Game library did not render");
                    frame.Save(Path.Combine(directory!,$"GameLibrary-{theme}-{width}.png"));
                }
            }
            // A real library dialog with an explicitly simulated, non-executable
            // game entry. Never launch it, persist it or pretend it is installed.
            var fixtureFolder=Path.Combine(Path.GetTempPath(),"hb-ui-fixture-"+Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(fixtureFolder);
            var fixtureExe=Path.Combine(fixtureFolder,"Example adventure (fixture).exe");
            File.WriteAllText(fixtureExe,"Not an executable; for screenshot only.");
            var sample=HapticBridge.Core.Spatial.Game.Manual(fixtureExe);
            var entries=(List<HapticBridge.Core.Spatial.Game>)typeof(MainWindow)
                .GetField("library",System.Reflection.BindingFlags.NonPublic|System.Reflection.BindingFlags.Instance)!.GetValue(host)!;
            entries.Add(sample);
            search.Text="Example adventure";
            Dispatcher.UIThread.RunJobs();
            Assert.IsTrue(games.GetVisualDescendants().OfType<TextBlock>().Any(t=>t.Text==sample.Title),"selected example game");
            games.Width=680;
            for(int i=0;i<100 && games.GetVisualDescendants().OfType<TextBlock>().Any(t=>t.Text=="Checking available audio information…");i++)
            {Dispatcher.UIThread.RunJobs();Thread.Sleep(10);}
            ((App)Application.Current!).Appearance.Apply(HapticBridge.UI.Themes.ThemeChoice.Dark);
            Dispatcher.UIThread.RunJobs();
            using(var selectedFrame=games.CaptureRenderedFrame()??throw new AssertFailedException("Selected game did not render"))
                selectedFrame.Save(Path.Combine(directory!,"GameLibrary-SelectedExample.png"));
            entries.Remove(sample);
            games.Close();
            Directory.Delete(fixtureFolder,true);
            var lab=host.CreateSpatialLab(HapticBridge.Core.Spatial.SpatialProfile.Universal);
            lab.Height=880;
            lab.Show();Dispatcher.UIThread.RunJobs();
            Assert.IsTrue(lab.GetVisualDescendants().OfType<TextBlock>().Any(t=>t.Text?.Contains("90 Hz input")==true),"default lab frequency");
            var buttons=lab.GetVisualDescendants().OfType<Button>().ToArray();
            var run=buttons.First(b=>Equals(b.Content,"Run motion"));
            var repeat=buttons.First(b=>Equals(b.Content,"Repeat last input"));
            Assert.IsFalse(repeat.IsEnabled);
            var stopButton=buttons.First(b=>Equals(b.Content,"Stop"));
            Assert.IsFalse(stopButton.IsEnabled,"idle lab stop disabled");
            run.RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
            for(int i=0;i<150&&!repeat.IsEnabled;i++){Dispatcher.UIThread.RunJobs();Thread.Sleep(10);}
            Assert.IsTrue(repeat.IsEnabled);
            Assert.IsTrue(stopButton.IsEnabled,"running lab can stop");
            for(int i=0;i<150 && !lab.GetVisualDescendants().OfType<TextBlock>().Any(t=>t.Text?.StartsWith("Preview PCM · L ")==true);i++)
            {Dispatcher.UIThread.RunJobs();Thread.Sleep(10);}
            Assert.IsTrue(lab.GetVisualDescendants().OfType<TextBlock>().Any(t=>t.Text?.StartsWith("Preview PCM · L ")==true),"runtime preview meters updated");
            using(var frame=lab.CaptureRenderedFrame()??throw new AssertFailedException("Spatial lab did not render"))
                frame.Save(Path.Combine(directory!,"SpatialLab-motion.png"));
            buttons.First(b=>Equals(b.Content,"Stop")).RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
            Dispatcher.UIThread.RunJobs();
            lab.Close();
            // Real UI listener controls must not start a session during a
            // profile transition or resurrect a deliberately stopped one.
            var panel=host.FindControl<DualSenseWirelessPanel>("WirelessPanel")!;
            var paused=panel.PauseSpatialListener();
            Assert.IsTrue(paused.IsCompletedSuccessfully);
            Assert.IsFalse(paused.Result);
            panel.StartListener(); // blocked even if a delayed UI action arrives
            Assert.IsFalse(panel.TestStatus().Running);
            panel.ResumeSpatialListener(paused.Result);
            Assert.IsFalse(panel.TestStatus().Running);
            var shutdown=panel.ShutdownAsync();
            Assert.IsTrue(shutdown.IsCompletedSuccessfully);
            panel.ResumeSpatialListener(true);
            Assert.IsFalse(panel.TestStatus().Running,"shutdown cannot resurrect a session");
            host.Close();
        }
        finally{SynchronizationContext.SetSynchronizationContext(previous);}
    }

    // Rendering fixture deliberately omits desktop service startup, updater,
    // and Windows SystemEvents registration. The actual dialog builders,
    // theme, controls and event handlers are unchanged.
    public sealed class HeadlessSpatialApp : App
    {
        public override void OnFrameworkInitializationCompleted() { }
    }

    private sealed class EmptyControllers : IControllerDetectionService
    {
        public ControllerDetectionResult DetectControllers() => new();
    }
}
