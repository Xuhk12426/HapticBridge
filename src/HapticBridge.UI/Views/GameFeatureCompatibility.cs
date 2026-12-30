using HapticBridge.Core.Spatial;

namespace HapticBridge.UI.Views;

/// <summary>Short, evidence-based feature states; a check denotes the stated fact,
/// not blanket compatibility or physical-device verification.</summary>
internal static class GameFeatureCompatibility
{
    internal sealed record Inputs(bool Desktop, bool Installed, bool Invalidated, bool NativeObserved,
        bool ProcessCaptureSupported, bool SpatialConfigured, bool ExplicitFeed, bool FeedReceived,
        bool SavedProfile, bool ProfileCompatible, bool ProfilerFilesPresent, int ApprovedPhones, bool ApolloReachable,
        RuntimeDiscovery? Candidate=null,FeedGenerationEvidence? FeedEvidence=null);

    internal enum State { Confirmed, Unknown, Optional, Attention, NotApplicable }
    internal sealed record Row(string Feature, string Status, State Indicator, string Detail,long? ReportedCount=null)
    {
        internal string Symbol => Indicator switch
        {
            State.Confirmed => "✓", State.Unknown => "?", State.Attention => "!", _ => "–"
        };
    }

    internal static string Summary(Inputs x)
    {
        if (!x.Desktop && (!x.Installed || x.Invalidated))
            return x.Invalidated ? "Game updated · Refresh required" : "Installation unavailable";
        return (x.NativeObserved ? "Native signal observed" : "Native unverified") + "  ·  " +
            (x.SpatialConfigured ? "Spatial configured" : "Spatial off");
    }

    // Game discovery may change before an asynchronously restarted output
    // session is ready. Do not show an old session's source counters against
    // a newly selected build or a different process with the same game ID.
    internal static bool SameDetectedGame(Game selected,Game? detected,int? detectedPid)
        => detected!=null&&detectedPid is >0&&selected.Id==detected.Id&&selected.Build==detected.Build&&selected.Build!="";
    internal static bool MatchesCurrentSession(Game selected,Game? detected,int? detectedPid,
        string? activeId,string? activeBuild,int? activePid)
        => SameDetectedGame(selected,detected,detectedPid)&&selected.Id==activeId&&selected.Build==activeBuild&&activePid==detectedPid;

