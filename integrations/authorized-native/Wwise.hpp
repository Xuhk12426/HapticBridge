#pragma once
// Source-level adapter for a licensed Wwise C++ SDK and authorized game source.
#include "Feed.hpp"
#include "EffectPcm.hpp"
#include <AK/SoundEngine/Common/AkSoundEngine.h>
#include <AK/SoundEngine/Common/AkCallback.h>
#include <AK/SoundEngine/Common/IAkPlugin.h>

namespace hb {
// The developer owns this stable cookie until the SDK has delivered the end
// callback OR the sound engine has been shut down and callbacks are quiescent.
// Do not destroy, move, or reuse it while a callback could still refer to it.
struct WwiseEndSignal {
    std::atomic<bool> ended{false};
    mutable std::atomic<bool> finalDrained{false};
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
    double authoredLevel,double confidence,std::optional<Spatial> position,std::optional<Spectrum> spectrum={}) {
    if(playing==AK_INVALID_PLAYING_ID || signal.ended.load(std::memory_order_acquire)) {
        voice.end();return false;
    }
    return voice.tick(authoredLevel,confidence,position,spectrum);
}
// A dedicated in-place Wwise source/effect plug-in supplies its own stable
// mailbox to the corresponding playing ID, and calls offerPlanar from Execute
// with GetChannel pointers, uValidFrames and the negotiated sample rate.
// This only observes sample data; the plug-in must pass the audio unchanged.
// Do NOT attach one mailbox to a mixed master bus or reuse one across IDs.
// Version-specific plug-in registration/build still requires the licensed SDK.
// Source-level SDK bridge for a developer-owned in-place Effect::Execute.
// Buffer layout from Audiokinetic's official WoaGainFX sample. This function
// reads the negotiated planar float frame only, never modifies it or its
// state. Confirm signatures against the exact SDK before compiling/using.
inline bool captureWwiseEffectBuffer(EffectMailbox& mailbox,AkAudioBuffer* buffer,AkUInt32 sourceRate) noexcept {
    if(!buffer||!buffer->HasData()||buffer->uValidFrames<16||buffer->uValidFrames>buffer->MaxFrames())return false;
    AkUInt32 channels=buffer->NumChannels();if(channels<1||channels>2)return false;
    const float* planar[2]{};for(AkUInt32 i=0;i<channels;i++)planar[i]=static_cast<const float*>(buffer->GetChannel(i));
    return mailbox.offerPlanar(planar,buffer->uValidFrames,channels,sourceRate);
}
inline bool pollWwiseSpectrum(Voice& voice,AkPlayingID playing,const WwiseEndSignal& signal,
    EffectMailbox& mailbox,double normalizedGain,double confidence,std::optional<Spatial> position) {
    if(playing==AK_INVALID_PLAYING_ID){voice.end();return false;}
    bool ended=signal.ended.load(std::memory_order_acquire);
    if(ended&&(signal.finalDrained.exchange(true,std::memory_order_acq_rel)||!voice.isTransient())){voice.end();return false;}
    if(!(normalizedGain>=0&&normalizedGain<=1)){if(ended)voice.end();return false;}
    EffectWindow window;
    bool published=false;
    if(mailbox.take(window,voice.isTransient())){
        double rms=0;auto spectrum=analyze(window,rms);
        // No level invented from a missing/expired window. An already-ended
        // short physical cue may still have a fresh, measured attack; forward
        // it before Stop so the receiver's transient-preserving queue can act.
        if(spectrum)published=voice.tick(rms*normalizedGain,confidence,position,spectrum);
        else if(!ended&&measuredSilence(window))published=voice.tick(0,confidence,position);
        else if(!measuredSilence(window))voice.end();
    }
    if(ended)voice.end();
    return published;
}
}
