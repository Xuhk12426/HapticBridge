using HapticBridge.Audio.Wasapi;

namespace HapticBridge.UI.Views;

internal static class PlaybackPathPresentation
{
    // The preference is deliberately not an active-path report. A fresh
    // backend block is required for rendered engine/stereo status, and native
    // priority is above both. An absent model never becomes an AI claim.
    internal static string Describe(bool active,bool native,bool diagnostic,
        SpatialPlaybackTelemetry.Path recent,bool primaryConfigured,bool primaryLive,bool stereoRecent,bool spatialConfigured,bool standardReady,bool partialEngine=false,bool observationOnly=false)
    {
        if(!active)return "No active haptic session";
        if(diagnostic)return "Controller test output active";
        if(native)return "Native haptics active";
        if(recent==SpatialPlaybackTelemetry.Path.Engine&&primaryLive)return partialEngine?"Partial game effects active · some effects may be missing":"Game-derived haptics active";
        if(recent==SpatialPlaybackTelemetry.Path.Stereo&&stereoRecent)
            return observationOnly?"Stereo V2 active · engine feed observation-only":primaryConfigured?"Stereo V2 fallback active · waiting for game effects":"Stereo V2 active";
        if(recent==SpatialPlaybackTelemetry.Path.LegacyStereo&&stereoRecent)return "Legacy V1 stereo active";
        if(observationOnly)return stereoRecent?"Engine feed observation-only · stereo capture ready":"Engine feed observation-only · waiting for stereo";
        if(primaryConfigured)return primaryLive?(partialEngine?"Partial game effects connected · waiting for rendered output":"Game effects connected · waiting for rendered output"):
            stereoRecent?"Waiting for game effects · stereo capture ready":"Waiting for game effects · no stereo data";
        if(spatialConfigured)return stereoRecent?"Stereo capture ready · waiting for rendered output":"Waiting for stereo capture";
        return standardReady?"Native / standard output ready":"Waiting for haptic output";
    }
}
