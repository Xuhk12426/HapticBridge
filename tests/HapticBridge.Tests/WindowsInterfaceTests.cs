using Avalonia;
using Avalonia.Headless;
using Avalonia.Threading;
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
            var dashboard = new DashboardViewModel(new MockAudioEndpointService(), new EmptyControllers(), audio);
            var window = new MainWindow(dashboard);
            window.Show();
            Dispatcher.UIThread.RunJobs();
            Assert.IsTrue(dashboard.IsWireless);
            using (var image = window.CaptureRenderedFrame() ?? throw new AssertFailedException("Dashboard did not render."))
                image.Save(Path.Combine(directory, "Windows-Wireless.png"));
            var diagnostics = new DiagnosticsWindow(new DiagnosticsViewModel(window.SessionReport));
            diagnostics.Show();
            Dispatcher.UIThread.RunJobs();
            using (var image = diagnostics.CaptureRenderedFrame() ?? throw new AssertFailedException("Diagnostics did not render."))
                image.Save(Path.Combine(directory, "Windows-Diagnostics.png"));
            diagnostics.Close();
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
