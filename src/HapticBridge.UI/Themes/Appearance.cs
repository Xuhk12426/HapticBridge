using System.IO;
using Microsoft.Win32;
using Avalonia.Media;

namespace HapticBridge.UI.Themes;

internal enum ThemeChoice { System, Light, Dark }
internal enum AccentChoice { Blue, Purple, Green, Red, Orange, Graphite, Lagoon }

internal sealed class Appearance
{
    private static readonly string DefaultPreferences = Path.Combine(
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


    public const string SystemFont = "System default";
    public ThemeChoice Theme { get; private set; } = ThemeChoice.Dark;
    public AccentChoice Accent { get; private set; } = AccentChoice.Lagoon;
    public string Font { get; private set; } = SystemFont;
    public LanguageChoice Language { get; private set; } = LanguageChoice.System;
    private readonly string preferences;

    public Appearance() : this(DefaultPreferences) { }
    internal Appearance(string preferencesPath)
    {
        preferences = preferencesPath;
        try
        {
            if (File.Exists(preferences))
            {
                var lines=File.ReadAllLines(preferences);
                if (lines.Length >= 2)
                {
                    if (Enum.TryParse<ThemeChoice>(lines[0], out var savedTheme) && Enum.IsDefined(savedTheme)) Theme = savedTheme;
                    if (Enum.TryParse<AccentChoice>(lines[1], out var savedAccent) && Enum.IsDefined(savedAccent)) Accent = savedAccent;
                }
                if (lines.Length >= 3 && ValidFontName(lines[2])) Font=lines[2];
                if (lines.Length >= 4 && Enum.TryParse<LanguageChoice>(lines[3], out var savedLanguage) && Enum.IsDefined(savedLanguage)) Language=savedLanguage;
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            System.Diagnostics.Trace.TraceWarning("Could not read appearance preferences: {0}", error.Message);
        }
    }

    private static bool ValidFontName(string name) => !string.IsNullOrWhiteSpace(name) && name.Length <= 160 &&
        !name.Any(char.IsControl) && !name.Contains(',') && !name.Contains('#');

    // Some installed faces contain only isolated weights (or broken font files).
    // The app uses normal, medium, semibold and bold, so validate each before
    // offering a family. This prevents a missing face from crashing layout.
    private static bool CanRender(string family)
    {
        try
        {
            var f=new FontFamily(family);
            return new[]{FontWeight.Normal,FontWeight.Medium,FontWeight.SemiBold,FontWeight.Bold}
                .All(weight=>FontManager.Current.TryGetGlyphTypeface(new Typeface(f,FontStyle.Normal,weight),out _));
        }
        catch (Exception e) when (e is ArgumentException or InvalidOperationException or IOException) { return false; }
    }
    internal static string[] AvailableFonts()
    {
        var names=FontManager.Current.SystemFonts.Select(x=>x.Name).Where(ValidFontName)
            .Where(x=>!string.Equals(x,SystemFont,StringComparison.OrdinalIgnoreCase) && CanRender(x))
            .Distinct(StringComparer.OrdinalIgnoreCase).OrderBy(x=>x,StringComparer.CurrentCultureIgnoreCase);
        return [SystemFont,..names];
    }
    private static FontFamily ResolveFont(string saved)
    {
        // Prefer the native Windows UI face; on other test platforms let the
        // installed system font win if usable, then fall back to a common face.
        var installed=FontManager.Current.SystemFonts.Select(x=>x.Name).ToHashSet(StringComparer.OrdinalIgnoreCase);
        var system=FontManager.Current.DefaultFontFamily.Name;
        foreach(var name in new[]{saved,OperatingSystem.IsWindows()?"Segoe UI":system,
                    "Inter","Noto Sans","DejaVu Sans","Arial",system})
            if(name!=SystemFont && installed.Contains(name) && CanRender(name))return new FontFamily(name);
        return FontFamily.Default;
    }

    internal static string ChooseInstalledFont(string name, IEnumerable<string> choices)
        => choices.FirstOrDefault(x=>string.Equals(x,name,StringComparison.OrdinalIgnoreCase)) ?? SystemFont;

    public void Select(ThemeChoice theme, AccentChoice accent, string font, LanguageChoice language)
    {
        Theme = theme;
        Accent = accent;
        Font = ValidFontName(font) ? font : SystemFont;
        Language = Enum.IsDefined(language) ? language : LanguageChoice.System;
        Apply();
        Save();
    }

    internal void Save()
    {
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(preferences)!);
            File.WriteAllLines(preferences, [Theme.ToString(), Accent.ToString(), Font, Language.ToString()]);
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
            OperatingSystem.IsWindows() && Registry.GetValue(@"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                "AppsUseLightTheme", 1) is 0);
        var app = Application.Current!;
        app.RequestedThemeVariant = dark ? Avalonia.Styling.ThemeVariant.Dark : Avalonia.Styling.ThemeVariant.Light;
        var resources = app.Resources;
        // Use an installed face or the platform default. A removed font must not
        // break text rendering; preserve the saved choice until the user changes it.
        resources["UiFontFamily"] = ResolveFont(Font);
        UiLocale.ApplyResources(resources);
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
