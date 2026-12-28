#pragma once
// Source-level adapter for the licensed FMOD Studio 2.04 C++ SDK.
// Include only in a developer-owned sample; no proprietary SDK files shipped.
#include "Feed.hpp"
#include <fmod_studio.hpp>

namespace hb {
// Caller owns and retains the actual EventInstance until detach/end; never
// poll a pointer after release. Caller chooses the actual listener association
// and supplies its coordinate convention as a unit right vector.
inline bool pollFmod(Voice& voice, FMOD::Studio::EventInstance& event,
    FMOD::Studio::System& studio, int listenerIndex, Vec3 listenerRight,
    double authoredLevel, double confidence) {
    FMOD_STUDIO_PLAYBACK_STATE state{};
    if(event.getPlaybackState(&state)!=FMOD_OK || state==FMOD_STUDIO_PLAYBACK_STOPPED) {
        voice.end(); return false;
    }
    if(state==FMOD_STUDIO_PLAYBACK_STARTING) return false;
    bool paused=false;
    if(event.getPaused(&paused)!=FMOD_OK || paused) {voice.end();return false;}
    int count=0; unsigned int mask=0;
    FMOD_3D_ATTRIBUTES emitter{},listener{};
    const bool known=listenerIndex>=0 && listenerIndex<32 &&
        studio.getNumListeners(&count)==FMOD_OK && listenerIndex<count &&
        event.getListenerMask(&mask)==FMOD_OK && (mask&(1u<<listenerIndex))!=0 &&
        event.get3DAttributes(&emitter)==FMOD_OK &&
        studio.getListenerAttributes(listenerIndex,&listener)==FMOD_OK;
    // Only the game author can select a listener and map audible event level.
    // This is not a measured mix-bus gain; never estimate hardware amplitude.
    auto vec=[](FMOD_VECTOR v){return Vec3{v.x,v.y,v.z};};
    return voice.tick(authoredLevel,confidence,known?
        std::optional<Spatial>{{vec(emitter.position),vec(listener.position),listenerRight}}:std::nullopt);
}
}
