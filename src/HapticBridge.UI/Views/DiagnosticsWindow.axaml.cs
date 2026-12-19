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

    private void FindNext(object? sender, RoutedEventArgs args)
    {
        string query = Query.Text?.Trim() ?? "";
        if (query.Length == 0) { MatchState.Text = ""; Query.Focus(); return; }
        int start = Math.Max(Report.SelectionStart, Report.SelectionEnd);
        int offset = (Report.Text ?? "").IndexOf(query, start, StringComparison.OrdinalIgnoreCase);
        if (offset < 0) offset = (Report.Text ?? "").IndexOf(query, StringComparison.OrdinalIgnoreCase);
        if (offset < 0) { MatchState.Text = "No match"; return; }
        Report.SelectionStart = offset;
        Report.SelectionEnd = offset + query.Length;
        int line = (Report.Text ?? string.Empty).AsSpan(0, offset).Count('\n');
        if (line >= 0) Report.ScrollToLine(line);
        MatchState.Text = $"Line {line + 1}";
    }

    private void NativeTests_Click(object? sender, RoutedEventArgs args) => RequestNativeTests?.Invoke();

    private async void SaveReport_Click(object? sender, RoutedEventArgs args)
    {
        if (DataContext is not DiagnosticsViewModel model) return;
        var dialog = new System.Windows.Forms.SaveFileDialog
        {
            Title = "Save diagnostic report",
            FileName = $"HapticBridge-{DateTime.Now:yyyyMMdd-HHmmss}.txt",
            DefaultExt = ".txt",
            Filter = "Text files (*.txt)|*.txt"
        };
        if (dialog.ShowDialog() == System.Windows.Forms.DialogResult.OK) await model.SaveReportAsync(dialog.FileName);
    }
}
