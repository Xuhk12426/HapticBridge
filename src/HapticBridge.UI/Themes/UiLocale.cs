using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Avalonia.Controls;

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