    private static Row[] RuntimeRows(Inputs x,bool available)
    {
        bool candidate=x.Candidate?.UnityLayout?.CandidateVersion==true;
        bool declared=x.Candidate?.Dependencies is {Length:>0};
        // Inventory is a file/layout inspection, never attestation that a
        // native module actually loaded or a source really is isolated.
        bool observed=x.ExplicitFeed&&x.FeedEvidence is {Connected:true,MetadataRecords:>0};
        bool spectral=observed&&x.FeedEvidence is {PositiveSpectrumRecords:>0};
        Row Gate(string feature,string status,State indication,string detail,long? count=null)
            =>x.Desktop?new(feature,"Not applicable",State.NotApplicable,"Installed-game runtime adapters apply to selected games."):
                !available?new(feature,"Unavailable",State.Attention,"Resolve the installation first."):
                new(feature,status,indication,detail,count);
        return [
            Gate("Runtime candidate",candidate?"Candidate layout":declared?"Dependency declared":"Unverified",
                candidate||declared?State.Confirmed:State.Unknown,
                "A file dependency or compatible engine layout is not a loaded runtime or API verification."),
            Gate("Loaded runtime","Unverified",State.Unknown,
                "No independent verification of the running game's actual middleware module is recorded here."),
            Gate("API / ABI","Unverified",State.Unknown,
                "A detected version or installed adapter package does not establish the running API or ABI."),
            Gate("Source metadata",observed?"Records received":"Unverified",observed?State.Confirmed:State.Unknown,
                observed?"Valid source identity records received in this connected feed generation; runtime origin is unverified.":
                    "No source metadata has been observed in the current connected feed generation.",
                observed?x.FeedEvidence!.Value.MetadataRecords:null),
            Gate("Individual live sources",spectral?"Spectrum reported":"Unverified",State.Unknown,
                spectral?"Positive source spectra were reported by the feed; isolated source acquisition is not independently verified.":
                    "No positive source spectrum is reported in the current connected feed generation.",
                spectral?x.FeedEvidence!.Value.PositiveSpectrumRecords:null),
            Gate("Gameplay integration","Unverified",State.Unknown,
                "A running process or digital output does not establish verified gameplay integration."),
            Gate("Automatic integration","Not qualified",State.Unknown,
                "A detected engine or developer exporter is not automatic existing-game support. Native Windows runtime adapters must pass exact ABI and live independent-game qualification before activation."),
            Gate("Physical controller","Unverified",State.Unknown,
                "Digital haptic signals do not establish physical controller output or tactile fidelity.")
        ];
    }
    internal static IReadOnlyList<Row> Describe(Inputs x)
    {
        bool available = x.Desktop || x.Installed && !x.Invalidated;
        return
        [
            x.Desktop ? new("PC launch", "Not applicable", State.NotApplicable, "Desktop and controller-only playback do not require a game.") :
                !x.Installed ? new("PC launch", "Unavailable", State.Attention, "Resolve the game installation.") :
                x.Invalidated ? new("PC launch", "Refresh required", State.Attention, "The game build changed. Refresh before launching.") :
                new("PC launch", "Game found", State.Confirmed, "The installation is recognized. The build is checked again before launch."),
            x.NativeObserved && available ?
                new("Native game haptics", "Signal observed", State.Confirmed, "Native haptic signal received in this wireless session; physical output is unverified.") :
                new("Native game haptics", "Unverified", State.Unknown, "Native output takes priority if received. This game's native haptics have not been confirmed."),
            !available ? new("Spatial haptics", "Unavailable", State.Attention, "Resolve the installation first.") :
                new("Spatial haptics", x.SpatialConfigured ? "Configured" : "Off",
                    x.SpatialConfigured ? State.Confirmed : State.Optional,
                    "This is the selected preference, not current output. Universal stereo fallback needs no game profile or local LLM. " + (x.ProcessCaptureSupported && !x.Desktop ?
                    "Per-game audio capture is supported by this Windows version; runtime unverified." : "Uses desktop audio mix.")),
            !available ? new("Game event integration", "Unavailable", State.Attention, "Resolve the installation first.") :
                x.ExplicitFeed && x.FeedReceived ? new("Game event integration", "Events received", State.Confirmed, "Configured feed records received; this does not establish runtime, isolated-source or gameplay qualification.") :
                x.ExplicitFeed ? new("Game event integration", "Unverified", State.Unknown, "Developer/authorized exporter feed configured; runtime not confirmed.") :
                new("Game event integration", "Not linked", State.Optional, "No developer/authorized event feed. Middleware file detection does not establish runtime support."),
            .. RuntimeRows(x,available),
            new("AI audio separation", "Deferred · unavailable", State.Optional, "Deferred for Alpha 1. Deterministic V2 remains usable without an LLM or a game profile."),
            !available ? new("Game haptic profile", "Unavailable", State.Attention, "A recognized game build is required.") :
                !x.ExplicitFeed ? new("Game haptic profile","Not required",State.NotApplicable,"Universal stereo fallback needs no game-specific profile.") :
                !x.SavedProfile ? new("Game haptic profile", "Default", State.Optional, "Uses built-in settings.") :
                x.ProfileCompatible ? new("Game haptic profile", "Saved", State.Confirmed, "Saved profile passed compatibility checks; physical fidelity unverified.") :
                new("Game haptic profile", "Needs setup", State.Attention, "Saved profile incompatible or unreadable."),
            x.Desktop ? new("AI adaptive profiling", "Not applicable", State.NotApplicable, "AI profiling is for individual games.") :
                !available ? new("AI adaptive profiling", "Unavailable", State.Attention, "Resolve the installation first.") :
                !x.ExplicitFeed ? new("AI adaptive profiling","Not applicable",State.NotApplicable,"Only supported engine integration uses adaptive profiling.") :
                x.ProfilerFilesPresent ? new("AI adaptive profiling", "Files present", State.Unknown, "Integrity checked before use; model performance is unverified.") :
                new("AI adaptive profiling", "Not installed", State.Optional, "Optional AI for game-specific profile creation, not required during gameplay."),
            x.Desktop ? new("Phone game controls", "Not applicable", State.NotApplicable, "Controller-only play does not need game approval.") :
                !available ? new("Phone game controls", "Unavailable", State.Attention, "Resolve the installation first.") :
                x.ApprovedPhones==0 ? new("Phone game controls", "Not shared", State.Optional, "Approve this game for a paired phone.") :
                new("Phone game controls", $"Shared · {x.ApprovedPhones}", State.Confirmed, "Approved paired phones; live session authorization still required."),
            x.ApolloReachable ? new("Remote play", "Host reachable", State.Confirmed, "Apollo responds. The phone verifies the app link and stream separately.") :
                new("Remote play", "Host unverified", State.Unknown, "Check Apollo in Remote play settings.")
        ];
    }
}
