using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Avalonia.Controls;
using Avalonia.Data.Converters;
using System.Text.RegularExpressions;

namespace HapticBridge.UI.Themes;

internal enum LanguageChoice { System, English, SimplifiedChinese }

/// <summary>Application-owned display text only. Protocol values and diagnostics remain invariant.</summary>
internal static class UiLocale
{
    private static readonly Lazy<Dictionary<string,string>> Catalog = new(() =>
    {
        using var source=typeof(UiLocale).Assembly.GetManifestResourceStream("HapticBridge.UI.zh-Hans.json");
        return source is null ? new() : JsonSerializer.Deserialize<Dictionary<string,string>>(source) ?? new();
    });
    private static bool chinese;
    internal static bool IsChinese(LanguageChoice language, CultureInfo culture)
        => language==LanguageChoice.SimplifiedChinese || language==LanguageChoice.System &&
           culture.Name.StartsWith("zh",StringComparison.OrdinalIgnoreCase) &&
           !new[]{"Hant","TW","HK","MO"}.Any(x=>culture.Name.Split('-').Contains(x,StringComparer.OrdinalIgnoreCase));
    internal static void Initialize(LanguageChoice language) => chinese=IsChinese(language,CultureInfo.CurrentUICulture);
    internal static string Text(string english) => chinese && Catalog.Value.TryGetValue(english,out var translation) ? translation : english;
    internal static string Format(string english,params object[] values)=>string.Format(CultureInfo.CurrentCulture,Text(english),values);
    // Translate app-owned compound statuses, retaining addresses, identifiers,
    // numeric readings, and unknown technical text exactly.
    internal static string Display(string english)
    {
        if (!chinese || string.IsNullOrEmpty(english)) return english;
        if (Catalog.Value.TryGetValue(english,out var direct))return direct;
        return string.Concat(Regex.Split(english,@"(\s*·\s*|\r?\n)").Select(part=>
        {
            var key=part.Trim();
            if(key.Length==0||!Catalog.Value.TryGetValue(key,out var t))return part;
            int leading=part.Length-part.TrimStart().Length;
            int trailing=part.Length-part.TrimEnd().Length;
            return part[..leading]+t+(trailing==0?"":part[^trailing..]);
        }));
    }
    internal static string ResourceKey(string original) => "UiText_"+Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(original)))[..16].ToLowerInvariant();
    internal static void ApplyResources(IResourceDictionary resources)
    {
        foreach (var pair in Catalog.Value)
        {
            var key=ResourceKey(pair.Key);var value=chinese ? pair.Value : pair.Key;
            if(!resources.TryGetResource(key,null,out var current)||!Equals(current,value)) resources[key]=value;
        }
    }
}

public sealed class UiDisplayConverter : IValueConverter
{
    public object? Convert(object? value,Type targetType,object? parameter,CultureInfo culture) =>
        parameter is string format ? UiLocale.Format(format,value??"") :
        value is string text ? UiLocale.Display(text) : value;
    public object? ConvertBack(object? value,Type targetType,object? parameter,CultureInfo culture) =>
        throw new NotSupportedException("Display text is one-way.");
}
