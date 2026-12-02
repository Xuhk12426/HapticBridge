using System.Windows;

namespace HapticBridge.UI.Views;

public partial class NoticeWindow : Window
{
    private NoticeWindow(Window? owner, string title, string message, string? action)
    {
        InitializeComponent();
        if (owner is { IsVisible: true }) Owner = owner;
        else WindowStartupLocation = WindowStartupLocation.CenterScreen;
        Title = Heading.Text = title;
        Message.Text = message;
        bool confirmation = action is not null;
        CancelAction.Visibility = confirmation ? Visibility.Visible : Visibility.Collapsed;
        CancelAction.IsDefault = confirmation;
        AcceptAction.Content = action ?? "OK";
        AcceptAction.IsDefault = AcceptAction.IsCancel = !confirmation;
        Loaded += (_, _) =>
        {
            if (confirmation) CancelAction.Focus();
            else AcceptAction.Focus();
        };
    }

    internal static void Inform(Window? owner, string title, string message) =>
        new NoticeWindow(owner, title, message, null).ShowDialog();

    internal static bool Confirm(Window? owner, string title, string message, string action) =>
        new NoticeWindow(owner, title, message, action).ShowDialog() == true;

    private void Accept_Click(object sender, RoutedEventArgs args) => DialogResult = true;
}
