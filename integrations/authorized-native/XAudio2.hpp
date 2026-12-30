#pragma once
// Developer-owned native Windows XAudio2 integration. Actual voice state
// is obtained through the documented SDK API; not an injected hook. Only
// attach to explicitly approved physical voice buffers and game-owned
// source/listener transforms. Version-specific SDK compilation and a real
// Windows title are necessary to qualify actual runtime support.
#include "XAudioPcm.hpp"
#include <xaudio2.h>
#include <mmreg.h>
namespace hb {
// WAVEFORMATEXTENSIBLE/ADPCM/XMA are deliberately rejected until the owner
// supplies verified decoded PCM and explicit format. Never decode arbitrary
// proprietary buffers by guessing their type.
inline std::optional<XAudioPcmView> xAudioPcmView(const XAUDIO2_BUFFER& b,const WAVEFORMATEX& f)noexcept{
    unsigned width=f.wBitsPerSample/8;
    if((f.wFormatTag!=WAVE_FORMAT_PCM||(width!=1&&width!=2))&&(f.wFormatTag!=WAVE_FORMAT_IEEE_FLOAT||width!=4))return {};
    if(f.wBitsPerSample!=width*8||f.nBlockAlign!=width*f.nChannels)return {};
    XAudioPcmView p{b.pAudioData,b.AudioBytes,width,f.nChannels,f.nSamplesPerSec,b.PlayBegin,b.PlayLength,b.LoopBegin,b.LoopLength,b.LoopCount};
    return p.valid()?std::optional<XAudioPcmView>{p}:std::nullopt;
}
// A game owner records the known actual stream sample offset at the start of
// this specific buffer. At EOS SamplesPlayed resets, and ExitLoop/Flush/seek
// require explicit invalidation/rebinding rather than inferred timing.
// Caller must pin original audio memory across this worker-side read.
inline bool pollXAudio2(Voice& effect,IXAudio2SourceVoice& source,const XAUDIO2_BUFFER& buffer,const XAudioPcmView& view,
    std::uint64_t confirmedBufferStart,bool running,double gain,double confidence,std::optional<Spatial> position){
    if(!running){effect.end();return false;}
    XAUDIO2_VOICE_STATE state{};
#if defined(HB_XAUDIO2_LEGACY_27)
    source.GetState(&state);
#else
    source.GetState(&state,0);
#endif
    if(!buffer.pContext||state.pCurrentBufferContext!=buffer.pContext||!state.BuffersQueued||state.SamplesPlayed<confirmedBufferStart){
        effect.end();return false;
    }
    if(!(gain>=0&&gain<=1)||view.data!=buffer.pAudioData||view.bytes!=buffer.AudioBytes||view.playBegin!=buffer.PlayBegin||view.playLength!=buffer.PlayLength||
       view.loopBegin!=buffer.LoopBegin||view.loopLength!=buffer.LoopLength||view.loopCount!=buffer.LoopCount)return false;
    EffectWindow window;
    if(!view.snapshot(state.SamplesPlayed-confirmedBufferStart,window)){effect.end();return false;}
    double rms=0;auto spectrum=analyze(window,rms);
    return spectrum&&effect.tick(rms*gain,confidence,position,spectrum);
}
}
