namespace HapticBridge.Core.Spatial;

// UI is still a nuisance classification by default. The explicit evidence-bound route marker
// is separate from semantic classification: a menu click may be intentional
// feedback, whereas a UI-owned death vocal, music or dialogue is not. Never
// automatically promote a name, bus, model label, or old Ui profile here.
internal static class IntentionalUi
{
    internal static bool IsAuthorized(string? provenance)=>provenance is
        "AuthorizedFeed.Generic" or "AuthorizedFeed.FmodStudio" or "AuthorizedFeed.Wwise" or
        "AuthorizedFeed.OpenAL" or "AuthorizedFeed.FmodEx";
    internal static bool IsRoute(Route route,string id,string provenance)=>route.IntentionalUiCue&&
        route.Source==SourceBand.Event&&route.Match==Sound.Ui&&!route.Suppress&&route.EventId==id&&
        route.EventProvenance==provenance&&IsAuthorized(provenance);
    internal static bool HasValidatedSource(SpatialProfile profile,Route route)
    {
        if(profile.Route!=ProfileRoute.Engine||profile.Graph==null||profile.Graph.StereoFallback&&!profile.Graph.PreferAuthorizedEffects||
            string.IsNullOrEmpty(profile.GameId)||string.IsNullOrEmpty(profile.Build)||
            route.EventId==null||!IsAuthorized(route.EventProvenance)||profile.Classifications==null)return false;
        foreach(var row in profile.Classifications)
            if(row.Certain&&row.Category==Sound.Ui&&row.Id==route.EventId&&row.Provenance==route.EventProvenance&&
                row.Evidence==route.IntentionalUiEvidence&&
                (row.RuntimeBinding!=null||row.SourceName!=null&&(row.SourceBus!=null||!DiscoveryEvidenceGate.OwnerOrTransportHint(row.SourceRoleHint)))&&
                (profile.RuntimeAdapterFingerprint==null||row.RuntimeBinding!=null))return true;
        return false;
    }
    internal static bool HasRoute(SpatialProfile profile,string id,string provenance)
    {
        if(profile.Graph==null)return false;
        foreach(var route in profile.Graph.Routes)
            if(IsRoute(route,id,provenance)&&HasValidatedSource(profile,route))return true;
        return false;
    }
    // Used on the actual source before accepting positive feedback or runtime
    // ownership. The exact classifier must still match current attribution;
    // the route's opt-in is not evidence that the incoming event is its source.
    internal static bool Allows(SpatialProfile profile,Emitter emitter)
    {
        if(emitter.Category is not(Sound.Unknown or Sound.Ui)||!HasRoute(profile,emitter.Id,emitter.Provenance)||
            emitter.Attribution is {Available:false}||emitter.Level>0&&!EventSpectrum.Valid(emitter.Spectrum))return false;
        foreach(var row in profile.Classifications!)
            if(row.Category==Sound.Ui&&row.Matches(emitter,profile)&&
                // Legacy source data cannot inherit positive menu authority
                // from an omitted descriptive identity. Typed data is already
                // bound to the exact relation and launch by Matches.
                (row.RuntimeBinding!=null||emitter.Phase==Phase.Stop||
                    Equal(row.SourceName,emitter.Discovery?.Name)&&
                    (row.SourceBus==null||Equal(row.SourceBus,emitter.Discovery?.Bus))&&
                    (row.SourceRoleHint==null||Equal(row.SourceRoleHint,emitter.Discovery?.SourceHint))))return true;
        return false;
    }
    private static bool Equal(string? a,string? b)=>a!=null&&a.Equals(b,StringComparison.OrdinalIgnoreCase);
}
