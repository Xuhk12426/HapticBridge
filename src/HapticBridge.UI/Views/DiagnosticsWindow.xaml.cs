using System.Windows;
using HapticBridge.UI.ViewModels;

namespace HapticBridge.UI.Views;

public partial class DiagnosticsWindow : Window
{
    public event Action? RequestNativeTests;

    public DiagnosticsWindow(DiagnosticsViewModel viewModel)
    {
        InitializeComponent();
        DataContext = viewModel;
        Loaded += async (_, _) => await viewModel.LoadReportAsync();
    }

    private void FindNext(object sender, RoutedEventArgs args)
    {
        string query = Query.Text.Trim();
        if (query.Length == 0) { MatchState.Text = ""; Query.Focus(); return; }
        int start = Report.SelectionStart + Report.SelectionLength;
        int offset = Report.Text.IndexOf(query, start, StringComparison.OrdinalIgnoreCase);
        if (offset < 0) offset = Report.Text.IndexOf(query, StringComparison.OrdinalIgnoreCase);
        if (offset < 0) { MatchState.Text = "No match"; return; }
        Report.Select(offset, query.Length);
        int line = Report.GetLineIndexFromCharacterIndex(offset);
        if (line >= 0) Report.ScrollToLine(line);
        MatchState.Text = $"Line {line + 1}";
    }

    private void NativeTests_Click(object sender, RoutedEventArgs args) => RequestNativeTests?.Invoke();

    private async void SaveReport_Click(object sender, RoutedEventArgs args)
    {
        var model = (DiagnosticsViewModel)DataContext;
        var dialog = new Microsoft.Win32.SaveFileDialog
        {
            Title = "Save diagnostic report",
            FileName = $"HapticBridge-{DateTime.Now:yyyyMMdd-HHmmss}.txt",
            DefaultExt = ".txt",
            Filter = "Text files (*.txt)|*.txt"
        };
        if (dialog.ShowDialog(this) == true) await model.SaveReportAsync(dialog.FileName);
    }
}
