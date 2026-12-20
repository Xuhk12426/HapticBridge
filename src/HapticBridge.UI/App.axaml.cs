using System.Diagnostics;
using System.IO;
using System.Reflection;
using Avalonia.Markup.Xaml;
using HapticBridge.Audio.Services;
using HapticBridge.Audio.Voicemeeter;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Core;
using HapticBridge.Integrations.Apollo;
using HapticBridge.Integrations.Components;
using HapticBridge.Integrations.Controllers;
using HapticBridge.Integrations.DS4Windows;
using HapticBridge.Integrations.SoundSync;
using HapticBridge.Integrations.VIIPER;
using HapticBridge.Setup.Backups;
using HapticBridge.Setup.Diagnostics;
using HapticBridge.Setup.Engine;
using HapticBridge.Setup.HidHide;
using HapticBridge.Setup.Updates;
using HapticBridge.Setup.Prerequisites;
using HapticBridge.UI.ViewModels;
using HapticBridge.UI.Views;
using HapticBridge.UI.Themes;
using Microsoft.Win32;

namespace HapticBridge.UI;

public partial class App : Application
{
    internal Appearance Appearance { get; } = new();

    internal static int MainEntry(string[] args)
    {
        if (args is [SelfUpdateService.ApplyCommand])
            return UpdateInstaller.ApplyFromStateAsync(AppContext.BaseDirectory.TrimEnd('\\', '/'),
                SelfUpdateService.DefaultUpdateRoot).GetAwaiter().GetResult() ? 0 : 1;
        if (args is [ApolloDs4Setup.Command]) return ApolloDs4Setup.RunHelper(restart: false);
        if (args is [ApolloDs4Setup.RestartCommand]) return ApolloDs4Setup.RunHelper(restart: true);
        return BuildAvaloniaApp().StartWithClassicDesktopLifetime(args);
    }

    internal static AppBuilder BuildAvaloniaApp() => AppBuilder.Configure<App>().UseWin32()
        .With(new Win32PlatformOptions { RenderingMode = [Win32RenderingMode.AngleEgl, Win32RenderingMode.Software] })
        .UseSkia().UseHarfBuzz().LogToTrace();
    internal static Window? Main => (Current?.ApplicationLifetime as IClassicDesktopStyleApplicationLifetime)?.MainWindow;
    public override void Initialize()
    {
        AvaloniaXamlLoader.Load(this);
        Appearance.Apply();
    }

