namespace HapticBridge.Setup.Updates;

/// <summary>One GitHub release entry with its HapticBridge Windows package selection rules.</summary>
public sealed class UpdateRelease
{
    public string Tag { get; }
    public string Title { get; }
    public string HtmlUrl { get; }
    public string PublishedAt { get; }
    public string Body { get; }
    public bool Prerelease { get; }
    public UpdateVersion Version { get; }
    public IReadOnlyList<Asset> Assets { get; }

    public UpdateRelease(string tag, string title, string htmlUrl, string publishedAt, string body,
        bool prerelease, UpdateVersion version, IReadOnlyList<Asset> assets)
    {
        Tag = tag; Title = title; HtmlUrl = htmlUrl; PublishedAt = publishedAt; Body = body;
        Prerelease = prerelease; Version = version; Assets = assets;
    }

    public sealed class Asset
    {
        public string Name { get; }
        public string Url { get; }
        public string Digest { get; }
        public long Size { get; }

        public Asset(string name, string url, string digest, long size)
        {
            Name = name; Url = url; Digest = digest; Size = size;
        }

        /// <summary>The lowercase SHA-256 hex published by GitHub, or empty when absent.</summary>
        public string Sha256() =>
            Digest.StartsWith("sha256:", StringComparison.OrdinalIgnoreCase)
                ? Digest.Substring(7).ToLowerInvariant()
                : Digest.ToLowerInvariant();
    }

    /// <summary>Version used for ordering: the full semver on the prerelease channel, the core version for stable.</summary>
    public UpdateVersion Effective(bool prereleaseChannel) =>
        prereleaseChannel ? Version : Version.WithoutPrerelease();

    /// <summary>
    /// Chooses the Windows package published for this release. Published names use
    /// "HapticBridge-&lt;version&gt;-Windows-x64.zip"; the exact versioned name wins, then the
    /// core version name, then a deterministic name order so selection never changes between checks.
    /// </summary>
    public Asset? PickWindowsAsset()
    {
        if (Assets.Count == 0) return null;
        List<Asset> compatible = new List<Asset>();
        foreach (Asset asset in Assets)
        {
            string name = asset.Name ?? string.Empty;
            if (!name.StartsWith("HapticBridge-", StringComparison.OrdinalIgnoreCase) ||
                !name.EndsWith(".zip", StringComparison.OrdinalIgnoreCase)) continue;
            if (!name.Contains("-Windows-x64.", StringComparison.OrdinalIgnoreCase)) continue;
            compatible.Add(asset);
        }
        if (compatible.Count == 0) return null;
        string versionToken = Tag.Length > 0 && (Tag[0] == 'v' || Tag[0] == 'V') ? Tag.Substring(1) : Tag;
        string exact = "HapticBridge-" + versionToken + "-Windows-x64.zip";
        foreach (Asset asset in compatible)
            if (string.Equals(asset.Name, exact, StringComparison.OrdinalIgnoreCase)) return asset;
        string corePrefix = "HapticBridge-" + Version.CoreString() + "-Windows-x64.";
        foreach (Asset asset in compatible)
            if (asset.Name.StartsWith(corePrefix, StringComparison.OrdinalIgnoreCase)) return asset;
        compatible.Sort((left, right) => string.CompareOrdinal(left.Name, right.Name));
        return compatible[0];
    }
}
