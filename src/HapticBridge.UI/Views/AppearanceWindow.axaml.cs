using HapticBridge.UI.Themes;

namespace HapticBridge.UI.Views;

public partial class AppearanceWindow : Window
{
    private void Dismiss(object? sender, RoutedEventArgs args) => Close();

    internal AppearanceWindow(Appearance appearance)
    {
        InitializeComponent();
        ThemePicker.ItemsSource = Enum.GetValues<ThemeChoice>();
        AccentPicker.ItemsSource = Enum.GetValues<AccentChoice>();
        ThemePicker.SelectedItem = appearance.Theme;
        AccentPicker.SelectedItem = appearance.Accent;
        _appearance = appearance;
    }

    private readonly Appearance? _appearance;

    private void AppearanceChanged(object? sender, SelectionChangedEventArgs args)
    {
        if (_appearance != null && ThemePicker.SelectedItem is ThemeChoice theme && AccentPicker.SelectedItem is AccentChoice accent)
            _appearance.Select(theme, accent);
    }
}
