using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows;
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

    private void Application_Startup(object sender, StartupEventArgs e)
    {
        if (e.Args is [SelfUpdateService.ApplyCommand])
        {
            ShutdownMode = ShutdownMode.OnExplicitShutdown;
            string applyInstallDir = AppContext.BaseDirectory.TrimEnd('\\', '/');
            string applyUpdateRoot = SelfUpdateService.DefaultUpdateRoot;
            _ = Task.Run(async () =>
            {
                bool ok = await UpdateInstaller.ApplyFromStateAsync(applyInstallDir, applyUpdateRoot).ConfigureAwait(false);
                _ = Dispatcher.BeginInvoke(() => Shutdown(ok ? 0 : 1));
            });
            return;
        }

        if (e.Args is [ApolloDs4Setup.Command])
        {
            Shutdown(ApolloDs4Setup.RunHelper(restart: false));
            return;
        }
        if (e.Args is [ApolloDs4Setup.RestartCommand])
        {
            Shutdown(ApolloDs4Setup.RunHelper(restart: true));
            return;
        }

        Appearance.Apply();
        SystemEvents.UserPreferenceChanged += WindowsPreferenceChanged;
        Exit += (_, _) => SystemEvents.UserPreferenceChanged -= WindowsPreferenceChanged;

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

        dashboardVm.RequestOpenSetup += () =>
        {
            var setupWindow = new SetupRepairWindow(new SetupRepairViewModel(setupEngine, externalToolsOnly: true))
            {
                Owner = MainWindow
            };
            setupWindow.ShowDialog();
            _ = dashboardVm.RefreshAllAsync();
        };

        var prerequisiteInstaller = new PrerequisiteInstaller(voicemeeterManager);
        dashboardVm.RequestOpenPrerequisites += route =>
        {
            new PrerequisitesWindow(new PrerequisitesViewModel(prerequisiteInstaller, route, soundSyncIntegration))
            {
                Owner = MainWindow
            }.ShowDialog();
            _ = dashboardVm.RefreshAllAsync();
        };

        dashboardVm.RequestOpenDiagnostics += () =>
        {
            var diagVm = new DiagnosticsViewModel(diagnosticsService);
            var diagWin = new DiagnosticsWindow(diagVm)
            {
                Owner = MainWindow
            };
            diagWin.RequestNativeTests += () =>
            {
                var testWindow = new NativeTestWindow(
                    new NativeTestViewModel(audioService, soundSyncIntegration, controllerSession), showController: false)
                {
                    Owner = diagWin
                };
                testWindow.ShowDialog();
            };
            diagWin.ShowDialog();
        };

        // 3. Create & show MainWindow
        var mainWindow = new MainWindow(dashboardVm, DetectLegacyAsync, apolloHost);
        mainWindow.Title = $"{AppBranding.Name} {typeof(App).Assembly.GetName().Version?.ToString(3)}";
        MainWindow = mainWindow;
        ShutdownMode = ShutdownMode.OnMainWindowClose;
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
            _ = mainWindow.Dispatcher.BeginInvoke(new Action(mainWindow.Close));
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
        Exit += (_, _) =>
        {
            stereoPlayback.Dispose();
            voicemeeterManager.Dispose();
        };
        mainWindow.Show();

        dashboardVm.StartMonitoring();
        _ = updatesVm.RunStartupCheckAsync(() => controllerSession.IsRunning);
    }

    /// <summary>Reads the installed version from the assembly, preferring the informational version ("2.6.0-alpha.6").</summary>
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
        var dialog = new UpdateDialogWindow(confirmation) { Owner = Windows.OfType<AppearanceWindow>().FirstOrDefault() ?? MainWindow };
        dialog.ShowDialog();
        if (!confirmation.UserApproved) return;
        if (!await viewModel.DownloadAndStageAsync()) return;
        if (service.RequiresElevation())
        {
            RelaunchInstallerElevated();
            Shutdown();
            return;
        }
        service.LaunchInstaller();
        Shutdown();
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
            _ = Dispatcher.BeginInvoke(Appearance.Apply);
    }
}
