// Optional bootstrap for a permitted existing mod host that already supplies
// a live FMOD Studio EventInstance. The host owns all handles and synchronizes
// access with teardown. Call only on its game/update thread, never a mixer
// callback. This does not intercept events, register callbacks, load a native
// library, create a Studio system, or assert source coverage.
using System;
using FMOD;
using FMOD.Studio;

namespace HapticBridge.RuntimeFmodStudio
{
    public enum PublicEventHostStatus
    {
        UnsupportedVersion,
        InvalidEvent,
        UnavailableSystem,
        BindingMismatch,
        Ready
    }

    public static class PublicEventHostBridge
    {
        // Studio::EventInstance::getSystem was added in FMOD 2.03.00.
        // Use the same explicit build switch as the existing FFT ABI adapter.
        // A legacy caller cannot promote a Core System to a Studio System.
        public static PublicEventHostStatus TryGetInitializedSystem(EventInstance hostEvent,
            out FMOD.Studio.System initialized)
        {
            initialized=default(FMOD.Studio.System);
#if HB_FMOD_203_PLUS
            if(!hostEvent.hasHandle())return PublicEventHostStatus.InvalidEvent;
            try
            {
                if(!hostEvent.isValid())return PublicEventHostStatus.InvalidEvent;
                // The event's channel group exposes the Core system via APIs
                // already present in 2.02. Verify the *actual* version before
                // invoking the 2.03-only Studio getter. A starting/virtual
                // event may not yet have a channel group; wait for a real one.
                if(hostEvent.getChannelGroup(out var group)!=RESULT.OK||!group.hasHandle()||
                    group.getSystemObject(out var observedCore)!=RESULT.OK||!observedCore.hasHandle())
                    return PublicEventHostStatus.UnavailableSystem;
                if(observedCore.getVersion(out var version)!=RESULT.OK||version!=(uint)FMOD.VERSION.number)
                    return PublicEventHostStatus.BindingMismatch;
                if(hostEvent.getSystem(out var candidate)!=RESULT.OK||!candidate.hasHandle()||!candidate.isValid())
                    return PublicEventHostStatus.UnavailableSystem;
                if(candidate.getCoreSystem(out var core)!=RESULT.OK||core.handle!=observedCore.handle)
                    return PublicEventHostStatus.BindingMismatch;
                initialized=candidate;
                return PublicEventHostStatus.Ready;
            }
            catch(EntryPointNotFoundException){return PublicEventHostStatus.BindingMismatch;}
            catch(DllNotFoundException){return PublicEventHostStatus.BindingMismatch;}
            catch(BadImageFormatException){return PublicEventHostStatus.BindingMismatch;}
#else
            return PublicEventHostStatus.UnsupportedVersion;
#endif
        }
    }
}
