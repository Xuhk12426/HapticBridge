namespace HapticBridge.Setup.Updates;

/// <summary>Chooses the newest applicable release for one installed version and channel.</summary>
public static class UpdatePolicy
{
    /// <summary>
    /// Returns the newest release newer than the installed version for the selected channel,
    /// or null when nothing applies. The stable channel ignores prerelease publications and
    /// orders by core version, so an "-rc" stable tag compares as its release version.
    /// The prerelease channel considers every publication and orders by full semver.
    /// </summary>
    public static UpdateRelease? Pick(IReadOnlyList<UpdateRelease> releases, UpdateVersion? installed, bool prereleaseChannel)
    {
        if (releases == null || installed == null) return null;
        List<UpdateRelease> candidates = new List<UpdateRelease>();
        foreach (UpdateRelease release in releases)
        {
            if (release == null || release.Version == null) continue;
            if (!prereleaseChannel && release.Prerelease) continue;
            candidates.Add(release);
        }
        if (candidates.Count == 0) return null;
        candidates.Sort((left, right) =>
        {
            int result = right.Effective(prereleaseChannel).CompareTo(left.Effective(prereleaseChannel));
            if (result != 0) return result;
            return string.CompareOrdinal(right.PublishedAt ?? string.Empty, left.PublishedAt ?? string.Empty);
        });
        foreach (UpdateRelease release in candidates)
            if (release.Effective(prereleaseChannel).CompareTo(installed) > 0) return release;
        return null;
    }
}
