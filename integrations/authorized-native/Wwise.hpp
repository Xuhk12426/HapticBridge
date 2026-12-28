#pragma once
// Source-level adapter for a licensed Wwise C++ SDK and authorized game source.
#include "Feed.hpp"
#include <AK/SoundEngine/Common/AkSoundEngine.h>
#include <AK/SoundEngine/Common/AkCallback.h>

namespace hb {
// The developer owns this stable cookie until the SDK has delivered the end
// callback OR the sound engine has been shut down and callbacks are quiescent.
// Do not destroy, move, or reuse it while a callback could still refer to it.
struct WwiseEndSignal {
    std::atomic<bool> ended{false};
    WwiseEndSignal()=default;
    WwiseEndSignal(const WwiseEndSignal&)=delete;
    WwiseEndSignal& operator=(const WwiseEndSignal&)=delete;
};
inline void endedWwise(AkCallbackType type, AkCallbackInfo* info) {
    if(type==AK_EndOfEvent && info && info->pCookie)
        static_cast<WwiseEndSignal*>(info->pCookie)->ended.store(true,std::memory_order_release);
}
// Call once with a fresh cookie per event. A game already managing callbacks
// should invoke endedWwise from its own callback instead of replacing it.
inline AkPlayingID postWwise(AkUniqueID eventId,AkGameObjectID object,WwiseEndSignal& signal) {
    auto playing=AK::SoundEngine::PostEvent(eventId,object,AK_EndOfEvent,&endedWwise,&signal);
    if(playing==AK_INVALID_PLAYING_ID)signal.ended.store(true,std::memory_order_release);
    return playing;
}
// On the game update thread use the source/listener transforms and associated
// listener the game actually submits to SetPosition/SetListeners. Never infer
// playing voice coordinates from an event name or SoundBank.
inline bool pollWwise(Voice& voice,AkPlayingID playing,const WwiseEndSignal& signal,
    double authoredLevel,double confidence,std::optional<Spatial> position) {
    if(playing==AK_INVALID_PLAYING_ID || signal.ended.load(std::memory_order_acquire)) {
        voice.end();return false;
    }
    return voice.tick(authoredLevel,confidence,position);
}
}
