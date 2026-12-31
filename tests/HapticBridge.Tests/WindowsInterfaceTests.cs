using Avalonia;
using Avalonia.Headless;
using Avalonia.Input;
using Avalonia.Controls;
using Avalonia.Threading;
using Avalonia.VisualTree;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Core.Models;
using HapticBridge.Core.Services;
using HapticBridge.UI;
using HapticBridge.Setup.PcSetup;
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
            var builder = (OperatingSystem.IsWindows() ? AppBuilder.Configure<App>() : AppBuilder.Configure<HeadlessSpatialApp>())
                .UseSkia().UseHeadless(new AvaloniaHeadlessPlatformOptions { UseHeadlessDrawing = false });
            if (!OperatingSystem.IsWindows()) builder.With(new Avalonia.Media.FontManagerOptions
            {
                DefaultFamilyName="DejaVu Sans",
                FontFamilyMappings=new Dictionary<string,Avalonia.Media.FontFamily>{{"Segoe UI",new("DejaVu Sans")}}
            });
            builder.SetupWithoutStarting();
            using var audio = new WasapiStereoPlayback();
            var dashboard = new DashboardViewModel(new MockAudioEndpointService(), new EmptyControllers(), audio,
                apolloSettings: new ApolloSettingsViewModel(() => Task.FromResult(
                    new HapticBridge.Integrations.Apollo.ApolloHostStatus(new Uri("https://localhost:47990/"),
                        HapticBridge.Integrations.Apollo.ApolloAudioMode.Unreachable, false)), _ => {}),
                pcSetup: OperatingSystem.IsWindows() ? null : new PcSetupViewModel(new HeadlessSetupFixture()));
            var window = new MainWindow(dashboard);
            window.Show();
            Dispatcher.UIThread.RunJobs();
            Assert.IsTrue(dashboard.IsGames);
            void ClickAt(Control control)
            {
                Dispatcher.UIThread.RunJobs();
                Assert.IsTrue(control.IsEffectivelyVisible && control.IsEffectivelyEnabled);
                var point=control.TranslatePoint(new Point(control.Bounds.Width/2,control.Bounds.Height/2),window);
                Assert.IsNotNull(point);
                Assert.IsTrue(new Rect(window.Bounds.Size).Contains(point.Value));
                window.MouseMove(point.Value,RawInputModifiers.None);
                window.MouseDown(point.Value,MouseButton.Left,RawInputModifiers.None);
                window.MouseUp(point.Value,MouseButton.Left,RawInputModifiers.None);
                Dispatcher.UIThread.RunJobs();
            }
            void Rail(string name) => ClickAt(window.GetVisualDescendants().OfType<Button>().Single(
                b=>Avalonia.Automation.AutomationProperties.GetName(b)==name));
            Rail("Wireless");
            Dispatcher.UIThread.RunJobs();
            Assert.IsTrue(dashboard.IsWireless);
            using (var image = window.CaptureRenderedFrame() ?? throw new AssertFailedException("Dashboard did not render."))
                image.Save(Path.Combine(directory, "Windows-Wireless.png"));
            Rail("PC Setup");
            var setupCheck = dashboard.PcSetup.RefreshAsync();
            for (int i = 0; i < 400 && !setupCheck.IsCompleted; i++) { Dispatcher.UIThread.RunJobs(); Thread.Sleep(25); }
            Assert.IsTrue(setupCheck.IsCompletedSuccessfully);
            Assert.AreEqual(2, dashboard.PcSetup.Required.Count);
            Dispatcher.UIThread.RunJobs();
            Assert.IsTrue(dashboard.IsPcSetup);
            var setupPanel = window.FindDescendantOfType<PcSetupPanel>();
            Assert.IsNotNull(setupPanel);
            if (!OperatingSystem.IsWindows())
            {
                var labels=setupPanel.GetVisualDescendants().OfType<TextBlock>().Select(t=>t.Text).ToArray();
                foreach (var symbol in new[] { "✓", "?", "–", "!" }) Assert.IsTrue(labels.Contains(symbol), symbol);
            }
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
            Rail("Controller tests");
            Assert.IsTrue(dashboard.IsTesting);
            ClickAt(window.FindControl<RadioButton>("TimingChoice")!);
            Assert.IsTrue(window.FindControl<Button>("LatencyStart")!.IsEffectivelyVisible);
            using(var frame=window.CaptureRenderedFrame()??throw new AssertFailedException())
                frame.Save(Path.Combine(directory,"Navigation-latency.png"));
            ClickAt(window.FindControl<RadioButton>("PlaybackChoice")!);
            Assert.IsTrue(window.FindControl<Button>("PlaySpeakerTestButton")!.IsEffectivelyVisible);
            using(var frame=window.CaptureRenderedFrame()??throw new AssertFailedException())
                frame.Save(Path.Combine(directory,"Navigation-audio-test.png"));
            ClickAt(window.FindControl<RadioButton>("PadChoice")!);
            Rail("Game library");
            Assert.IsTrue(dashboard.IsGames);
            ClickAt(window.FindControl<Button>("OpenAppearance")!);
            var appearance=window.OwnedWindows.Single(w=>w is AppearanceWindow);
            Assert.IsTrue(appearance.FindControl<ComboBox>("LanguagePicker")!.IsEffectivelyVisible);
            appearance.Close();Dispatcher.UIThread.RunJobs();
            bool diagnosticRequested=false;
            dashboard.RequestOpenDiagnostics+=()=>diagnosticRequested=true;
            Rail("Diagnostics");
            Assert.IsTrue(diagnosticRequested,"One-click diagnostics requests production app dialog");
            Rail("Wireless");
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
            Rail("Remote play");
            for (int i = 0; i < 120; i++)
            {
                Dispatcher.UIThread.RunJobs();
                Thread.Sleep(40);
            }
            Assert.IsTrue(dashboard.IsApollo);
            using (var image = window.CaptureRenderedFrame() ?? throw new AssertFailedException("Remote play did not render."))
                image.Save(Path.Combine(directory, "Windows-Remote.png"));
            Assert.IsTrue(dashboard.ApolloSettings!.NeedsHostInstall, "Explicit unavailable-host fixture");
            var recovery=window.GetVisualDescendants().OfType<Button>().Single(b=>Equals(b.Content,"Set up Apollo"));
            Assert.IsTrue(recovery.IsEffectivelyVisible&&recovery.IsEffectivelyEnabled);
            recovery.BringIntoView();Dispatcher.UIThread.RunJobs();ClickAt(recovery);
            Assert.IsTrue(dashboard.IsPcSetup,"Missing host has a direct actionable recovery route");
            Rail("Remote play");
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
    public void AppearancePickerChangesRealWindowFontAndSavesLanguage()
    {
        string? directory=Environment.GetEnvironmentVariable("HB_UI_CAPTURE_DIR");
        if(directory is null)Assert.Inconclusive("Set HB_UI_CAPTURE_DIR for actual headless rendering.");
        Directory.CreateDirectory(directory!);
        string path=Path.Combine(Path.GetTempPath(),"hb-font-picker-"+Guid.NewGuid()+".txt");
        var previous=SynchronizationContext.Current;
        try
        {
            AppBuilder.Configure<HeadlessSpatialApp>().UseSkia()
                .UseHeadless(new AvaloniaHeadlessPlatformOptions { UseHeadlessDrawing=false })
                .SetupWithoutStarting();
            UI.Themes.UiLocale.Initialize(UI.Themes.LanguageChoice.English);
            var appearance=new UI.Themes.Appearance(path);
            appearance.Apply();
            using var audio=new WasapiStereoPlayback();
            var dashboard=new DashboardViewModel(new MockAudioEndpointService(),new EmptyControllers(),audio);
            var parent=new MainWindow(dashboard);
            parent.Show();
            var window=new AppearanceWindow(appearance);
            window.Show();
            Dispatcher.UIThread.RunJobs();
            var font=window.FindControl<ComboBox>("FontPicker")!;
            var language=window.FindControl<ComboBox>("LanguagePicker")!;
            var available=UI.Themes.Appearance.AvailableFonts();
            var target=available.Contains("Inter") ? "Inter" :
                available.Skip(1).FirstOrDefault() ?? UI.Themes.Appearance.SystemFont;
            var fontSearch=window.FindControl<TextBox>("FontSearch")!;
            fontSearch.Text="no-such-font-123";
            Dispatcher.UIThread.RunJobs();
            Assert.AreEqual(0,font.ItemCount);
            Assert.AreEqual(UI.Themes.Appearance.SystemFont,appearance.Font);
            fontSearch.Text=target;
            Dispatcher.UIThread.RunJobs();
            Assert.IsTrue(font.Items.Cast<string>().Contains(target));
            font.SelectedItem=target;
            Dispatcher.UIThread.RunJobs();
            Assert.AreEqual(target,appearance.Font);
            if(target!=UI.Themes.Appearance.SystemFont)
            {
                Assert.AreEqual(target,window.FontFamily.Name);
                Assert.AreEqual(target,parent.FontFamily.Name);
            }
            var languageSearch=window.FindControl<TextBox>("LanguageSearch")!;
            languageSearch.Text="Chinese";
            Dispatcher.UIThread.RunJobs();
            Assert.AreEqual(1,language.ItemCount);
            Assert.AreEqual(UI.Themes.LanguageChoice.System,appearance.Language);
            language.SelectedIndex=0;
            Dispatcher.UIThread.RunJobs();
            var saved=new UI.Themes.Appearance(path);
            Assert.AreEqual(target,saved.Font);
            Assert.AreEqual(UI.Themes.LanguageChoice.SimplifiedChinese,saved.Language);
            using(var frame=window.CaptureRenderedFrame()??throw new AssertFailedException())
                frame.Save(Path.Combine(directory!,"Appearance-Font.png"));
            using(var frame=parent.CaptureRenderedFrame()??throw new AssertFailedException())
                frame.Save(Path.Combine(directory!,"Gallery-SelectedFont.png"));
            window.Close();parent.Close();
            UI.Themes.UiLocale.Initialize(saved.Language);
            saved.Apply();
            var localized=new AppearanceWindow(saved); localized.Show();
            Dispatcher.UIThread.RunJobs();
            Assert.IsTrue(localized.GetVisualDescendants().OfType<TextBlock>().Any(x=>x.Text=="外观"));
            using(var frame=localized.CaptureRenderedFrame()??throw new AssertFailedException())
                frame.Save(Path.Combine(directory!,"Appearance-Chinese.png"));
            localized.Close();
            var chineseDashboard=new DashboardViewModel(new MockAudioEndpointService(),new EmptyControllers(),audio);
            var chineseWindow=new MainWindow(chineseDashboard) { Width=1120 };
            chineseWindow.Show(); Dispatcher.UIThread.RunJobs();
            string fixture=Path.Combine(Path.GetTempPath(),"hb-chinese-ui-"+Guid.NewGuid());
            Directory.CreateDirectory(fixture);
            try
            {
                string exe=Path.Combine(fixture,"示例冒险.exe");File.WriteAllText(exe,"non-executable UI fixture");
                var sample=HapticBridge.Core.Spatial.Game.Manual(exe);
                const System.Reflection.BindingFlags flags=System.Reflection.BindingFlags.NonPublic|System.Reflection.BindingFlags.Instance;
                ((List<HapticBridge.Core.Spatial.Game>)typeof(MainWindow).GetField("library",flags)!.GetValue(chineseWindow)!).Add(sample);
                typeof(MainWindow).GetField("libraryReady",flags)!.SetValue(chineseWindow,true);
                typeof(MainWindow).GetField("libraryStatus",flags)!.SetValue(chineseWindow,"测试示例 · 非真实游戏");
                var search=chineseWindow.GetVisualDescendants().OfType<TextBox>().First(x=>x.PlaceholderText=="搜索 Steam、Epic 或本地游戏");
                search.Text="not a match";search.Text="";
                Dispatcher.UIThread.RunJobs();
                Assert.AreEqual("游戏库",chineseDashboard.PageTitle);
                var tile=chineseWindow.GetVisualDescendants().OfType<Button>().First(x=>Avalonia.Automation.AutomationProperties.GetName(x)?.StartsWith(sample.Title+",")==true);
                tile.RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));Dispatcher.UIThread.RunJobs();
                Assert.IsTrue(chineseWindow.GetVisualDescendants().OfType<Button>().Any(x=>Equals(x.Content,"AI 配置选项")));
                using(var frame=chineseWindow.CaptureRenderedFrame()??throw new AssertFailedException())
                    frame.Save(Path.Combine(directory!,"Gallery-Chinese.png"));
            }
            finally { chineseWindow.Close();Directory.Delete(fixture,true); }
        }
        finally { UI.Themes.UiLocale.Initialize(UI.Themes.LanguageChoice.English);File.Delete(path);SynchronizationContext.SetSynchronizationContext(previous); }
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
            host.Show();
            foreach (var width in new[] { 640, 1040 })
            {
                host.Width = width;
                Dispatcher.UIThread.RunJobs();
                using var frame = host.CaptureRenderedFrame() ?? throw new AssertFailedException();
                frame.Save(Path.Combine(directory!, $"Navigation-{width}.png"));
            }
            void Pump(int ms = 300)
            {
                var frame = new DispatcherFrame();
                DispatcherTimer.RunOnce(() => frame.Continue = false, TimeSpan.FromMilliseconds(ms));
                Dispatcher.UIThread.PushFrame(frame);
            }
            void Save(Window window, string name)
            {
                Pump();
                using var frame = window.CaptureRenderedFrame() ?? throw new AssertFailedException();
                frame.Save(Path.Combine(directory!, name + ".png"));
            }
            Pump();
            Assert.IsTrue(dashboard.IsGames);
            var games = host;
            var page = host.FindControl<ContentControl>("LibraryPage")!;
            Button Find(string caption) => caption == "‹  All games"
                ? host.FindControl<Button>("LibraryBackButton")!
                : page.GetVisualDescendants().OfType<Button>().First(b => Equals(b.Content, caption));
            void Click(string caption)
            {
                var button = Find(caption);
                Assert.IsTrue(button.IsEffectivelyEnabled, caption);
                button.RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
                Pump();
            }
            void PointerClick(Control control, Window window, Point? relative=null)
            {
                Pump();
                Assert.IsTrue(control.IsEffectivelyVisible && control.IsEffectivelyEnabled, "Target available");
                var point = control.TranslatePoint(relative??new Point(control.Bounds.Width / 2, control.Bounds.Height / 2), window);
                Assert.IsNotNull(point, "Target has a rendered location");
                Assert.IsTrue(new Rect(window.Bounds.Size).Contains(point.Value), "Target center is in the viewport");
                if(control is Button {Content:"Configure game effects" or "Apply"})
                {
                    var hit=window.InputHitTest(point.Value);
                    bool target=hit is Visual visual&&(ReferenceEquals(visual,control)||visual.GetVisualAncestors().Contains(control));
                    Console.WriteLine($"Pointer {((Button)control).Content}: {hit?.GetType().Name} at {point}, actual target={target}.");
                }
                window.MouseMove(point.Value, RawInputModifiers.None);
                window.MouseDown(point.Value, MouseButton.Left, RawInputModifiers.None);
                window.MouseUp(point.Value, MouseButton.Left, RawInputModifiers.None);
                Pump();
            }
            var search=games.GetVisualDescendants().OfType<TextBox>().First(t=>Equals(t.PlaceholderText,"Find a Steam, Epic or local game"));
            // A genuine pointer click from the gallery opens the desktop
            // diagnostic Lab; no game selection or hidden settings required.
            var galleryLab = page.GetVisualDescendants().OfType<Button>()
                .Single(b=>Equals(b.Content,"Spatial Lab")&&b.IsEffectivelyVisible);
            PointerClick(galleryLab,host);
            var quickLab = host.OwnedWindows.Single(w=>w.Title=="Spatial Lab");
            Assert.IsTrue(quickLab.GetVisualDescendants().OfType<Button>().Any(b=>Equals(b.Content,"Test carrier pulse")));
            Save(quickLab,"Navigation-direct-spatial-lab");
            quickLab.Close(); Pump();
            PointerClick(Find("Desktop settings"),host);
            Assert.IsTrue(Find("Apply").IsEnabled);
            Assert.IsFalse(Find("AI profiling options").IsEnabled);
            Save(games, "Desktop");
            PointerClick(Find("‹  All games"),host);
            Assert.IsFalse(Find("Apply").IsEnabled);
            Assert.IsFalse(Find("Cancel job").IsEnabled);
            search.Text = "no-such-game-fixture";
            Pump();
            Assert.IsFalse(Find("Play").IsEnabled);
            // Non-executable fixtures go through the actual home gallery. Never launch or persist them.
            var fixtureFolder=Path.Combine(Path.GetTempPath(),"hb-ui-fixture-"+Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(fixtureFolder);
            var sampleFolder=Path.Combine(fixtureFolder,"sample");Directory.CreateDirectory(sampleFolder);
            var fixtureExe=Path.Combine(sampleFolder,"Example adventure (fixture).exe");
            File.WriteAllText(fixtureExe,"Not an executable; for screenshot only.");
            // Developer declaration fixture is deliberately not a real
            // working exporter. Its actual UI path must stage and explicitly
            // apply settings, but must not claim runtime compatibility.
            HapticBridge.Core.Spatial.Files.Save(Path.Combine(sampleFolder,HapticBridge.Core.Spatial.AuthorizedGameDescriptor.FileName),
                new HapticBridge.Core.Spatial.AuthorizedGameDescriptor(1,HapticBridge.Core.Spatial.EventAdapter.FmodStudio,false,[],
                    "FixtureEngine 1.0","FMOD Studio 2.02.18"));
            var sample=HapticBridge.Core.Spatial.Game.Manual(fixtureExe);
            var entries=(List<HapticBridge.Core.Spatial.Game>)typeof(MainWindow)
                .GetField("library",System.Reflection.BindingFlags.NonPublic|System.Reflection.BindingFlags.Instance)!.GetValue(host)!;
            const System.Reflection.BindingFlags flags = System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance;
            var scanning = typeof(MainWindow).GetField("libraryRefreshing", flags)!;
            var libraryMessage = typeof(MainWindow).GetField("libraryStatus", flags)!;
            scanning.SetValue(host, true);
            Pump(550);
            Save(host, "Loading-fixture");
            scanning.SetValue(host, false);
            libraryMessage.SetValue(host, "Test fixture · scan unavailable");
            Pump(550);
            Save(host, "Scan-error-fixture");
            typeof(MainWindow).GetField("libraryReady", flags)!.SetValue(host, true);
            Pump(550);
            Save(host, "Empty-fixture");
            libraryMessage.SetValue(host, "Test fixtures · no installed games");
            var gate = (HapticBridge.Core.Spatial.PlayGate)typeof(MainWindow).GetField("playGate", flags)!.GetValue(host)!;
            gate.Observe(false);
            entries.Add(sample);
            foreach (var title in new[] { "Neon Trail", "Circuit", "Orbit", "Harbor" })
            {
                var file = Path.Combine(fixtureFolder, title + " (fixture).exe");
                File.WriteAllText(file, title + " · non-executable fixture");
                entries.Add(HapticBridge.Core.Spatial.Game.Manual(file));
            }
            entries.Add(sample with { Id = "local-fixture", Title = "Night drive (fixture)", Build = "", Launch = null, Folder = null });
            search.Text = "";
            void Choose(string title)
            {
                var card = page.GetVisualDescendants().OfType<Button>().Single(b =>
                    Avalonia.Automation.AutomationProperties.GetName(b)?.StartsWith(title + ",") == true);
                Assert.IsTrue(card.Focus(NavigationMethod.Tab));
                host.KeyPressQwerty(PhysicalKey.Enter, RawInputModifiers.None);
                host.KeyReleaseQwerty(PhysicalKey.Enter, RawInputModifiers.None);
                Pump();
            }
            foreach (var theme in new[] { UI.Themes.ThemeChoice.Light, UI.Themes.ThemeChoice.Dark })
            {
                ((App)Application.Current!).Appearance.Apply(theme);
                foreach (int width in new[] { 600, 1120 })
                {
                    games.Width = width;
                    Save(games, $"Gallery-{theme}-{width}");
                }
            }
            var filter = page.GetVisualDescendants().OfType<ComboBox>().Single(c =>
                Avalonia.Automation.AutomationProperties.GetName(c) == "Filter games");
            filter.SelectedIndex = 2;
            Pump();
            Assert.IsTrue(page.GetVisualDescendants().OfType<TextBlock>().Any(t => t.Text == "1 game"));
            filter.SelectedIndex = 0;
            search.Focus();
            host.KeyTextInput("no such fixture");
            Pump();
            Assert.IsTrue(page.GetVisualDescendants().OfType<TextBlock>().Any(t => t.Text?.StartsWith("No matches.") == true));
            Save(games, "Search-empty");
            search.Text = "";
            Pump();
            Choose(sample.Title);
            Assert.IsTrue(Find("Play").IsEnabled);
            Save(games, "Selected-wide");
            var compatibility = page.GetVisualDescendants().OfType<TextBlock>().Single(t=>t.Text=="Feature compatibility");
            Assert.IsTrue(compatibility.IsVisible);
            Assert.IsTrue(page.GetVisualDescendants().OfType<TextBlock>().Any(t=>t.Text?.Contains("Native unverified")==true));
            Save(games, "Feature-compatibility");
            var fullCompatibility=page.GetVisualDescendants().OfType<Expander>().Single(e=>Equals(e.Header,"Compatibility details"));
            fullCompatibility.IsExpanded=true; Pump(650);
            Assert.IsTrue(fullCompatibility.GetVisualDescendants().OfType<TextBlock>().Any(t =>
                t.Text?.Contains("FixtureEngine 1.0 / FMOD Studio 2.02.18")==true && t.Text.Contains("runtime unconfirmed")),
                "Exact declared versions and unverified runtime status are accessible in compatibility details.");
            Assert.IsTrue(fullCompatibility.GetVisualDescendants().OfType<TextBlock>().Any(t=>t.Text=="AI adaptive profiling"));
            Assert.IsTrue(fullCompatibility.GetVisualDescendants().OfType<TextBlock>().Any(t=>t.Text=="?"));
            Assert.IsTrue(fullCompatibility.GetVisualDescendants().OfType<TextBlock>().Any(t=>t.Text=="✓"));
            Assert.IsFalse(fullCompatibility.GetVisualDescendants().OfType<TextBlock>().Any(t=>t.Text=="Optional local AI"));
            Assert.IsTrue(page.GetVisualDescendants().OfType<TextBlock>().Any(t=>t.Text=="Native game haptics"));
            var scroll=host.FindControl<ScrollViewer>("DashboardScroll")!;
            // Scroll is explicitly separate from navigation depth. A deeply
            // nested element at the very bottom of a clipped viewport can
            // have a translated point inside the window yet not be hit-testable.
            void Reveal(Control control)
            {
                control.BringIntoView();Pump();
                if(control.TranslatePoint(default,scroll) is { } location)
                    scroll.Offset=new Avalonia.Vector(0,Math.Max(0,scroll.Offset.Y+location.Y-120));
                Pump();
            }
            fullCompatibility.BringIntoView(); Pump();
            var offset=fullCompatibility.TranslatePoint(default,scroll);
            if(offset is { } where) scroll.Offset=new Avalonia.Vector(0,Math.Max(0,scroll.Offset.Y+where.Y-12));
            Pump(); Save(games,"Feature-compatibility-expanded");
            Assert.IsTrue(scroll.Offset.Y>0,"Test scrolled away from original gallery back position.");
            PointerClick(Find("‹  All games"),host);
            Assert.IsTrue(search.IsEffectivelyVisible && !Find("Apply").IsEnabled,"Sticky gallery return works from scrolled detail.");
            Save(games,"Navigation-return-to-gallery");
            Choose(sample.Title);
            fullCompatibility.IsExpanded=false; scroll.Offset=default; Pump();
            var profileSection=page.GetVisualDescendants().OfType<Expander>().Single(e=>Equals(e.Header,"Profiles and rollback"));
            Assert.IsFalse(profileSection.IsEffectivelyVisible,"Universal stereo has no game-specific AI profile workflow.");
            Assert.IsFalse(Find("AI profiling options").IsEffectivelyVisible);
            var collectEngine=page.GetVisualDescendants().OfType<CheckBox>().Single(c=>Equals(c.Content,"Collect engine effects for adaptive profiling"));
            Assert.IsFalse(collectEngine.IsEffectivelyVisible,"Universal stereo must not solicit engine-specific observations.");
            var configure=Find("Configure game effects");
            var choice=page.GetVisualDescendants().OfType<ComboBox>().Single(c=>Avalonia.Automation.AutomationProperties.GetName(c)=="Playback mode");
            int configureClicks=0,applyClicks=0;
            configure.Click+=(_,_)=>configureClicks++;
            PointerClick(configure,host);
            Assert.AreEqual(1,configureClicks,"Actual Configure pointer event arrived at button.");
            Assert.AreEqual(1,choice.SelectedIndex,"Configure staged engine playback mode.");
            Assert.IsFalse(profileSection.IsEffectivelyVisible,"Choosing the declared exporter is not implicit activation.");
            var apply=Find("Apply");apply.Click+=(_,_)=>applyClicks++;
            apply.BringIntoView();Pump();
            var applyLocation=apply.TranslatePoint(new Point(apply.Bounds.Width/2,apply.Bounds.Height/2),host);
            var applyHit=applyLocation.HasValue?host.InputHitTest(applyLocation.Value):null;
            Console.WriteLine($"Before Apply pointer target {applyHit?.GetType().Name} @ {applyLocation}, scroll {scroll.Offset}, mode {choice.SelectedIndex}.");
            PointerClick(apply,host);
            if(applyClicks!=1||!profileSection.IsEffectivelyVisible)Save(host,"Audit-after-failed-apply");
            Assert.AreEqual(1,applyClicks,$"Actual Apply pointer event arrived at button; hit {applyHit?.GetType().Name} @ {applyLocation}, scroll {scroll.Offset}.");
            var auditPref=Path.Combine((string)typeof(MainWindow).GetField("SpatialRoot",flags|System.Reflection.BindingFlags.Static)!.GetValue(null)!,sample.Id+".settings");
            Assert.IsTrue(File.Exists(auditPref),"Apply created preference file for the selected fixture.");
            using(var saved=System.Text.Json.JsonDocument.Parse(File.ReadAllText(auditPref)))
                Assert.IsTrue(saved.RootElement.GetProperty("AutoExporter").GetBoolean()&&saved.RootElement.GetProperty("PreferEffects").GetBoolean()&&saved.RootElement.GetProperty("Enabled").GetBoolean(),"Saved exact automatic engine preference.");
            Assert.IsTrue(profileSection.IsEffectivelyVisible&&Find("AI profiling options").IsEffectivelyVisible,
                "Explicitly applied authorized exporter exposes engine-only profile workflow.");
            var optionalPanel=page.GetVisualDescendants().OfType<Expander>().Single(e=>Equals(e.Header,"Optional AI profiling"));
            Assert.IsFalse(optionalPanel.IsExpanded,"Deterministic integration setup does not open the model installer.");
            Assert.IsFalse(HapticBridge.Core.Spatial.LocalWorker.Alive,"Configuring and applying an engine feed does not start a model.");

            Assert.IsTrue(collectEngine.IsEffectivelyVisible);
            Assert.IsFalse(collectEngine.IsChecked==true,"Observation consent is not silently enabled.");
            collectEngine.BringIntoView();Pump();PointerClick(collectEngine,host);
            Assert.IsTrue(collectEngine.IsChecked==true);
            apply.BringIntoView();Pump();PointerClick(apply,host);
            var persistedPref=Path.Combine((string)typeof(MainWindow).GetField("SpatialRoot",System.Reflection.BindingFlags.NonPublic|System.Reflection.BindingFlags.Static)!.GetValue(null)!,sample.Id+".settings");
            using(var consentJson=System.Text.Json.JsonDocument.Parse(File.ReadAllText(persistedPref)))
                Assert.IsTrue(consentJson.RootElement.GetProperty("Collect").GetBoolean(),"Explicit collection preference applied to disposable game.");
            Save(games,"Navigation-engine-setup");
            scroll.Offset=default;Pump();
            // Descriptive independent sections expose common rollback/access
            // actions in two navigation clicks (tile, section), not a hidden
            // collection of developer options.
            foreach(var (header,captions) in new[]{
                ("Profiles and rollback",new[]{"Restore default profile","Restore previous","Import profile","Export profile"}),
                ("Paired phone access",new[]{"Allow phone launch and control","Revoke this game's phone access","Revoke phone access for all games"}),
                ("Advanced settings",new[]{"Clear current-build observations","Storage usage","Clear all observation records","Attach event log","Detach log","Remove AI profiling","Delete profile"})
            })
            {
                var section=page.GetVisualDescendants().OfType<Expander>().Single(e=>Equals(e.Header,header));
                section.BringIntoView(); Pump();
                // Use the real header toggle; do not run destructive actions.
                var toggle=section.GetVisualDescendants().OfType<Avalonia.Controls.Primitives.ToggleButton>().First();
                toggle.BringIntoView(); Pump(); PointerClick(toggle,host);
                Assert.IsTrue(section.IsExpanded,header);
                foreach(var caption in captions)
                    Assert.IsTrue(Find(caption).IsEffectivelyVisible,caption+" is reachable");
                if(header=="Paired phone access")
                {
                    Assert.IsFalse(Find("Allow phone launch and control").IsEnabled,"No paired phone selected.");
                    Assert.IsFalse(Find("Revoke this game's phone access").IsEnabled,"No approved grant to revoke.");
                }
                if(header=="Advanced settings")
                {
                    var globalClear=Find("Clear all observation records");
                    Assert.IsFalse(globalClear.IsEnabled,"Global observation deletion requires explicit consent.");
                    var confirm=page.GetVisualDescendants().OfType<CheckBox>().Single(c=>Equals(c.Content,"Allow clearing observations for all games"));
                    Reveal(confirm);Save(games,"Global-clear-confirmation-before");
                    PointerClick(confirm,host,new Point(12,confirm.Bounds.Height/2));
                    Save(games,"Global-clear-confirmation-after");
                    Assert.IsTrue(confirm.IsChecked==true,"Actual confirmation checkbox receives the pointer click.");
                    Assert.IsTrue(globalClear.IsEnabled,$"Explicit all-game confirmation reveals actionable global deletion. Active={typeof(MainWindow).GetField("activeId",flags)!.GetValue(host)}; profiling={gate.Profiling}");
                    Reveal(confirm);PointerClick(confirm,host,new Point(12,confirm.Bounds.Height/2));
                    Assert.IsFalse(globalClear.IsEnabled);
                }
                if(header!="Advanced settings")
                {
                    var action=Find(captions[0]);
                    var at=action.TranslatePoint(new Point(action.Bounds.Width/2,action.Bounds.Height/2),host);
                    Assert.IsNotNull(at);
                    Assert.IsTrue(new Rect(host.Bounds.Size).Contains(at.Value),header+" action enters viewport");
                }
                Save(games,"Navigation-"+header.Replace(' ','-'));
                toggle.BringIntoView(); Pump(); PointerClick(toggle,host);
                Assert.IsFalse(section.IsExpanded,header);
            }
            scroll.Offset=default; Pump();
            games.Width=640; Pump();
            for(int i=0;i<100 && games.GetVisualDescendants().OfType<TextBlock>().Any(t=>t.Text=="Checking available audio information…");i++)
            {Dispatcher.UIThread.RunJobs();Thread.Sleep(10);}
            ((App)Application.Current!).Appearance.Apply(HapticBridge.UI.Themes.ThemeChoice.Dark);
            Dispatcher.UIThread.RunJobs();
            using(var selectedFrame=games.CaptureRenderedFrame()??throw new AssertFailedException("Selected game did not render"))
                selectedFrame.Save(Path.Combine(directory!,"GameLibrary-SelectedExample.png"));
            games.Width = 1120;
            Assert.IsTrue(Find("Optimize haptics").IsEnabled);
            Assert.IsFalse(Find("Cancel job").IsEnabled);
            Click("AI profiling options");
            Assert.IsTrue(optionalPanel.IsExpanded,"Model options appear only on explicit request.");
            Assert.IsFalse(HapticBridge.Core.Spatial.LocalWorker.Alive,"Opening profiling options is not inference.");
            Save(games, "Setup-fixture");
            // Render the actual modal with a delayed-cleanup test worker.
            // The popup must remain while cancellation is being finalized.
            var cleanup = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            var responseReady=new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            var validationReady=new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            var reviewReady=new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            var unavailableReady=new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            var waitingMetrics=new HapticBridge.Core.Spatial.ProfilerProgressMetrics("Loading local profiler",0,TimeSpan.Zero,0,null,null,null,null,null,17,4,0,17);
            var measured=waitingMetrics with {Stage="Validating candidate profile",RequestsCompleted=2,Elapsed=TimeSpan.FromSeconds(9),PeakWorkingSetBytes=2147483648,
                LastCompletionTokens=128,LastCompletionTokensPerSecond=16.5,TotalCompletionTokens=256,
                LastPromptProcessingTime=TimeSpan.FromMilliseconds(150),LastGenerationTime=TimeSpan.FromMilliseconds(7760)};
            var wait = host.ShowProfilingProgress("AI adaptive profiling", async (token, report, metrics) =>
            {
                metrics(waitingMetrics);
                await responseReady.Task.WaitAsync(token);
                metrics(waitingMetrics with {Stage="Classifying observed sources",Elapsed=TimeSpan.FromSeconds(1),AwaitingModelResponse=true});
                await validationReady.Task.WaitAsync(token);
                metrics(measured);
                await reviewReady.Task.WaitAsync(token);
                metrics(measured with {Stage="Candidate profile validated",Elapsed=TimeSpan.FromSeconds(10),ReviewedThisRun=3,CurrentlyPendingSourceIdentities=14});
                metrics(waitingMetrics); // stale callback must not erase accepted evidence
                await unavailableReady.Task.WaitAsync(token);
                metrics(measured with {Stage="Reviewing classifications",RequestsCompleted=3,Elapsed=TimeSpan.FromSeconds(11),ReviewedThisRun=3,CurrentlyPendingSourceIdentities=14,
                    LastCompletionTokens=null,LastCompletionTokensPerSecond=null,TotalCompletionTokens=null,LastPromptProcessingTime=null,LastGenerationTime=null});
                try { await Task.Delay(Timeout.Infinite, token); }
                finally { await cleanup.Task; }
            });
            Pump(600);
            var progressWindow = host.OwnedWindows.Single(w => w.Title == "AI adaptive profiling");
            bool ModalText(string text)=>progressWindow.GetVisualDescendants().OfType<TextBlock>().Any(t=>t.IsEffectivelyVisible&&t.Text?.Contains(text,StringComparison.Ordinal)==true);
            TextBlock Metric(string name)=>progressWindow.GetVisualDescendants().OfType<TextBlock>().Single(t=>t.Name==name);
            Assert.IsTrue(ModalText("Loading local profiler"));
            Assert.AreEqual("—",Metric("ProfilerRateValue").Text);
            Assert.IsTrue(Metric("ProfilerRateValue").FontSize>=32);
            Assert.IsTrue(ModalText("Generation speed (tok/s)"));
            Save(progressWindow,"Profiling-progress-waiting");
            responseReady.SetResult();Pump(600);
            Assert.IsTrue(ModalText("Waiting for first response (prompt processing / generation)"));
            Assert.AreEqual("—",Metric("ProfilerRateValue").Text);
            Save(progressWindow,"Profiling-progress-prompt-or-generation");
            validationReady.SetResult();Pump(600);
            Assert.IsTrue(ModalText("Validating candidate profile"));
            Assert.AreEqual("16.5",Metric("ProfilerRateValue").Text);
            Assert.IsTrue(ModalText("Last completed response"));
            Assert.IsTrue(ModalText("128 completion tokens"));
            Assert.IsTrue(ModalText("Prompt processing: 0.15 s"));
            Assert.IsTrue(ModalText("Generation: 7.76 s"));
            Assert.AreEqual("0",Metric("ProfilerReviewedValue").Text);
            Assert.AreEqual("17",Metric("ProfilerPendingValue").Text);
            Save(progressWindow,"Profiling-progress-validation");
            reviewReady.SetResult();Pump(600);
            Assert.AreEqual("3",Metric("ProfilerReviewedValue").Text);
            Assert.AreEqual("14",Metric("ProfilerPendingValue").Text);
            Assert.IsTrue(ModalText("Candidate profile validated"));
            Assert.IsFalse(Find("Play").IsEffectivelyEnabled);
            // Exercise the production authenticated-command handler with a
            // deliberately synthetic, in-memory approved grant. No real
            // pairing data or external device is used.
            var oldApply=HapticBridge.Audio.Wasapi.CompanionGameControl.Apply;
            var oldCatalog=HapticBridge.Audio.Wasapi.CompanionGameControl.GetCatalogForDevice;
            var oldAllowed=HapticBridge.Audio.Wasapi.CompanionGameControl.IsEnabledForDevice;
            var grantField=typeof(MainWindow).GetField("grants",flags)!;
            var previousGrants=grantField.GetValue(host);
            try
            {
                var type=typeof(MainWindow).GetNestedType("Grant",System.Reflection.BindingFlags.NonPublic)!;
                var grant=Activator.CreateInstance(type,["fixture-phone",sample,
                    new HapticBridge.Audio.Wasapi.CompanionGameControl.Entry(sample.Id,sample.Title,"Ready",true)])!;
                var approved=Array.CreateInstance(type,1);approved.SetValue(grant,0);
                grantField.SetValue(host,approved);
                typeof(MainWindow).GetMethod("ConnectCatalog",flags)!.Invoke(host,null);
                var command=new HapticBridge.Audio.Wasapi.CompanionGameControl.Update("fixture-phone",sample.Id,.55,true,1);
                Assert.IsTrue(HapticBridge.Audio.Wasapi.CompanionGameControl.IsEnabledForDevice!("fixture-phone"));
                Assert.IsFalse(HapticBridge.Audio.Wasapi.CompanionGameControl.GetCatalogForDevice!("fixture-phone").Single().LaunchEnabled);
                Assert.IsFalse(HapticBridge.Audio.Wasapi.CompanionGameControl.Apply!(command),"No settings mutation during profiling");
                Assert.IsFalse(HapticBridge.Audio.Wasapi.CompanionGameControl.Apply!(command with {Launch=true}),"No launch during profiling");
            }
            finally
            {
                grantField.SetValue(host,previousGrants);
                HapticBridge.Audio.Wasapi.CompanionGameControl.Apply=oldApply;
                HapticBridge.Audio.Wasapi.CompanionGameControl.GetCatalogForDevice=oldCatalog;
                HapticBridge.Audio.Wasapi.CompanionGameControl.IsEnabledForDevice=oldAllowed;
            }
            Assert.IsTrue(progressWindow.Bounds.Height<520,"Normal-width measured modal should remain compact");
            Save(progressWindow, "Profiling-progress-modal");
            progressWindow.Width=320;Pump(600);
            Assert.IsTrue(Metric("ProfilerRateValue").IsEffectivelyVisible);
            Assert.IsTrue(Metric("ProfilerReviewedValue").IsEffectivelyVisible);
            Assert.AreEqual(Avalonia.Media.TextWrapping.NoWrap,Metric("ProfilerElapsedValue").TextWrapping);
            Assert.IsTrue(ModalText("Game launches paused"));
            Assert.IsTrue(progressWindow.Bounds.Height<620,"Narrow measured modal remains compact");
            var modalCancel=progressWindow.GetVisualDescendants().OfType<Button>().Single(b=>Equals(b.Content,"Cancel job"));
            Assert.IsTrue(modalCancel.IsEffectivelyVisible&&modalCancel.IsEffectivelyEnabled);
            var modalScroll=progressWindow.GetVisualDescendants().OfType<ScrollViewer>().First();
            Assert.IsTrue(modalScroll.Extent.Width<=modalScroll.Viewport.Width+1,"Narrow dialog must not require horizontal scrolling");
            Save(progressWindow,"Profiling-progress-narrow");
            progressWindow.Width=460;Pump(600);
            unavailableReady.SetResult();Pump(600);
            Assert.IsTrue(ModalText("Rate not reported"));
            Assert.AreEqual("—",Metric("ProfilerRateValue").Text);
            Assert.IsTrue(ModalText("Last response: token usage not reported"));
            Assert.IsFalse(ModalText("Prompt processing:"));
            Save(progressWindow,"Profiling-progress-unavailable");
            PointerClick(progressWindow.GetVisualDescendants().OfType<Button>().Single(b => Equals(b.Content, "Cancel job")), progressWindow);
            Assert.IsFalse(wait.IsCompleted, "Cancel must wait for cleanup");
            Assert.IsTrue(progressWindow.IsVisible);
            Assert.IsTrue(progressWindow.GetVisualDescendants().OfType<TextBlock>().Any(t => t.Text == "Stopping safely…"));
            cleanup.SetResult();
            Pump(600);
            Assert.IsTrue(wait.IsCanceled);
            Assert.IsFalse(progressWindow.IsVisible);
            Assert.IsFalse(Find("Cancel job").IsEnabled);
            Assert.IsTrue(Find("Play").IsEnabled);
            // Selected-game revocation must not silently revoke an unrelated
            // approved game's control; the explicitly labeled global action
            // still revokes both. This fixture never uses a real phone grant.
            try
            {
                var type=typeof(MainWindow).GetNestedType("Grant",System.Reflection.BindingFlags.NonPublic)!;
                var other=entries.First(e=>e.Title.StartsWith("Neon Trail",StringComparison.Ordinal));
                object MakeGrant(HapticBridge.Core.Spatial.Game g)=>Activator.CreateInstance(type,["fixture-phone",g,
                    new HapticBridge.Audio.Wasapi.CompanionGameControl.Entry(g.Id,g.Title,"Ready",true)])!;
                var approved=Array.CreateInstance(type,2);
                approved.SetValue(MakeGrant(sample),0);approved.SetValue(MakeGrant(other),1);
                grantField.SetValue(host,approved);
                typeof(MainWindow).GetMethod("ConnectCatalog",flags)!.Invoke(host,null);
                Assert.AreEqual(2,HapticBridge.Audio.Wasapi.CompanionGameControl.GetCatalogForDevice!("fixture-phone").Count);
                Pump(650);
                var accessSection=page.GetVisualDescendants().OfType<Expander>().Single(e=>Equals(e.Header,"Paired phone access"));
                accessSection.BringIntoView();Pump();
                var accessToggle=accessSection.GetVisualDescendants().OfType<Avalonia.Controls.Primitives.ToggleButton>().First();
                if(!accessSection.IsExpanded)PointerClick(accessToggle,host);
                var revoke=Find("Revoke this game's phone access");Reveal(revoke);PointerClick(revoke,host);
                Assert.AreEqual(other.Id,HapticBridge.Audio.Wasapi.CompanionGameControl.GetCatalogForDevice!("fixture-phone").Single().Id);
                var all=Find("Revoke phone access for all games");Reveal(all);PointerClick(all,host);
                Assert.IsFalse(HapticBridge.Audio.Wasapi.CompanionGameControl.IsEnabledForDevice!("fixture-phone"));
            }
            finally
            {
                grantField.SetValue(host,previousGrants);
                HapticBridge.Audio.Wasapi.CompanionGameControl.Apply=oldApply;
                HapticBridge.Audio.Wasapi.CompanionGameControl.GetCatalogForDevice=oldCatalog;
                HapticBridge.Audio.Wasapi.CompanionGameControl.IsEnabledForDevice=oldAllowed;
            }
            if (!OperatingSystem.IsWindows())
            {
                Click("Install / repair AI profiling");
                Assert.IsTrue(page.GetVisualDescendants().OfType<TextBlock>().Any(t => t.Text?.Contains("requires Windows") == true));
                Save(games, "Installation-error-Linux");
            }
            Click("‹  All games");
            search.Text = "Night drive";
            Pump();
            Choose("Night drive (fixture)");
            Assert.IsFalse(Find("Play").IsEnabled);
            Save(games, "Unavailable-fixture");
            dashboard.ShowWirelessCommand.Execute(null);
            Pump();
            Assert.IsTrue(dashboard.IsWireless);
            Save(host, "Wireless");
            dashboard.ShowGamesCommand.Execute(null);
            Pump();
            Assert.IsTrue(dashboard.IsGames);
            Assert.IsFalse(Find("Play").IsEnabled, "Unavailable game retained across navigation");
            entries.Remove(sample);
            var fixtureSettings=Path.Combine((string)typeof(MainWindow).GetField("SpatialRoot",System.Reflection.BindingFlags.NonPublic|System.Reflection.BindingFlags.Static)!.GetValue(null)!, sample.Id+".settings");
            if(File.Exists(fixtureSettings))File.Delete(fixtureSettings);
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
            Assert.IsFalse(repeat.IsEnabled);
            Assert.IsTrue(stopButton.IsEnabled,"running lab can stop");
            for(int i=0;i<150 && !lab.GetVisualDescendants().OfType<TextBlock>().Any(t=>t.Text?.StartsWith("Preview PCM · L ")==true);i++)
            {Dispatcher.UIThread.RunJobs();Thread.Sleep(10);}
            Assert.IsTrue(lab.GetVisualDescendants().OfType<TextBlock>().Any(t=>t.Text?.StartsWith("Preview PCM · L ")==true),"runtime preview meters updated");
            using(var frame=lab.CaptureRenderedFrame()??throw new AssertFailedException("Spatial lab did not render"))
                frame.Save(Path.Combine(directory!,"SpatialLab-motion.png"));
            lab.Width = 380;
            ((App)Application.Current!).Appearance.Apply(HapticBridge.UI.Themes.ThemeChoice.Light);
            Save(lab, "SpatialLab-narrow-light");
            var bars = lab.GetVisualDescendants().OfType<ProgressBar>().ToArray();
            Assert.AreEqual(4, bars.Length);
            foreach (var bar in bars)
            {
                var meterGrid = (Grid)bar.Parent!;
                Assert.IsTrue(bar.Bounds.Width > 40 && bar.Bounds.Right <= meterGrid.Bounds.Width + 1, "Meter fits at narrow width");
            }
            buttons.First(b=>Equals(b.Content,"Stop")).RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
            Dispatcher.UIThread.RunJobs();
            Pump();
            Assert.IsTrue(repeat.IsEnabled);
            Assert.IsFalse(stopButton.IsEnabled);
            repeat.RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
            Pump();
            Assert.IsTrue(stopButton.IsEnabled);
            stopButton.RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
            Pump();
            var carrierPulse=buttons.First(b=>Equals(b.Content,"Test carrier pulse"));
            var spatialPulse=buttons.First(b=>Equals(b.Content,"Test spatial pulse"));
            carrierPulse.RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
            Assert.IsTrue(stopButton.IsEnabled);
            Assert.IsFalse(spatialPulse.IsEnabled);
            for(int i=0;i<120 && stopButton.IsEnabled;i++)
            {Dispatcher.UIThread.RunJobs();Thread.Sleep(10);}
            Assert.IsFalse(stopButton.IsEnabled,"bounded carrier pulse completed");
            Assert.IsTrue(lab.GetVisualDescendants().OfType<TextBlock>().Any(t=>t.Text?.Contains("Direct carrier PCM")==true));
            spatialPulse.RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
            for(int i=0;i<120 && stopButton.IsEnabled;i++)
            {Dispatcher.UIThread.RunJobs();Thread.Sleep(10);}
            Assert.IsFalse(stopButton.IsEnabled,"bounded spatial pulse completed");
            Assert.IsTrue(lab.GetVisualDescendants().OfType<TextBlock>().Any(t=>t.Text?.Contains("Spatial pulse checked in this session")==true));
            spatialPulse.BringIntoView();
            Pump();
            Save(lab, "SpatialLab-calibration");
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

    private sealed class HeadlessSetupFixture : IPcSetupService
    {
        // Synthetic dependency states exercise the actual UI; inspection is
        // Windows-specific and is deliberately not claimed on Linux.
        public IReadOnlyList<SetupComponent> Inspect() =>
        [
            new("viiper","VIIPER","0.1.9",false,ComponentState.Operational,"Fixture: last test passed"),
            new("usbip","USB/IP","0.9.7.7",false,ComponentState.Compatible,"Fixture: operation unverified"),
            new("apollo","Apollo","0.4.6",true,ComponentState.Missing,"Fixture: optional"),
            new("hidhide","HidHide","1.5.230",true,ComponentState.RepairRequired,"Fixture: repair required")
        ];
        public Task InstallAsync(IEnumerable<string> ids, IProgress<string> progress, CancellationToken token = default, bool repair = false)
            => throw new InvalidOperationException("The UI fixture must not install packages.");
    }

    private sealed class EmptyControllers : IControllerDetectionService
    {
        public ControllerDetectionResult DetectControllers() => new();
    }
}
