using HapticBridge.UI.Themes;

namespace HapticBridge.UI.Views;

public partial class AppearanceWindow : Window
{
    private void Dismiss(object? sender, RoutedEventArgs args) => Close();
    private readonly Appearance? _appearance;
    private readonly string[] _fonts = [];
    private readonly LanguageOption[] _languages = [];
    private bool _filtering;

    private sealed record EnumOption<T>(T Value,string Label) where T:struct,Enum
    {
        public override string ToString()=>Label;
    }
    internal sealed record LanguageOption(LanguageChoice Choice, string Label, string Aliases)
    {
        public override string ToString()=>Label;
        internal bool Matches(string query)=>MatchesSearch(Label,query)||MatchesSearch(Aliases,query);
    }
    internal static bool MatchesSearch(string value,string query)=>
        value.Contains(query.Trim(),StringComparison.CurrentCultureIgnoreCase);

    internal AppearanceWindow(Appearance appearance)
    {
        InitializeComponent();
        _fonts=Appearance.AvailableFonts();
        _languages=[
            new(LanguageChoice.System,UiLocale.Text("System language"),"system default automatic 跟随系统 自动"),
            new(LanguageChoice.English,"English","英语 英文 en"),
            new(LanguageChoice.SimplifiedChinese,"简体中文（预览）","Chinese Mandarin Simplified Chinese 中文 汉语 zh zh-Hans")
        ];
        var themes=Enum.GetValues<ThemeChoice>().Select(x=>new EnumOption<ThemeChoice>(x,UiLocale.Text(x.ToString()))).ToArray();
        var accents=Enum.GetValues<AccentChoice>().Select(x=>new EnumOption<AccentChoice>(x,UiLocale.Text(x.ToString()))).ToArray();
        ThemePicker.ItemsSource=themes;
        AccentPicker.ItemsSource=accents;
        FontPicker.ItemsSource=_fonts;
        FontPicker.SelectedItem=Appearance.ChooseInstalledFont(appearance.Font,_fonts);
        LanguagePicker.ItemsSource=_languages;
        LanguagePicker.SelectedItem=_languages.First(x=>x.Choice==appearance.Language);
        ThemePicker.SelectedItem=themes.First(x=>x.Value==appearance.Theme);
        AccentPicker.SelectedItem=accents.First(x=>x.Value==appearance.Accent);
        _appearance=appearance;
    }

    private void FontSearchChanged(object? sender,TextChangedEventArgs args)
    {
        if(_appearance==null)return;
        _filtering=true;
        try
        {
            var query=FontSearch.Text??"";
            var filtered=_fonts.Where(x=>MatchesSearch(x,query)||MatchesSearch(UiLocale.Text(x),query)).ToArray();
            FontPicker.ItemsSource=filtered;
            FontPicker.SelectedItem=filtered.FirstOrDefault(x=>x==_appearance.Font);
            NoFonts.IsVisible=filtered.Length==0;
        }
        finally { _filtering=false; }
    }

    private void LanguageSearchChanged(object? sender,TextChangedEventArgs args)
    {
        if(_appearance==null)return;
        _filtering=true;
        try
        {
            var filtered=_languages.Where(x=>x.Matches(LanguageSearch.Text??"")).ToArray();
            LanguagePicker.ItemsSource=filtered;
            LanguagePicker.SelectedItem=filtered.FirstOrDefault(x=>x.Choice==_appearance.Language);
            NoLanguages.IsVisible=filtered.Length==0;
        }
        finally { _filtering=false; }
    }

    private void AppearanceChanged(object? sender, SelectionChangedEventArgs args)
    {
        if (_filtering || _appearance==null || ThemePicker.SelectedItem is not EnumOption<ThemeChoice> theme ||
            AccentPicker.SelectedItem is not EnumOption<AccentChoice> accent) return;
        if (sender==FontPicker && FontPicker.SelectedItem is not string ||
            sender==LanguagePicker && LanguagePicker.SelectedItem is not LanguageOption) return;
        _appearance.Select(theme.Value,accent.Value,FontPicker.SelectedItem as string??_appearance.Font,
            (LanguagePicker.SelectedItem as LanguageOption)?.Choice??_appearance.Language);
    }
}
