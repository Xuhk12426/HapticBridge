using System.IO;
using System.Net;
using System.Text.Json;
using Avalonia.Controls;
using Avalonia.Headless;
using Avalonia;
using Avalonia.Media.Imaging;
using Avalonia.Threading;
using HapticBridge.Core.Models;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Integrations.Apollo;
using HapticBridge.Integrations.DS4Windows;
using HapticBridge.Integrations.SoundSync;
using HapticBridge.Integrations.VIIPER;
using HapticBridge.Setup.Prerequisites;
using HapticBridge.Setup.Backups;
using HapticBridge.Setup.Engine;
using HapticBridge.Setup.HidHide;
using HapticBridge.UI;
using HapticBridge.UI.ViewModels;
using HapticBridge.UI.Views;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class SetupRepairTests
{
    private const string CableGuid = "{d2cdcc2f-4cc1-4b89-9c36-b986130c7f52}";
    private const string CableId = "{0.0.0.00000000}." + CableGuid;
    private const string CableName = "CABLE In 16 Ch (VB-Audio Virtual Cable)";
    private const string VaioName = "Voicemeeter Input (VB-Audio Voicemeeter VAIO)";
    private const string HidHideApplication = @"\Device\HarddiskVolume3\HapticBridge\HapticBridge.exe";
    private const string OtherHidHideApplication = @"\Device\HarddiskVolume3\Tools\DS4Windows.exe";

    [TestMethod]
    public async Task OneApplyRepairsFourComponentsAfterReadOnlyInspection()
    {
        string root = NewFixtureDirectory();
        string apolloPath = Path.Combine(root, "sunshine.conf");
        const string originalApollo = "# Keep this note\r\ngamepad = x360  # input\r\nencoder = nvenc\r\n";
        File.WriteAllText(apolloPath, originalApollo);

        string ds4Profiles = Directory.CreateDirectory(Path.Combine(root, "Profiles")).FullName;
        File.WriteAllText(Path.Combine(root, "Profiles.xml"), "<Settings><UseMoonlight>false</UseMoonlight><Custom>keep</Custom></Settings>");
        File.WriteAllText(Path.Combine(ds4Profiles, "Default.xml"), "<Profile><OutputContDevice>X360</OutputContDevice></Profile>");

        string soundSyncPath = Path.Combine(root, "settings_profile.json");
        File.WriteAllText(soundSyncPath, $$"""[{"DeviceId":"{{CableGuid}}","IsSelected":false,"Volume":0.4,"Delay":12}]""");
        var soundSync = new FixtureSoundSync(soundSyncPath);
        var voicemeeter = CreateVoicemeeter();
        voicemeeter.OnConfigureReferenceRouting = (a1, a2) =>
        {
            Assert.IsNull(a1, "An existing physical output must be preserved.");
            Assert.AreEqual(CableName, a2);
            SetMatchingRouting(voicemeeter.LiveState);
        };
        string backupsPath = Path.Combine(root, "backups");
        var engine = new SetupRepairEngine(new FixtureApollo(apolloPath), new FixtureDs4Windows(root),
            voicemeeter, soundSync, CreateAudio(), new ConfigurationBackupService(backupsPath));
        var viewModel = new SetupRepairViewModel(engine);

        await viewModel.CheckAsync();
        Assert.AreEqual("4 repairs available", viewModel.Summary);
        Assert.IsTrue(viewModel.ApplyCommand.CanExecute(null));
        Assert.AreEqual(originalApollo, File.ReadAllText(apolloPath));
        Assert.IsFalse(Directory.Exists(backupsPath));
        Assert.AreEqual(0, voicemeeter.BackupRequests);

        await viewModel.ApplyAsync();

        Assert.HasCount(4, viewModel.Items.Where(item => item.State == SetupRepairState.Verified).ToArray());
        Assert.AreEqual(4, Directory.GetFiles(backupsPath, "*.bak", SearchOption.AllDirectories).Length);
        Assert.HasCount(1, soundSync.ReadProfileDevices());
        Assert.IsTrue(soundSync.IsCableOutputConfigured(CableId));
        Assert.AreEqual(12.0, soundSync.ReadProfileDevices()[0].Delay);
        StringAssert.Contains(File.ReadAllText(apolloPath), "gamepad = ds4  # input");
        StringAssert.Contains(File.ReadAllText(apolloPath), "# Keep this note\r\n");
        StringAssert.Contains(File.ReadAllText(apolloPath), "encoder = nvenc");
        Assert.IsFalse(viewModel.ApplyCommand.CanExecute(null));

        await viewModel.CheckAsync();
        Assert.IsFalse(viewModel.ApplyCommand.CanExecute(null), "A second scan must avoid rewriting a configured system.");
    }

    [TestMethod]
    [DataRow(false)]
    [DataRow(true)]
    public void HidHideRepairChangesOnlyThisExecutableAndKeepsTheOriginalList(bool inverse)
    {
        string root = NewFixtureDirectory();
        var session = new HidHideFixture
        {
            IsInverse = inverse,
            Applications = inverse ? [OtherHidHideApplication, HidHideApplication] : [OtherHidHideApplication]
        };
        string[] original = session.Applications;
        var backups = new ConfigurationBackupService(root);
        var hidHide = CreateHidHide(backups, session);
        var voicemeeter = CreateVoicemeeter();
        var engine = new SetupRepairEngine(new FixtureApollo(), new FixtureDs4Windows(), voicemeeter,
            new FixtureSoundSync(), CreateAudio(), backups, hidHide);

        var plan = engine.Inspect();
        Assert.IsTrue(plan.HasHidHideRepair);
        Assert.AreEqual(0, session.Writes);
        Assert.IsEmpty(Directory.GetFiles(root));

        var item = engine.Apply(plan, onlyHidHide: true).Single(row => row.Component == "HidHide");
        Assert.AreEqual(SetupRepairState.Verified, item.State);
        Assert.AreEqual(1, session.Writes);
        Assert.AreEqual(0, voicemeeter.ReferenceRoutingRequests, "The dedicated action must leave other repairs pending.");
        CollectionAssert.AreEqual(inverse ? new[] { OtherHidHideApplication } : new[] { OtherHidHideApplication, HidHideApplication },
            session.Applications);
        using var saved = JsonDocument.Parse(File.ReadAllText(item.BackupPaths));
        CollectionAssert.AreEqual(original, saved.RootElement.GetProperty("Applications").Deserialize<string[]>());
        Assert.IsFalse(engine.Inspect().HasHidHideRepair);
        engine.Apply(plan, onlyHidHide: true);
        Assert.AreEqual(1, session.Writes, "Reapplying an approved repair must be idempotent.");
    }

    [TestMethod]
    public void HidHideRefusesAChangedModeAndRequiresABackupBeforeWriting()
    {
        string root = NewFixtureDirectory();
        var session = new HidHideFixture { IsInverse = true, Applications = [HidHideApplication] };
        var hidHide = CreateHidHide(new ConfigurationBackupService(root), session);

        Assert.ThrowsExactly<IOException>(() => hidHide.AllowAccess(approvedInverse: false));
        Assert.AreEqual(0, session.Writes);

        string invalidBackupRoot = Path.Combine(root, "file-at-backup-root");
        File.WriteAllText(invalidBackupRoot, "");
        hidHide = CreateHidHide(new ConfigurationBackupService(invalidBackupRoot), session);
        Assert.ThrowsExactly<IOException>(() => hidHide.AllowAccess(approvedInverse: true));
        Assert.AreEqual(0, session.Writes);
    }

    [TestMethod]
    public void HidHideReadbackMustRetainOtherApplications()
    {
        var session = new HidHideFixture { Applications = [OtherHidHideApplication], DropOtherEntriesOnWrite = true };
        var hidHide = CreateHidHide(new ConfigurationBackupService(NewFixtureDirectory()), session);

        var result = hidHide.AllowAccess(approvedInverse: false);
        Assert.IsFalse(result.Verified);
        Assert.IsTrue(File.Exists(result.BackupPath));
    }

    private static HidHideAccessService CreateHidHide(ConfigurationBackupService backups, HidHideFixture session) =>
        new(backups, @"C:\HapticBridge\HapticBridge.exe", () => session, () => HidHideApplication);

    private sealed class HidHideFixture : IHidHideSession
    {
        public bool IsHidingEnabled => true;
        public bool IsInverse { get; init; }
        public string[] Applications { get; set; } = [];
        public bool DropOtherEntriesOnWrite { get; init; }
        public int Writes { get; private set; }
        public string[] ReadApplications() => Applications;
        public void WriteApplications(string[] applications)
        {
            Writes++;
            Applications = DropOtherEntriesOnWrite ? [HidHideApplication] : applications;
        }
        public void Dispose() { }
    }

    [TestMethod]
    public void FailedBackupPreventsRoutingWrites()
    {
        var voicemeeter = CreateVoicemeeter();
        voicemeeter.BackupSucceeds = false;
        var engine = CreateEngine(CreateAudio(), voicemeeter);

        var result = engine.Apply(engine.Inspect()).Single(item => item.Component == "Voicemeeter Banana");

        Assert.AreEqual(SetupRepairState.NeedsAttention, result.State);
        StringAssert.Contains(result.Detail, "backup could not be saved");
        Assert.AreEqual(1, voicemeeter.BackupRequests);
        Assert.AreEqual(0, voicemeeter.ReferenceRoutingRequests);
    }

    [TestMethod]
    public void ChangedEndpointRequiresAnotherReviewAndDoesNotWrite()
    {
        var voicemeeter = CreateVoicemeeter();
        var audio = CreateAudio();
        var engine = CreateEngine(audio, voicemeeter);
        var plan = engine.Inspect();
        Assert.AreEqual(1, plan.ChangeCount);

        audio.RenderEndpoints.Single(endpoint => endpoint.EndpointType == AudioEndpointType.VirtualCable).Id = "replacement-cable";
        var result = engine.Apply(plan).Single(item => item.Component == "Voicemeeter Banana");

        Assert.AreEqual(SetupRepairState.NeedsAttention, result.State);
        StringAssert.Contains(result.Detail, "target or a prerequisite changed");
        Assert.AreEqual(0, voicemeeter.BackupRequests);
        Assert.AreEqual(0, voicemeeter.ReferenceRoutingRequests);
    }

    [TestMethod]
    public void StoppedBananaStartsOnlyDuringApplyAndKeepsACorrectRoute()
    {
        var voicemeeter = CreateVoicemeeter();
        voicemeeter.IsRunning = false;
        voicemeeter.CanLaunchBanana = true;
        int launches = 0;
        voicemeeter.OnLaunch = () =>
        {
            launches++;
            voicemeeter.IsRunning = true;
            SetMatchingRouting(voicemeeter.LiveState);
        };
        var engine = CreateEngine(CreateAudio(), voicemeeter);

        var plan = engine.Inspect();
        Assert.AreEqual(1, plan.ChangeCount);
        Assert.AreEqual(0, launches);
        var result = engine.Apply(plan).Single(item => item.Component == "Voicemeeter Banana");

        Assert.AreEqual(1, launches);
        Assert.AreEqual(SetupRepairState.Verified, result.State);
        Assert.AreEqual(0, voicemeeter.ReferenceRoutingRequests);
    }

    [TestMethod]
    public void AmbiguousCableAndRunningProfileEditorBlockTheirRepairs()
    {
        var audio = CreateAudio();
        audio.RenderEndpoints.Add(new AudioEndpointModel
            { Id = "second-cable", FriendlyName = CableName, IsActive = true, EndpointType = AudioEndpointType.VirtualCable });
        var voicemeeter = CreateVoicemeeter();
        var plan = CreateEngine(audio, voicemeeter).Inspect();
        Assert.AreEqual(0, plan.ChangeCount);

        string root = NewFixtureDirectory();
        Directory.CreateDirectory(Path.Combine(root, "Profiles"));
        File.WriteAllText(Path.Combine(root, "Profiles.xml"), "<Settings/>");
        File.WriteAllText(Path.Combine(root, "Profiles", "Default.xml"), "<Profile/>");
        var ds4 = new FixtureDs4Windows(root, running: true);
        var engine = new SetupRepairEngine(new FixtureApollo(), ds4, voicemeeter,
            new FixtureSoundSync(), audio, new ConfigurationBackupService(Path.Combine(root, "backups")));
        var ds4Item = engine.Inspect().Items.Single(item => item.Component == "DS4Windows");
        Assert.AreEqual(SetupRepairState.NeedsAttention, ds4Item.State);
        StringAssert.Contains(ds4Item.Detail, "Close DS4Windows");
    }

    [STATestMethod]
    public void WindowsLoadWithTheirBindings()
    {
        AppBuilder.Configure<App>().UseSkia().UseHeadless(new AvaloniaHeadlessPlatformOptions
            { UseHeadlessDrawing = false }).SetupWithoutStarting();
        var app = (App)Application.Current!;
        var model = new SetupRepairViewModel(CreateEngine(CreateAudio(), CreateVoicemeeter()));
        var window = new SetupRepairWindow(model);
        try
        {
            window.ApplyTemplate();
            var button = window.FindControl<Control>("ApplyRepairsButton") as Button;
            Assert.IsNotNull(button);
            Assert.AreEqual("Apply repairs", button.Content);
            Assert.AreSame(model.ApplyCommand, button.Command);
            Assert.IsFalse(button.Command!.CanExecute(null), "Apply must wait for read-only inspection.");
        }
        finally
        {
            window.Close();
        }

        var installer = new PrerequisiteInstaller(_ => (PrerequisiteState.Missing, null),
            (_, _, _, _) => throw new InvalidOperationException("The window must never install on load."));
        var wizard = new PrerequisitesViewModel(installer, SetupRoute.ExternalTools, new FixtureSoundSync());
        var prerequisites = new PrerequisitesWindow(wizard);
        try
        {
            prerequisites.ApplyTemplate();
            var install = prerequisites.FindControl<Control>("InstallMissingButton") as Button;
            Assert.IsNotNull(install);
            Assert.AreEqual("Set up External tools", prerequisites.Title);
            Assert.AreSame(wizard.InstallCommand, install.Command);
            Assert.IsFalse(install.Command!.CanExecute(null), "Install must wait until the prerequisite list is displayed.");
        }
        finally
        {
            prerequisites.Close();
        }

        var controller = new ControllerSessionViewModel(() => false, () => false, (_, _) => throw new InvalidOperationException());
        var tests = new NativeTestViewModel(CreateAudio(), () => false, controller);
        var testWindow = new NativeTestWindow(tests);
        try
        {
            testWindow.ApplyTemplate();
            var startAudio = testWindow.FindControl<Control>("StartAudioButton") as Button;
            var startController = testWindow.FindControl<Control>("StartControllerButton") as Button;
            Assert.IsNotNull(startAudio);
            Assert.IsNotNull(startController);
            Assert.AreEqual("Enable DualSense haptics", startController.Content);
            Assert.AreSame(tests.StartAudioCommand, startAudio.Command);
            Assert.AreSame(controller.StartCommand, startController.Command);
            Assert.IsFalse(startAudio.Command!.CanExecute(null), "The audio test needs selected endpoints.");
        }
        finally
        {
            testWindow.Close();
        }

        var apollo = new ApolloSettingsViewModel(
            () => Task.FromResult(new ApolloHostStatus(new Uri("https://localhost:47990/"), ApolloAudioMode.Available, true)), _ => { });
        var host = new ApolloHostStatus(new Uri("https://localhost:47990/"), ApolloAudioMode.Available, true);
        using (var client = new ApolloAdminClient(new System.Net.Http.HttpClient()))
        {
            var apolloWindow = new ApolloManagementWindow(client, host, ApolloManagementPage.Devices,
                () => Task.FromResult(true));
            try
            {
                Assert.IsInstanceOfType<TextBox>(apolloWindow.FindControl<Control>("Password")!);
                Assert.IsInstanceOfType<ListBox>(apolloWindow.FindControl<Control>("DeviceList")!);
            }
            finally { apolloWindow.Close(); }
        }
        var dashboard = ReadinessTests.CreateDashboard(CreateAudio(), CreateVoicemeeter(), controller: controller, apollo: apollo);
        var mainWindow = new MainWindow(dashboard);
        try
        {
            mainWindow.Show();
            Dispatcher.UIThread.RunJobs();
              var logo = mainWindow.FindControl<Control>("BrandLogo") as Image;
              Assert.IsNotNull(logo?.Source, "The official logo must resolve from the application resources.");
              Assert.IsInstanceOfType<Bitmap>(logo.Source);
              var logoBitmap = (Bitmap)logo.Source;
              Assert.IsTrue(logoBitmap.PixelSize.Width >= 96 && logoBitmap.PixelSize.Height >= 96,
                  "The logo must have enough pixels for 200% DPI at its displayed size.");
              Assert.AreEqual(Avalonia.Media.Stretch.Uniform, logo.Stretch);
              Assert.AreEqual(Avalonia.Media.Imaging.BitmapInterpolationMode.HighQuality,
                  Avalonia.Media.RenderOptions.GetBitmapInterpolationMode(logo));
            var picker = mainWindow.FindControl<Control>("ListeningDevicePicker") as ComboBox;
            var volume = mainWindow.FindControl<Control>("ListeningVolumeSlider") as Slider;
            var hidHide = mainWindow.FindControl<Control>("DashboardHidHideButton") as Button;
            var hapticsTab = mainWindow.FindControl<Control>("NativePathButton") as Button;
            var nativeSetup = mainWindow.FindControl<Control>("NativePrerequisitesButton") as Button;
            var externalSetup = mainWindow.FindControl<Control>("ExternalPrerequisitesButton") as Button;
            var apolloTab = mainWindow.FindControl<Control>("ApolloTabButton") as Button;
            var apolloMode = mainWindow.FindControl<Control>("ApolloAudioModeButton") as Button;
            var apolloWebUi = mainWindow.FindControl<Control>("ApolloWebUiButton") as Button;
            var connect = mainWindow.FindControl<Control>("ConnectDualSenseButton") as Button;
            var disconnect = mainWindow.FindControl<Control>("DisconnectDualSenseButton") as Button;
            var pulseTrail = mainWindow.FindControl<Control>("StartPulseTrailButton") as Button;
            var beat = mainWindow.FindControl<Control>("PlayDualSenseBeatButton") as Button;
            Assert.IsNotNull(picker);
            Assert.IsNotNull(volume);
            Assert.IsNotNull(hidHide);
            Assert.IsNotNull(hapticsTab);
            Assert.IsNotNull(nativeSetup);
            Assert.IsNotNull(externalSetup);
            Assert.IsNotNull(apolloTab);
            Assert.IsNotNull(apolloMode);
            Assert.IsNotNull(apolloWebUi);
            Assert.IsNotNull(connect);
            Assert.IsNotNull(disconnect);
            Assert.IsNotNull(pulseTrail);
            Assert.IsNotNull(beat);
            Assert.AreEqual("Stream haptics", Avalonia.Automation.AutomationProperties.GetName(hapticsTab));
            Assert.AreEqual("Remote play", Avalonia.Automation.AutomationProperties.GetName(apolloTab));
            Assert.AreSame(dashboard.ShowNativeCommand, hapticsTab.Command);
            Assert.AreSame(dashboard.OpenPrerequisitesCommand, nativeSetup.Command);
            Assert.AreSame(dashboard.OpenPrerequisitesCommand, externalSetup.Command);
            SetupRoute? route = null;
            dashboard.RequestOpenPrerequisites += selected => route = selected;
            dashboard.OpenPrerequisitesCommand.Execute(null);
            Assert.AreEqual(SetupRoute.DualSenseHaptics, route, "The Apollo page checks the primary route.");
            Assert.AreEqual("Enable DualSense haptics", connect.Content);
            Assert.AreSame(controller.StartCommand, connect.Command);
            Assert.AreEqual("Disable haptics", disconnect.Content);
            Assert.AreSame(controller.StopCommand, disconnect.Command);
            StringAssert.Contains(controller.Status, "virtual DualSense");
            Assert.AreSame(dashboard.Testing.StartChallengeCommand, pulseTrail.Command);
            Assert.AreSame(dashboard.Testing.PlayDualSenseCommand, beat.Command);
            Assert.IsFalse(pulseTrail.Command!.CanExecute(null), "Pulse Trail requires a virtual DualSense session.");
            Assert.IsFalse(beat.Command!.CanExecute(null), "The beat requires a virtual DualSense session.");
            Assert.AreEqual(10, dashboard.Testing.CueCount);
            CollectionAssert.AreEqual(new[] { "A → × Cross", "B → ○ Circle", "X → □ Square", "Y → △ Triangle" },
                dashboard.Testing.FaceButtonGuide.ToArray());
            Assert.AreSame(dashboard.RepairHidHideCommand, hidHide.Command);
            Assert.AreSame(dashboard.PhysicalAudioDevices, picker.ItemsSource);
            Assert.AreEqual(dashboard.SelectedAudioDevice, picker.SelectedItem);
            volume.SetCurrentValue(Slider.ValueProperty, 43d);
            Assert.AreEqual(0, dashboard.ListeningVolume, "Unconfirmed endpoints reject volume changes.");
            Assert.IsFalse(volume.IsEnabled, "A confirmed output is required.");
            Assert.AreSame(dashboard.ShowApolloCommand, apolloTab.Command);
            Assert.AreSame(apollo.OpenModeSettingsCommand, apolloMode.Command);
            Assert.AreSame(apollo.OpenWebUiCommand, apolloWebUi.Command);
            Assert.IsTrue(dashboard.IsApollo);
            Assert.IsFalse(apolloTab.Command.CanExecute(null), "Apollo is the initial tab.");
            Assert.IsTrue(dashboard.UsesExternalTools, "Opening Apollo settings must preserve the audio route.");
            var network = mainWindow.FindControl<ComboBox>("NetworkMethod")!;
            network.SelectedIndex = 1;
            Assert.AreEqual(ApolloConnectionMode.LocalNetwork, apollo.ConnectionMode);
            network.SelectedIndex = 0;
            Assert.IsTrue(apollo.UsesHotspot);
            var wirelessTab = (Button)mainWindow.FindControl<Control>("WirelessTabButton")!;
            Assert.AreSame(dashboard.ShowWirelessCommand, wirelessTab.Command);
            var tabCenter = wirelessTab.TranslatePoint(new Point(wirelessTab.Bounds.Width / 2,
                wirelessTab.Bounds.Height / 2), mainWindow)!.Value;
            mainWindow.MouseDown(tabCenter, Avalonia.Input.MouseButton.Left);
            mainWindow.MouseUp(tabCenter, Avalonia.Input.MouseButton.Left);
            Dispatcher.UIThread.RunJobs();
            Assert.IsTrue(dashboard.IsWireless);
            Assert.AreEqual("Wireless", mainWindow.FindControl<TextBlock>("PageTitle")!.Text);
            WaitForTransition(mainWindow);
            Assert.IsTrue(dashboard.UsesExternalTools, "Opening wireless status must preserve the current PC audio route.");
            var wireless = (DualSenseWirelessPanel)mainWindow.FindControl<Control>("WirelessPanel")!;
            var interfaces = (ComboBox)wireless.FindControl<Control>("AddressPicker")!;
            var lan = IPAddress.Parse("192.168.1.20");
            var hotspot = IPAddress.Parse("172.26.81.1");
            wireless.SetAddressOptions([lan]);
            Assert.IsFalse(interfaces.Items.Contains(hotspot));
            wireless.SetAddressOptions([lan, hotspot]);
            Assert.IsTrue(interfaces.Items.Contains(hotspot));
            interfaces.SelectedItem = hotspot;
            wireless.SetAddressOptions([hotspot, lan]);
            Assert.AreEqual(hotspot, interfaces.SelectedItem);
            wireless.SetAddressOptions([lan]);
            Assert.AreEqual(0, interfaces.SelectedIndex);
            PreviewWireless(mainWindow, wireless);
            Navigate(DashboardViewModel.DashboardPage.Testing);
            Assert.IsTrue(dashboard.IsTesting);
            var panel = (ControllerTestPanel)mainWindow.FindControl<Control>("ControllerTester")!;
            mainWindow.MouseMove(new Point(0, 0));
            PreviewControllerTester(mainWindow, panel);
            var timing = mainWindow.FindControl<RadioButton>("TimingChoice")!;
            var pos = timing.TranslatePoint(new Point(timing.Bounds.Width / 2, timing.Bounds.Height / 2), mainWindow)!.Value;
            mainWindow.MouseDown(pos, Avalonia.Input.MouseButton.Left);
            mainWindow.MouseUp(pos, Avalonia.Input.MouseButton.Left);
            Assert.IsTrue(timing.IsChecked);
            Dispatcher.UIThread.RunJobs();
            Assert.IsTrue(mainWindow.FindControl<Button>("LatencyStart")!.IsEffectivelyVisible);
            Assert.IsFalse(panel.IsEffectivelyVisible);
            RenderWindowPreview(mainWindow, "latency", 960, 720);
            mainWindow.FindControl<RadioButton>("PlaybackChoice")!.IsChecked = true;
            Assert.IsTrue(pulseTrail.IsEffectivelyVisible);
            Assert.IsTrue(volume.IsEffectivelyVisible);
            mainWindow.FindControl<RadioButton>("PadChoice")!.IsChecked = true;
            dashboard.SetWirelessOwnership(true);
            Assert.IsFalse(controller.StartCommand.CanExecute(null));
            Assert.IsTrue(dashboard.OpenDiagnosticsCommand.CanExecute(null));
            Navigate(DashboardViewModel.DashboardPage.Apollo);
            Assert.IsTrue(dashboard.LegacyOwnershipNoticeVisible);
            Assert.IsFalse(apolloMode.IsEffectivelyEnabled);
            Assert.IsTrue(dashboard.ShowTestingCommand.CanExecute(null));
            RenderWindowPreview(mainWindow, "remote-play-wireless-active", 760, 640);
            RenderWindowPreview(mainWindow, "remote-play-wireless-active-compact", 600, 500);
            dashboard.SetWirelessOwnership(false);
            Assert.IsFalse(dashboard.LegacyOwnershipNoticeVisible);
            Assert.IsTrue(controller.StartCommand.CanExecute(null));

              if (!string.IsNullOrWhiteSpace(Environment.GetEnvironmentVariable("HB_TEST_SCREENSHOTS")))
              {
                  mainWindow.MouseMove(new Point(0, 0));
                  app.Appearance.Apply();
                  RenderWindowPreview(mainWindow, "windows-after-rendered", 1040, 760);
                  app.Appearance.Apply(HapticBridge.UI.Themes.ThemeChoice.Light);
                  RenderWindowPreview(mainWindow, "remote-light", 1040, 760);
                  app.Appearance.Apply();
              }

              void Navigate(DashboardViewModel.DashboardPage destination)
            {
                var oldContext = SynchronizationContext.Current;
                SynchronizationContext.SetSynchronizationContext(new AvaloniaSynchronizationContext());
                try
                {
                    Task navigation = dashboard.SwitchPageAsync(destination);
                    var frame = new DispatcherFrame();
                    _ = navigation.ContinueWith(_ => Dispatcher.UIThread.Post(
                        new Action(() => frame.Continue = false)), TaskScheduler.Default);
                    Dispatcher.UIThread.PushFrame(frame);
                    navigation.GetAwaiter().GetResult();
                }
                finally { SynchronizationContext.SetSynchronizationContext(oldContext); }
            }
        }
        finally
        {
            mainWindow.Close();
        }
    }

    private static void PreviewWireless(MainWindow window, DualSenseWirelessPanel panel)
    {
        var waiting = new WirelessTestStatus(true, false, true, false, false, false, 0, 0, false, null);
        var paired = waiting with { Paired = true, VirtualReady = true };
        var active = paired with { Physical = true, Listening = true };
        var headline = (TextBlock)panel.FindControl<Control>("ConnectionHeadline")!;
        panel.RenderStatus(new(default, WirelessMode.Standalone));
        Assert.AreEqual("Wireless paused", headline.Text);
        RenderWindowPreview(window, "wireless-paused", 760, 640);
        panel.RenderStatus(new(waiting, WirelessMode.Standalone));
        Assert.AreEqual("Ready to pair", headline.Text);
        RenderWindowPreview(window, "wireless-ready-to-pair", 1040, 760);
        panel.RenderStatus(new(paired, WirelessMode.Standalone, "Vivo S7e (simulated)", "192.168.1.25"));
        Assert.AreEqual("Phone connected", headline.Text);
        RenderWindowPreview(window, "wireless-waiting-for-controller", 760, 640);
        panel.RenderStatus(new(active, WirelessMode.Standalone, "Vivo S7e (simulated)", "192.168.1.25", Capturing: true));
        Assert.AreEqual("Controller ready", headline.Text);
        RenderWindowPreview(window, "wireless-connected", 760, 640);
        RenderWindowPreview(window, "wireless-compact", 600, 500);
        var xl = new WirelessControllerMetadata(true, true, false, false, 100, ArtemisSessionStage.Standalone,
            0x1532, 0x0729, "Razer", "Gamepad", "USB", "Experimental F", null) { SensaHdSupported = true };
        panel.RenderStatus(new(active, WirelessMode.Standalone, Capturing: true, Controller: xl));
        Assert.AreEqual("Razer Kishi V3 Pro XL", ((TextBlock)panel.FindControl<Control>("PhysicalName")!).Text);
        var feedback = (TextBlock)panel.FindControl<Control>("FeedbackStep")!;
        StringAssert.Contains(feedback.Text, "Check haptics");
        panel.RenderStatus(new(active, WirelessMode.Standalone, Capturing: true,
            Controller: xl with { SensaHdInitialized = true }));
        StringAssert.Contains(feedback.Text, "initialized");
        StringAssert.Contains(((TextBlock)panel.FindControl<Control>("HapticStatus")!).Text, "acknowledged");
        RenderWindowPreview(window, "wireless-xl-experimental", 952, 720);
        panel.RenderStatus(new(paired with { Independent = false }, WirelessMode.ApolloCompatibility));
        Assert.AreEqual("Handled by Apollo / Artemis", ((TextBlock)panel.FindControl<Control>("PhysicalStatus")!).Text);
    }

    private static void PreviewControllerTester(MainWindow window, ControllerTestPanel panel)
    {
        var state = new ControllerTestDisplayState();
        long now = System.Diagnostics.Stopwatch.GetTimestamp();
        for (int i = 0; i < 30; i++)
        {
            double position = i / 29.0;
            var report = DualSenseDiagnosticReport.Neutral with
            {
                Buttons = 0x24320, Hat = 1, LeftX = 55, LeftY = 170, RightX = 224, RightY = 60,
                LeftTrigger = 85, RightTrigger = 222,
                First = new(true, 7, (ushort)(130 + 880 * position), (ushort)(300 + 90 * Math.Sin(position * 6))),
                Second = new(true, 12, (ushort)(1770 - 620 * position), (ushort)(890 - 260 * position)),
                Gyroscope = new(5600, -2160, 340), Accelerometer = new(1900, -4600, 8192)
            };
            state.Update(ControllerTestSource.Generated, report,
                now - (29 - i) * System.Diagnostics.Stopwatch.Frequency / 80);
        }
        var active = new WirelessTestStatus(true, true, true, true, true, true, 13500, 22000, true, null);
        var latest = (DualSenseDrawing)panel.FindControl<Control>("Drawing")!;
        var haptics = (WrapPanel)panel.FindControl<Control>("HapticActions")!;
        panel.RenderSample(state, active, now);
        Assert.IsTrue(haptics.IsEnabled);
        Assert.AreEqual(ControllerTestSource.Generated, latest.Frame.Source);
        Assert.IsTrue(latest.Frame.Segments > 0);
        var source = (TextBlock)panel.FindControl<Control>("Source")!;
        Assert.IsTrue(source.Text.Contains("Report sent to VIIPER"));
        source.Text = "Simulated input · generated VIIPER report";
        Dispatcher.UIThread.RunJobs();
        RenderWindowPreview(window, "testing-connected", 1040, 800);
        RenderWindowPreview(window, "testing-connected-compact", 600, 500);
        Assert.IsTrue(panel.Bounds.Width > 400);
        Assert.IsTrue(latest.Bounds.Width > 180 && latest.Bounds.Height > 155);

        panel.RenderSample(state, active with { Physical = false, Generating = false, LeftPeak = 0, RightPeak = 0 }, now);
        Assert.IsFalse(haptics.IsEnabled, "Phone authentication alone does not enable controller tests.");
        Assert.AreEqual(ControllerTestSource.None, latest.Frame.Source);
        Assert.AreEqual(DualSenseDiagnosticReport.Neutral, latest.Frame.Report);
        Assert.AreEqual(0, latest.Frame.Segments);
        Assert.AreEqual("Motion unavailable", ((TextBlock)panel.FindControl<Control>("MotionStatus")!).Text);
        panel.RenderSample(state, default, now);
        Assert.AreEqual("Controller not connected", source.Text);
        Dispatcher.UIThread.RunJobs();
        RenderWindowPreview(window, "testing-disconnected", 1040, 800);
        var theme = ((App)Application.Current!).Appearance;
        try
        {
            theme.Apply(HapticBridge.UI.Themes.ThemeChoice.Light);
            RenderWindowPreview(window, "studio-light", 1040, 800);
        }
        finally { theme.Apply(); }

        state.Update(ControllerTestSource.WindowsHid, DualSenseDiagnosticReport.Neutral, now);
        panel.RenderSample(state, default, now);
        Assert.AreEqual("Source · Windows HID readback", source.Text);
    }

    private static void WaitForTransition(MainWindow window)
    {
        var clock = System.Diagnostics.Stopwatch.StartNew();
        while (!window.PageTransition.IsCompleted && clock.ElapsedMilliseconds < 1500)
        {
            AvaloniaHeadlessPlatform.ForceRenderTimerTick(1);
            Dispatcher.UIThread.RunJobs();
            Thread.Sleep(8);
        }
        Assert.IsTrue(window.PageTransition.IsCompletedSuccessfully, "Navigation should settle after the final input.");
        Assert.AreEqual(1d, window.FindControl<StackPanel>("PageBody")!.Opacity, .001);
    }

    private static void RenderWindowPreview(MainWindow window, string name, int width, int height)
    {
        WaitForTransition(window);
        var root = (Panel)window.Content!;
        var size = new Size(width, height);
        window.Width = width;
        window.Height = height;
        Dispatcher.UIThread.RunJobs();
        window.UpdateLayout();
        root.Measure(size);
        root.Arrange(new Rect(size));
        Assert.AreEqual(width < 880, window.FindControl<Border>("Rail")!.Classes.Contains("compact"));
        var refresh = window.FindControl<Button>("RefreshButton")!;
        Assert.AreEqual(new Thickness(1), refresh.BorderThickness);
        Assert.IsNotNull(refresh.BorderBrush);
        var folder = Environment.GetEnvironmentVariable("HB_TEST_SCREENSHOTS");
        if (string.IsNullOrWhiteSpace(folder)) return;
        Directory.CreateDirectory(folder);
        root.Background = (Avalonia.Media.IBrush)Application.Current!.Resources["BgBrush"]!;
        using var bitmap = new RenderTargetBitmap(new PixelSize(width, height));
        bitmap.Render(window);
        bitmap.Save(Path.Combine(folder, name + ".png"));
    }

    private static string NewFixtureDirectory() => Directory.CreateTempSubdirectory("HapticBridge-setup-").FullName;

    private static SetupRepairEngine CreateEngine(MockAudioEndpointService audio, MockVoicemeeterManager voicemeeter) =>
        new(new FixtureApollo(), new FixtureDs4Windows(), voicemeeter, new FixtureSoundSync(),
            audio, new ConfigurationBackupService(Path.Combine(NewFixtureDirectory(), "backups")));

    private static MockVoicemeeterManager CreateVoicemeeter() => new()
    {
        IsRunning = true,
        LiveState = new VoicemeeterRoutingState
        {
            IsConnected = true, VoicemeeterType = 2, HasReferenceParameters = true, HasOutputDeviceNames = true,
            PhysicalOutA1Device = "Existing ASIO"
        }
    };

    private static void SetMatchingRouting(VoicemeeterRoutingState routing)
    {
        routing.StripVaioA1 = true;
        routing.StripVaioA2 = true;
        routing.BusA2Composite = true;
        routing.PatchCompositeCh1 = 11;
        routing.PatchCompositeCh2 = 12;
        routing.PhysicalOutA2Device = CableName;
    }

    private static MockAudioEndpointService CreateAudio()
    {
        var audio = new MockAudioEndpointService();
        audio.RenderEndpoints.AddRange([
            new AudioEndpointModel { Id = CableId, FriendlyName = CableName, IsActive = true, EndpointType = AudioEndpointType.VirtualCable },
            new AudioEndpointModel { Id = "vaio", FriendlyName = VaioName, IsActive = true, EndpointType = AudioEndpointType.VoicemeeterVAIO },
            new AudioEndpointModel { Id = "speakers", FriendlyName = "Speakers", IsActive = true, IsDefault = true }
        ]);
        return audio;
    }

    private sealed class FixtureApollo(string path = "") : ApolloIntegration
    {
        public override string ConfigurationPath => path;
        public override bool IsInstalled => path.Length > 0;
        public override bool IsRunning => IsInstalled;
    }

    private sealed class FixtureDs4Windows(string path = "", bool running = false) : DS4WindowsIntegration
    {
        public override string ConfigurationDirectory => path;
        public override bool IsInstalled => path.Length > 0;
        public override bool IsRunning => running;
        public override bool IsViiperRunning => false;
    }

    private sealed class FixtureSoundSync(string path = "") : SoundSyncIntegration
    {
        public override string ProfilePath => path;
        public override bool IsInstalled => path.Length > 0;
        public override bool IsRunning => false;
    }
}