    public override void OnFrameworkInitializationCompleted()
    {
        base.OnFrameworkInitializationCompleted();
        if (ApplicationLifetime is not IClassicDesktopStyleApplicationLifetime desktop) return;
        SystemEvents.UserPreferenceChanged += WindowsPreferenceChanged;
        desktop.Exit += (_, _) => SystemEvents.UserPreferenceChanged -= WindowsPreferenceChanged;

        // 1. Initialize services
        var audioService = new WindowsAudioEndpointService();
        var stereoPlayback = new WasapiStereoPlayback();
        var voicemeeterManager = new VoicemeeterManager();
        var apolloIntegration = new ApolloIntegration();
        var ds4Integration = new DS4WindowsIntegration();
        var soundSyncIntegration = new SoundSyncIntegration();

        var controllerService = new ControllerDetectionService(audioService);
        var componentService = new ComponentDetectionService(
            apolloIntegration,
            ds4Integration,
            voicemeeterManager,
            audioService,
            soundSyncIntegration);

        var backupService = new ConfigurationBackupService();
        var setupEngine = new SetupRepairEngine(
            apolloIntegration,
            ds4Integration,
            voicemeeterManager,
            soundSyncIntegration,
            audioService,
            backupService,
            new HidHideAccessService(backupService));

        var diagnosticsService = new DiagnosticsService(
            audioService,
            voicemeeterManager,
            componentService,
            controllerService);
        var controllerSession = new ControllerSessionViewModel(apolloIntegration, ds4Integration,
            stereoPlayback.Submit, setupEngine.PrepareNativeControllerAccess, audioService.MaximizeNewHapticsEndpointAsync);
        ControllerDisconnectAlert? disconnectNotification = null;
        controllerSession.UnexpectedDisconnect += detail =>
        {
            try
            {
                disconnectNotification?.Close();
                var alert = new ControllerDisconnectAlert(detail);
                disconnectNotification = alert;
                alert.Closed += (_, _) => disconnectNotification = null;
                alert.Show();
            }
            catch (InvalidOperationException exception)
            {
                System.Diagnostics.Trace.TraceWarning("Could not show the controller disconnect notification: {0}", exception);
            }
        };

        // 2. Initialize ViewModels
        string installDir = AppContext.BaseDirectory.TrimEnd('\\', '/');
        string updateRoot = SelfUpdateService.DefaultUpdateRoot;
        SelfUpdateService.WriteHeartbeat(updateRoot);
        _ = UpdateInstaller.RecoverAsync(installDir, updateRoot);
        var updateSettings = new UpdateSettings(new UpdateSettings.FileStore(Path.Combine(updateRoot, "settings.json")));
        UpdateVersion? installedVersion = ResolveInstalledVersion();
        var updateService = new SelfUpdateService(installedVersion?.ToString() ?? "0.0.0", updateSettings,
            installDir: installDir, updateRoot: updateRoot);
        var updatesVm = new UpdatesViewModel(updateService, installedVersion);
        updatesVm.RequestInstallApproval += release => RequestSelfUpdate(release, updatesVm, updateService);

        var apolloHost = new ApolloHostClient(apolloIntegration);
        var dashboardVm = new DashboardViewModel(
            audioService,
            voicemeeterManager,
            componentService,
            controllerService,
            setupEngine,
            controllerSession,
            stereoPlayback,
            new ApolloSettingsViewModel(apolloHost),
            updatesVm);

        dashboardVm.RequestOpenSetup += async () =>
        {
            var setupWindow = new SetupRepairWindow(new SetupRepairViewModel(setupEngine, externalToolsOnly: true));
            await setupWindow.ShowDialog(Main!);
            _ = dashboardVm.RefreshAllAsync();
        };

        var prerequisiteInstaller = new PrerequisiteInstaller(voicemeeterManager);
        dashboardVm.RequestOpenPrerequisites += async route =>
        {
            await new PrerequisitesWindow(new PrerequisitesViewModel(prerequisiteInstaller, route, soundSyncIntegration)).ShowDialog(Main!);
            _ = dashboardVm.RefreshAllAsync();
        };

        dashboardVm.RequestOpenDiagnostics += async () =>
        {
            var diagVm = new DiagnosticsViewModel(diagnosticsService);
            var diagWin = new DiagnosticsWindow(diagVm);
            diagWin.RequestNativeTests += async () =>
            {
                var testWindow = new NativeTestWindow(
                    new NativeTestViewModel(audioService, soundSyncIntegration, controllerSession), showController: false);
                await testWindow.ShowDialog(diagWin);
            };
            await diagWin.ShowDialog(Main!);
        };

        // 3. Create & show MainWindow
        var mainWindow = new MainWindow(dashboardVm, DetectLegacyAsync, apolloHost);
        mainWindow.Title = $"{AppBranding.Name} {installedVersion}";
        desktop.MainWindow = mainWindow;
        desktop.ShutdownMode = ShutdownMode.OnMainWindowClose;
        bool stoppingBeforeClose = false;
        bool readyToClose = false;
        mainWindow.Closing += async (_, args) =>
        {
            if (readyToClose) return;
            args.Cancel = true;
            if (stoppingBeforeClose) return;
            stoppingBeforeClose = true;
            await mainWindow.ShutdownWirelessAsync();
            if (controllerSession.IsRunning) await controllerSession.StopAsync();
            readyToClose = true;
            Dispatcher.UIThread.Post(new Action(mainWindow.Close));
        };
        mainWindow.Closed += (_, _) => dashboardVm.StopMonitoring();

        async Task<LegacyConnection> DetectLegacyAsync()
        {
            var source = await Task.Run(() =>
            {
                if (!apolloIntegration.IsRunning) return LegacyConnection.None;
                if (ViiperControllerTest.HasLegacyXbox360Gamepad()) return LegacyConnection.External;
                bool hasDs4 = ViiperControllerTest.HasLegacyGamepad();
                if (ds4Integration.IsRunning)
                    return hasDs4 || audioService.GetVirtualDualSenseEndpoint() is { IsActive: true }
                        ? LegacyConnection.External : LegacyConnection.None;
                return hasDs4 ? LegacyConnection.ApolloGamepad : LegacyConnection.None;
            });
            if (source == LegacyConnection.None) return source;
            return (await apolloHost.InspectAsync()).HasRunningApp ? source : LegacyConnection.None;
        }
        desktop.Exit += (_, _) =>
        {
            stereoPlayback.Dispose();
            voicemeeterManager.Dispose();
        };


        mainWindow.Opened += (_, _) =>
        {
            dashboardVm.StartMonitoring();
            _ = updatesVm.RunStartupCheckAsync(() => controllerSession.IsRunning);
        };
    }

