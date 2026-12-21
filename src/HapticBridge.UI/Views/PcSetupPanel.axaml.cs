using System.Diagnostics;
using HapticBridge.Setup.PcSetup;
using HapticBridge.UI.ViewModels;

namespace HapticBridge.UI.Views;

public partial class PcSetupPanel : UserControl
{
    public PcSetupPanel() => InitializeComponent();

    private void OpenVendor(object? sender, RoutedEventArgs args)
    {
        if (sender is Button { CommandParameter: SetupComponent component })
            Open(component.Source);
    }

    private void OpenRuntime(object? sender, RoutedEventArgs args) =>
        Open("https://dotnet.microsoft.com/en-us/download/dotnet/10.0");

    private void Open(string url)
    {
        try { Process.Start(new ProcessStartInfo(url) { UseShellExecute = true }); }
        catch (System.ComponentModel.Win32Exception ex)
        {
            if (DataContext is PcSetupViewModel model) model.ShowError($"Could not open the download page. {ex.Message}");
        }
    }
}
