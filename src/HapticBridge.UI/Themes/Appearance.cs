using System.IO;
using Microsoft.Win32;

namespace HapticBridge.UI.Themes;

internal enum ThemeChoice { System, Light, Dark }
internal enum AccentChoice { Blue, Purple, Green, Red, Orange, Graphite, Lagoon }

internal sealed class Appearance
{
    private static readonly string Preferences = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "HapticBridge", "appearance.txt");

    private static readonly (string Key, uint Dark, uint Light)[] Surfaces =
    [
        ("Rail", 0x0E1117, 0xFFFFFF), ("MutedEdge", 0x414F60, 0xA6B1BE),
        ("Bg", 0x151920, 0xF5F7FA), ("CardBg", 0x1F252E, 0xFFFFFF),
        ("CardBorder", 0x343D49, 0xCEDCDE), ("TextPrimary", 0xEFF8FA, 0x10232B),
        ("TextSecondary", 0xA9C0CB, 0x49626C), ("Input", 0x0C1821, 0xFAFBFE),
        ("ControlBorder", 0x637184, 0x8291A3), ("Control", 0x252D38, 0xFFFFFF),
        ("Hover", 0x303A47, 0xEDF1F7), ("Pressed", 0x345460, 0xD6E1F1),
        ("Popup", 0x192D36, 0xFFFFFF), ("Disabled", 0x1C232B, 0xECF0F4),
        ("DisabledText", 0x8693A5, 0x647487), ("Error", 0xFFB3AA, 0xA62624),
        ("Warning", 0xFCD34D, 0x7C4B06), ("Success", 0x86EFAC, 0x186443)
    ];

    private static readonly (uint DarkFocus, uint LightFocus, uint Action)[] Accents =
    [
        (0x93C5FD, 0x1E53B7, 0x2563EB), (0xCBB8FF, 0x6236A3, 0x6A44AD),
        (0xA3D6BB, 0x225B40, 0x216343), (0xFFB4B5, 0x862D37, 0xA93545),
        (0xFFC18C, 0x793D14, 0x99470F), (0xC9CBD2, 0x424655, 0x52576A),
        (0x62E2BE, 0x006C61, 0x006C61)
    ];


    public ThemeChoice Theme { get; private set; } = ThemeChoice.Dark;
    public AccentChoice Accent { get; private set; } = AccentChoice.Lagoon;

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

    public void Apply() => Apply(Theme);

    internal void Apply(ThemeChoice theme)
    {
        bool dark = theme == ThemeChoice.Dark || (theme == ThemeChoice.System &&
            Registry.GetValue(@"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                "AppsUseLightTheme", 1) is 0);
        var app = Application.Current!;
        app.RequestedThemeVariant = dark ? Avalonia.Styling.ThemeVariant.Dark : Avalonia.Styling.ThemeVariant.Light;
        var resources = app.Resources;
        void Set(string key, uint value) => resources[key + "Brush"] = new SolidColorBrush(Color.FromUInt32(0xff000000 | value));
        foreach (var (key, dim, bright) in Surfaces) Set(key, dark ? dim : bright);
        var colors = Accents[(int)Accent];
        uint accent = dark ? colors.DarkFocus : colors.LightFocus;
        uint Tint(double amount)
        {
            uint surface = dark ? 0x11151Bu : 0xFFFFFFu;
            uint Channel(int shift) => (uint)(((accent >> shift) & 255) * amount +
                ((surface >> shift) & 255) * (1 - amount)) << shift;
            return Channel(16) | Channel(8) | Channel(0);
        }
        Set("Selected", Tint(dark ? .15 : .10));
        Set("AccentEdge", Tint(.48));
        Set("Accent", accent);
        Set("Action", accent);
        Set("OnAction", dark ? 0x08151cu : 0xffffffu);
        resources["SystemAccentColor"] = Color.FromUInt32(0xff000000 | accent);
    }
}
