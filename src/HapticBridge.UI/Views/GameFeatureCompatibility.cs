namespace HapticBridge.UI.Views;

/// <summary>Conservative per-game status. File inventory, installed packages and profile
/// presence are not proof of native haptics, model quality or physical output.</summary>
internal static class GameFeatureCompatibility
{
    internal sealed record Inputs(bool Desktop, bool Installed, bool Invalidated, bool NativeObserved,
        bool ProcessCaptureSupported, bool SpatialConfigured, bool ExplicitFeed, bool FeedReceived,
        bool SavedProfile, bool ProfileCompatible, bool ProfilerFilesPresent, int ApprovedPhones, bool ApolloReachable);

    internal static string Summary(Inputs x)
    {
        if(!x.Desktop && (!x.Installed || x.Invalidated)) return x.Invalidated
            ? "Build changed · refresh before launch" : "Installation unavailable · resolve first";
        string native = x.NativeObserved ? "Native signal observed" : "Native: unverified";
        string spatial = x.SpatialConfigured ? "Spatial: enabled (experimental)" : "Spatial: optional (experimental)";
        string events = x.ExplicitFeed ? (x.FeedReceived ? "Events received" : "Feed configured · unverified") : "No authorized event feed";
        return native + "  ·  " + spatial + "\n" + events;
    }

    internal static IReadOnlyList<(string Feature, string Status)> Describe(Inputs x)
    {
        bool available = x.Desktop || x.Installed && !x.Invalidated;
        return
        [
            ("PC launch", x.Desktop ? "Controller-only · no game required" :
                !x.Installed ? "Unavailable · resolve installation" :
                x.Invalidated ? "Build changed · refresh required" : "Available · build rechecked on launch"),
            ("Game-authored native haptics", x.NativeObserved && available ?
                "Observed during this wireless session · physical response unverified" :
                "Game compatibility unverified · native output takes priority when present"),
            ("Spatial audio fallback", !available ? "Unavailable for this entry" :
                (x.SpatialConfigured ? "Enabled · experimental" : "Optional · experimental") +
                (x.ProcessCaptureSupported && !x.Desktop ? " · per-process capture available" : " · desktop mix fallback")),
            ("Developer / middleware events", !available ? "Unavailable for this entry" :
                x.ExplicitFeed && x.FeedReceived ? "Events received in this session · game-wide coverage unverified" :
                x.ExplicitFeed ? "Explicit feed configured · runtime unverified" :
                "No authorized feed configured · file hints are not runtime compatibility"),
            ("Custom PC profile", !available ? "Build must be available" :
                !x.SavedProfile ? "Factory settings" :
                x.ProfileCompatible ? "Saved profile accepted by compatibility checks · physical fidelity unverified" :
                "Saved profile incompatible or unreadable · set up again"),
            ("Optional local AI", x.ProfilerFilesPresent ? "Files present · integrity checked before use; model performance unverified" :
                "Not installed · not required for gameplay"),
            ("Phone launch / settings", !available || x.Desktop ? "Controller-only / game approval not applicable" :
                x.ApprovedPhones==0 ? "Not shared · approve this game for a paired phone" :
                $"{x.ApprovedPhones} paired phone(s) approved · session authorization required"),
            ("Remote play", x.ApolloReachable ? "Apollo reachable · app mapping and stream compatibility checked on phone" :
                "Apollo not confirmed · check Remote play setup")
        ];
    }
}
