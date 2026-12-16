using System.Text.Json;

namespace HapticBridge.Setup.Updates;

/// <summary>Parses the GitHub releases feed without credentials. Malformed feeds raise <see cref="UpdateCheckException"/>.</summary>
public static class UpdateJson
{
    public static List<UpdateRelease> Releases(string text)
    {
        List<UpdateRelease> releases = new List<UpdateRelease>();
        try
        {
            using JsonDocument document = JsonDocument.Parse(text);
            if (document.RootElement.ValueKind != JsonValueKind.Array)
                throw new UpdateCheckException("The update feed was not valid.");
            foreach (JsonElement element in document.RootElement.EnumerateArray())
            {
                UpdateRelease? release = Read(element);
                if (release != null) releases.Add(release);
            }
        }
        catch (JsonException)
        {
            throw new UpdateCheckException("The update feed was not valid.");
        }
        return releases;
    }

    private static UpdateRelease? Read(JsonElement element)
    {
        if (element.ValueKind != JsonValueKind.Object) return null;
        string tag = ReadString(element, "tag_name");
        if (tag.Length == 0) return null;
        UpdateVersion? version = UpdateVersion.Parse(tag) ?? UpdateVersion.Parse(ReadString(element, "name"));
        if (version == null) return null;
        List<UpdateRelease.Asset> assets = new List<UpdateRelease.Asset>();
        if (element.TryGetProperty("assets", out JsonElement assetList) && assetList.ValueKind == JsonValueKind.Array)
        {
            foreach (JsonElement asset in assetList.EnumerateArray())
            {
                if (asset.ValueKind != JsonValueKind.Object) continue;
                string name = ReadString(asset, "name");
                if (name.Length == 0) continue;
                assets.Add(new UpdateRelease.Asset(
                    name,
                    ReadString(asset, "browser_download_url"),
                    ReadString(asset, "digest"),
                    ReadLong(asset, "size")));
            }
        }
        return new UpdateRelease(
            tag,
            ReadString(element, "name"),
            ReadString(element, "html_url"),
            ReadString(element, "published_at"),
            ReadString(element, "body"),
            element.TryGetProperty("prerelease", out JsonElement prerelease) && prerelease.ValueKind == JsonValueKind.True,
            version,
            assets);
    }

    private static string ReadString(JsonElement element, string property) =>
        element.TryGetProperty(property, out JsonElement value) && value.ValueKind == JsonValueKind.String
            ? value.GetString() ?? string.Empty
            : string.Empty;

    private static long ReadLong(JsonElement element, string property) =>
        element.TryGetProperty(property, out JsonElement value) && value.ValueKind == JsonValueKind.Number && value.TryGetInt64(out long number)
            ? number
            : 0;
}

/// <summary>A check failure whose message is already suitable to show to the user.</summary>
public sealed class UpdateCheckException : Exception
{
    public UpdateCheckException(string message) : base(message) { }
}
