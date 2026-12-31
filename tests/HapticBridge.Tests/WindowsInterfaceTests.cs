using HapticBridge.Setup.Updates;
using System.Net;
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
    private sealed class DelayedFeed : HttpMessageHandler
    {
        internal readonly TaskCompletionSource<HttpResponseMessage> Response =
            new(TaskCreationOptions.RunContinuationsAsynchronously);
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken token)
            => Response.Task.WaitAsync(token);
    }

    private static void CheckUpdateButton()
    {
        var temp = Directory.CreateTempSubdirectory();
        try
        {
            using var feed = new DelayedFeed();
            var settings = new UpdateSettings(new UpdateSettings.FileStore(Path.Combine(temp.FullName, "settings.json")));
            var service = new SelfUpdateService("2.6.4", settings, checker: new UpdateChecker(feed));
            var vm = new UpdatesViewModel(service, UpdateVersion.Parse("2.6.4"));
            var button = new Button { Command = vm.CheckCommand };
            var window = new Window { Content = button };
            window.Show();
            try
            {
                var command = (CommunityToolkit.Mvvm.Input.IAsyncRelayCommand)button.Command!;
                var check = command.ExecuteAsync(null);
                Assert.IsTrue(vm.IsChecking);
                feed.Response.SetResult(new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent("[]") });
                for (int i = 0; i < 500 && !check.IsCompleted; i++)
                {
                    Dispatcher.UIThread.RunJobs();
                    Thread.Sleep(10);
                }
                Assert.IsTrue(check.IsCompleted);
                check.GetAwaiter().GetResult();
                Dispatcher.UIThread.RunJobs();
                Assert.IsFalse(vm.IsChecking);
                Assert.IsTrue(button.IsEffectivelyEnabled);
            }
            finally { window.Close(); }
        }
        finally { temp.Delete(true); }
    }

    [TestMethod]
    public void HeadlessDashboardAndDiagnosticsRender()
    {
        string? directory = Environment.GetEnvironmentVariable("HB_UI_CAPTURE_DIR");
        if (directory is null) return;
        Directory.CreateDirectory(directory);
        var previousContext = SynchronizationContext.Current;
        try
        {
            var builder = AppBuilder.Configure<App>().UseSkia();
            if (OperatingSystem.IsLinux())
                builder.With(new Avalonia.Media.FontManagerOptions
                {
                    DefaultFamilyName = "DejaVu Sans",
                    FontFamilyMappings = new Dictionary<string, Avalonia.Media.FontFamily>
                    {
                        ["Segoe UI"] = new("DejaVu Sans")
                    }
                });
            builder
                .UseHeadless(new AvaloniaHeadlessPlatformOptions { UseHeadlessDrawing = false })
                .SetupWithoutStarting();
            CheckUpdateButton();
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
            for (int i = 0; i < 400 && (!setupCheck.IsCompleted || dashboard.PcSetup.Busy); i++) { Dispatcher.UIThread.RunJobs(); Thread.Sleep(25); }
            Assert.IsTrue(setupCheck.IsCompletedSuccessfully);
            Assert.AreEqual(2, dashboard.PcSetup.Required.Count, dashboard.PcSetup.Message);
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

    private sealed class EmptyControllers : IControllerDetectionService
    {
        public ControllerDetectionResult DetectControllers() => new();
    }
}
