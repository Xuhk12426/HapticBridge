namespace HapticBridge.Core.Spatial;

public enum ProfileRoute { Engine, MixedStereo }
public enum ObservationRoute { All, Engine, MixedStereo }

public static class ObservationConsent
{
    // The legacy general observation permission is retained for isolated
    // engine evidence only. Mixed PCM may include speech and requires its
    // own explicit opt-in. Absence of a feed never expands engine consent.
    public static ObservationRoute? Select(bool engineConfigured,bool engineOptIn,bool diagnosticsOptIn)
        =>engineConfigured&&engineOptIn
            ?diagnosticsOptIn?ObservationRoute.All:ObservationRoute.Engine
            :diagnosticsOptIn?ObservationRoute.MixedStereo:null;
}

// Only the authorized engine route persists adaptive profiles. The original
// unscoped engine profiles remain readable, never overwritten. Universal
// stereo fallback cannot acquire a profile store or require local inference.
public static class RouteProfiles
{
    public static ProfileRoute Select(bool legacySpatial,bool hasLog,bool autoExporter,EventAdapter? adapter,bool preferEffects)
        =>!legacySpatial&&(adapter==null?hasLog:preferEffects&&(hasLog||autoExporter))
            ?ProfileRoute.Engine:ProfileRoute.MixedStereo;
    public static string Root(string root,ProfileRoute route)=>route==ProfileRoute.Engine?
        Path.Combine(root,"engine-profiles"):throw new InvalidOperationException("Universal stereo fallback has no profile store.");
    public static ProfileStore Store(string root,ProfileRoute route)=>new(Root(root,route));
    public static SpatialProfile? Load(string root,Game game,ProfileRoute route,bool previous=false,string? runtimeFingerprint=null)
    {
        if(route==ProfileRoute.MixedStereo)return null;
        var store=Store(root,route);var scoped=store.Load(game.Id,previous);
        if(scoped!=null){if(scoped.Route is {} actual&&actual!=route)throw new InvalidDataException("Profile belongs to another acquisition route.");return scoped.RuntimeAdapterFingerprint==runtimeFingerprint?scoped:null;}
        if(previous&&store.Load(game.Id)!=null)return null;
        var legacy=new ProfileStore(root).Load(game.Id,previous);
        if(legacy==null||legacy.RuntimeAdapterFingerprint!=runtimeFingerprint)return null;
        if(legacy.Route is {} routeTag)return routeTag==route?legacy:null;
        // An old learned authorized event route is source-specific. Older
        // unscoped generic stereo profiles belong only to the stereo route.
        bool engine=legacy.Graph?.Routes.Any(r=>r.EventProvenance?.StartsWith("AuthorizedFeed.",StringComparison.Ordinal)==true||r.EventProvenance is "HB_DIG_V1" or "Minetest.devtest.cue-v2")==true;
        return engine?legacy:null;
    }
}

// Both configurations use the same renderer implementation, but only the
// selected route generates output for any block. The alternative is allocated
// at session creation and reset on ownership change; no loading or inference
// on the capture callback. A partially integrated legacy session retains its
// existing hybrid behavior when no separate exclusive fallback is supplied.
public sealed class SpatialSessionRenderer
{
    private static readonly short[] Silence=new short[480];
    private readonly SpatialEngine main;
    private readonly SpatialEngine? fallback;
    private SpatialEngine selected;
    public SpatialSessionRenderer(SpatialProfile profile,SpatialProfile? stereoFallback=null)
    {
        main=new(profile);
        fallback=stereoFallback==null?null:new SpatialEngine(stereoFallback);
        selected=main;
    }
    public ReadOnlySpan<Feature> Features=>selected.Features;
    public ReadOnlySpan<Feature> FineFeatures=>selected.FineFeatures;
    public void Discontinuity(){main.Discontinuity();fallback?.Discontinuity();}
    public SpatialEvent Render(ReadOnlySpan<short> pcm,Span<short> output,ReadOnlySpan<Emitter> events,long now,bool engineOwned)
    {
        var next=fallback!=null&&!engineOwned?fallback:main;
        if(next!=selected){Discontinuity();selected=next;}
        // Defense in depth: even a caller accidentally presenting a real
        // listening block cannot inject mixed audio into exclusive ownership.
        return selected.Render(fallback!=null&&engineOwned?Silence:pcm,output,next==fallback?default:events,now);
    }
}
