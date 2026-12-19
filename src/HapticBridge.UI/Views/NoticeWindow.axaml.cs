
namespace HapticBridge.UI.Views;

public partial class NoticeWindow : Window
{
    private NoticeWindow(Window? owner, string title, string message, string? action)
    {
        InitializeComponent();
        if (owner is null) WindowStartupLocation = WindowStartupLocation.CenterScreen;
        Title = Heading.Text = title;
        Message.Text = message;
        bool confirmation = action is not null;
        CancelAction.IsVisible = confirmation;
        CancelAction.IsDefault = confirmation;
        AcceptAction.Content = action ?? "OK";
        AcceptAction.IsDefault = AcceptAction.IsCancel = !confirmation;
        CancelAction.Click += (_, _) => Close(false);
        Loaded += (_, _) =>
        {
            if (confirmation) CancelAction.Focus();
            else AcceptAction.Focus();
        };
    }

    internal static void Inform(Window? owner, string title, string message) =>
        new NoticeWindow(owner, title, message, null).ShowDialog(owner!);

    internal static Task<bool> Confirm(Window? owner, string title, string message, string action) =>
        new NoticeWindow(owner, title, message, action).ShowDialog<bool>(owner!);

    private void Accept_Click(object? sender, RoutedEventArgs args) => Close(true);
}
