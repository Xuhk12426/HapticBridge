using System.Diagnostics;
using System.IO;
using System.Reflection;
using Avalonia.Markup.Xaml;
using HapticBridge.Audio.Services;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Core;
using HapticBridge.Integrations.Apollo;
using HapticBridge.Integrations.Controllers;
using HapticBridge.Integrations.VIIPER;
using HapticBridge.Setup.Backups;
using HapticBridge.Setup.Engine;
using HapticBridge.Setup.HidHide;
using HapticBridge.Setup.Updates;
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
        if (args is ["--pc-setup"]) return DependencyWizard.Run();
        if (args is [SelfUpdateService.ApplyCommand])
            return UpdateInstaller.ApplyFromStateAsync(AppContext.BaseDirectory.TrimEnd('\\', '/'),
                SelfUpdateService.DefaultUpdateRoot).GetAwaiter().GetResult() ? 0 : 1;
        return BuildAvaloniaApp().StartWithClassicDesktopLifetime(args);
    }

    internal static AppBuilder BuildAvaloniaApp() => AppBuilder.Configure<App>().UseWin32()
        .With(new Win32PlatformOptions { RenderingMode = [Win32RenderingMode.Software] })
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
        InitializeDesktop(desktop);
    }

    private void InitializeDesktop(IClassicDesktopStyleApplicationLifetime desktop)
    {
        SystemEvents.UserPreferenceChanged += WindowsPreferenceChanged;
        desktop.Exit += (_, _) => SystemEvents.UserPreferenceChanged -= WindowsPreferenceChanged;

        // 1. Initialize services
        var audioService = new WindowsAudioEndpointService();
        var stereoPlayback = new WasapiStereoPlayback();
        var apolloIntegration = new ApolloIntegration();

        var controllerService = new ControllerDetectionService(audioService);

        var backupService = new ConfigurationBackupService();
        var setupEngine = new SetupRepairEngine(new HidHideAccessService(backupService));

        var controllerSession = new ControllerSessionViewModel();

        // 2. Initialize ViewModels
        string installDir = AppContext.BaseDirectory.TrimEnd('\\', '/');
        string updateRoot = SelfUpdateService.DefaultUpdateRoot;

        var updateSettings = new UpdateSettings(new UpdateSettings.FileStore(Path.Combine(updateRoot, "settings.json")));
        UpdateVersion? installedVersion = ResolveInstalledVersion();
        var updateService = new SelfUpdateService(installedVersion?.ToString() ?? "0.0.0", updateSettings,
            installDir: installDir, updateRoot: updateRoot);
        var updatesVm = new UpdatesViewModel(updateService, installedVersion);
        updatesVm.RequestInstallApproval += release => RequestSelfUpdate(release, updatesVm, updateService);

        var apolloHost = new ApolloHostClient(apolloIntegration);
        var dashboardVm = new DashboardViewModel(
            audioService,
            controllerService,
            stereoPlayback,
            setupEngine,
            controllerSession,
            new ApolloSettingsViewModel(apolloHost),
            updatesVm);

        var mainWindow = new MainWindow(dashboardVm, apolloHost);
        dashboardVm.RequestOpenDiagnostics += async () =>
        {
            var model = new DiagnosticsViewModel(() => mainWindow.SessionReport() +
                Environment.NewLine + "Apollo · " + dashboardVm.ApolloSettings?.DisplayStatus);
            await new DiagnosticsWindow(model).ShowDialog(mainWindow);
        };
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
            readyToClose = true;
            Dispatcher.UIThread.Post(new Action(mainWindow.Close));
        };
        mainWindow.Closed += (_, _) => dashboardVm.StopMonitoring();

        desktop.Exit += (_, _) =>
        {
            stereoPlayback.Dispose();
        };


        mainWindow.Opened += (_, _) =>
        {
            dashboardVm.StartMonitoring();
            SelfUpdateService.WriteHeartbeat(updateRoot);
            // The parent updater owns commit and rollback while probing this launch.
            if (desktop.Args is not ["--update-health-check"])
                _ = UpdateInstaller.RecoverAsync(installDir, updateRoot);
            _ = updatesVm.RunStartupCheckAsync(() => dashboardVm.WirelessOwnsController || controllerSession.IsRunning);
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
        try
        {
            if (service.RequiresElevation()) RelaunchInstallerElevated();
            else service.LaunchInstaller();
        }
        catch (Exception ex) when (ex is System.ComponentModel.Win32Exception or IOException or
            UnauthorizedAccessException or InvalidOperationException)
        {
            service.Installer.ReleaseLock();
            viewModel.ReportLaunchFailure(ex.Message);
            return;
        }
        Main?.Close();
    }

    private void RelaunchInstallerElevated()
    {
        ProcessStartInfo start = new ProcessStartInfo(
            Path.Combine(AppContext.BaseDirectory, "HapticBridge.exe"), SelfUpdateService.ApplyCommand)
        {
            UseShellExecute = true,
            Verb = "runas",
        };
        using var process = Process.Start(start) ?? throw new InvalidOperationException("Windows did not open the updater.");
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
