using System.IO;
using System.Windows;
using System.Windows.Data;
using System.Windows.Media;
using Microsoft.Win32;

namespace HapticBridge.UI.Themes;

internal enum ThemeChoice { System, Light, Dark }
internal enum AccentChoice { Blue, Purple, Green, Red, Orange, Graphite }

internal sealed class Appearance
{
    private static readonly string Preferences = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "HapticBridge", "appearance.txt");

    private static readonly (string Key, uint Dark, uint Light)[] Surfaces =
    [
        ("Bg", 0x11151E, 0xF2F5FA), ("CardBg", 0x181F2C, 0xFFFFFF),
        ("CardBorder", 0x303C51, 0xD3DBE7), ("TextPrimary", 0xF1F5FC, 0x192334),
        ("TextSecondary", 0xAEBAD0, 0x47566D), ("Input", 0x111925, 0xFAFBFE),
        ("ControlBorder", 0x667A98, 0x76869D), ("Control", 0x253146, 0xEDF2FA),
        ("Hover", 0x30415B, 0xE4EBF6), ("Pressed", 0x3B4F6C, 0xD6E1F1),
        ("Popup", 0x1D283A, 0xFFFFFF), ("Disabled", 0x202838, 0xE8ECF2),
        ("DisabledText", 0x96A3B8, 0x536176), ("Error", 0xFFB3AA, 0xA62624),
        ("Warning", 0xFCD34D, 0x7C4B06), ("Success", 0x86EFAC, 0x186443)
    ];

    private static readonly (uint DarkFocus, uint LightFocus, uint Action)[] Accents =
    [
        (0x93C5FD, 0x1E53B7, 0x2563EB), (0xCBB8FF, 0x6236A3, 0x6A44AD),
        (0xA3D6BB, 0x225B40, 0x216343), (0xFFB4B5, 0x862D37, 0xA93545),
        (0xFFC18C, 0x793D14, 0x99470F), (0xC9CBD2, 0x424655, 0x52576A)
    ];

    private readonly Dictionary<string, PaletteColor> _palette = new();

    public ThemeChoice Theme { get; private set; } = ThemeChoice.Dark;
    public AccentChoice Accent { get; private set; } = AccentChoice.Blue;

    public Appearance()
    {
        try
        {
            if (File.Exists(Preferences) && File.ReadAllLines(Preferences) is [var theme, var accent])
            {
                if (Enum.TryParse<ThemeChoice>(theme, out var savedTheme) && Enum.IsDefined(savedTheme)) Theme = savedTheme;
                if (Enum.TryParse<AccentChoice>(accent, out var savedAccent) && Enum.IsDefined(savedAccent)) Accent = savedAccent;
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            System.Diagnostics.Trace.TraceWarning("Could not read appearance preferences: {0}", error.Message);
        }
    }

    public void Select(ThemeChoice theme, AccentChoice accent)
    {
        Theme = theme;
        Accent = accent;
        Apply();
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(Preferences)!);
            File.WriteAllLines(Preferences, [Theme.ToString(), Accent.ToString()]);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            System.Diagnostics.Trace.TraceWarning("Could not save appearance preferences: {0}", error.Message);
        }
    }

    public void Apply()
    {
        bool dark = Theme == ThemeChoice.Dark || (Theme == ThemeChoice.System &&
            Registry.GetValue(@"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                "AppsUseLightTheme", 1) is 0);
        var resources = Application.Current.Resources;
        if (SystemParameters.HighContrast)
        {
            ApplyHighContrast(resources);
            return;
        }

        foreach (var (key, darkColor, lightColor) in Surfaces)
            Set(resources, key, FromRgb(dark ? darkColor : lightColor));

        var colors = Accents[(int)Accent];
        var focus = FromRgb(dark ? colors.DarkFocus : colors.LightFocus);
        var action = FromRgb(colors.Action);
        Set(resources, "Accent", focus);
        Set(resources, "Action", action);
        Set(resources, "ActionHover", Mix(action, Colors.Black, 0.13));
        Set(resources, "ActionPressed", Mix(action, Colors.Black, 0.28));
        Set(resources, "OnAction", Colors.White);
        Set(resources, "Selection", Mix(FromRgb(dark ? 0x181F2Cu : 0xFFFFFFu), focus, dark ? 0.24 : 0.14));
    }

    private void ApplyHighContrast(ResourceDictionary resources)
    {
        foreach (var key in new[] { "Bg", "CardBg", "Input", "Popup", "Control", "Disabled", "Hover", "Pressed", "Selection" })
            Set(resources, key, SystemColors.WindowColor);
        foreach (var key in new[] { "CardBorder", "ControlBorder", "TextPrimary", "TextSecondary", "Accent", "Error", "Warning", "Success" })
            Set(resources, key, SystemColors.WindowTextColor);
        foreach (var key in new[] { "Action", "ActionHover", "ActionPressed" })
            Set(resources, key, SystemColors.HighlightColor);
        Set(resources, "DisabledText", SystemColors.GrayTextColor);
        Set(resources, "OnAction", SystemColors.HighlightTextColor);
    }

    private void Set(ResourceDictionary resources, string key, Color color)
    {
        if (!_palette.TryGetValue(key, out var entry))
        {
            entry = new PaletteColor();
            _palette.Add(key, entry);
            var brush = new SolidColorBrush();
            // Popup templates and converters can hold this brush past a theme change.
            BindingOperations.SetBinding(brush, SolidColorBrush.ColorProperty,
                new Binding(nameof(PaletteColor.Value)) { Source = entry });
            resources[key + "Brush"] = brush;
        }
        entry.Value = color;
    }

    private sealed class PaletteColor : DependencyObject
    {
        internal static readonly DependencyProperty ValueProperty = DependencyProperty.Register(
            nameof(Value), typeof(Color), typeof(PaletteColor));

        public Color Value
        {
            get => (Color)GetValue(ValueProperty);
            set => SetValue(ValueProperty, value);
        }
    }

    private static Color FromRgb(uint rgb) => Color.FromRgb((byte)(rgb >> 16), (byte)(rgb >> 8), (byte)rgb);
    private static Color Mix(Color background, Color foreground, double amount) => Color.FromRgb(
        (byte)Math.Round(background.R + (foreground.R - background.R) * amount),
        (byte)Math.Round(background.G + (foreground.G - background.G) * amount),
        (byte)Math.Round(background.B + (foreground.B - background.B) * amount));
}