    /// <summary>Reads the installed version from the assembly, preferring the informational version ("2.6.0").</summary>
    private static UpdateVersion? ResolveInstalledVersion()
    {
        string text = typeof(App).Assembly.GetCustomAttribute<AssemblyInformationalVersionAttribute>()?.InformationalVersion
            ?? typeof(App).Assembly.GetName().Version?.ToString(3)
            ?? string.Empty;
        int plus = text.IndexOf('+');
        if (plus >= 0) text = text.Substring(0, plus);
        return UpdateVersion.Parse(text) ?? UpdateVersion.Parse(typeof(App).Assembly.GetName().Version?.ToString(3));
    }

    /// <summary>Asks for explicit approval, then downloads, verifies, stages and hands off to the external updater.</summary>
    private async void RequestSelfUpdate(UpdateRelease release, UpdatesViewModel viewModel, SelfUpdateService service)
    {
        var proposal = UpdateApprovalService.CreateProposal(
            AppBranding.Name,
            viewModel.CurrentVersion,
            release.Tag,
            release.HtmlUrl,
            release.Title.Length > 0 ? release.Title : release.Tag);
        var confirmation = new UpdateConfirmationViewModel(proposal);
        var desktop = (IClassicDesktopStyleApplicationLifetime)ApplicationLifetime!;
        await new UpdateDialogWindow(confirmation).ShowDialog(desktop.Windows.OfType<AppearanceWindow>().FirstOrDefault() ?? Main!);
        if (!confirmation.UserApproved) return;
        if (!await viewModel.DownloadAndStageAsync()) return;
        if (service.RequiresElevation())
        {
            RelaunchInstallerElevated();
            desktop.Shutdown();
            return;
        }
        service.LaunchInstaller();
        desktop.Shutdown();
    }

    private void RelaunchInstallerElevated()
    {
        ProcessStartInfo start = new ProcessStartInfo(
            Path.Combine(AppContext.BaseDirectory, "HapticBridge.exe"), SelfUpdateService.ApplyCommand)
        {
            UseShellExecute = true,
            Verb = "runas",
        };
        Process.Start(start);
    }

    private void WindowsPreferenceChanged(object sender, UserPreferenceChangedEventArgs args)
    {
        if (args.Category is UserPreferenceCategory.General or UserPreferenceCategory.Color or
            UserPreferenceCategory.VisualStyle or UserPreferenceCategory.Accessibility)
            Dispatcher.UIThread.Post(Appearance.Apply);
    }
}

internal static class Program
{
    [STAThread]
    public static int Main(string[] args) => App.MainEntry(args);
}
