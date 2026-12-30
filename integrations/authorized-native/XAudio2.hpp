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
// The owner supplies the actual format storage size for extensible PCM.
// Never guess encoded ADPCM/XMA or dereference an unproven extended format.
inline std::optional<XAudioPcmView> xAudioPcmView(const XAUDIO2_BUFFER& b,const WAVEFORMATEX& f,
    std::size_t formatBytes=sizeof(WAVEFORMATEX))noexcept{
    if(formatBytes<16)return {};
    unsigned width=f.wBitsPerSample/8,tag=f.wFormatTag,bits=f.wBitsPerSample;
    if(f.wBitsPerSample!=width*8||f.nBlockAlign!=width*f.nChannels)return {};
    if(tag==WAVE_FORMAT_EXTENSIBLE){
        if(formatBytes<sizeof(WAVEFORMATEXTENSIBLE)||f.cbSize<sizeof(WAVEFORMATEXTENSIBLE)-sizeof(WAVEFORMATEX))return {};
        WAVEFORMATEXTENSIBLE ext{};std::memcpy(&ext,&f,sizeof(ext));
        // Standard KSDATAFORMAT_SUBTYPE_PCM / IEEE_FLOAT base GUID; the
        // Data1 field is the exact WAVE_FORMAT_* identifier.
        const unsigned char suffix[]={0x80,0,0,0xaa,0,0x38,0x9b,0x71};
        if(ext.SubFormat.Data2!=0||ext.SubFormat.Data3!=0x0010||
            std::memcmp(ext.SubFormat.Data4,suffix,sizeof(suffix)))return {};
        tag=ext.SubFormat.Data1;bits=ext.Samples.wValidBitsPerSample;
        if(!bits||bits>f.wBitsPerSample)return {};
        if(ext.dwChannelMask){
            auto mask=ext.dwChannelMask;unsigned count=0;while(mask){mask&=mask-1;++count;}
            if(count!=f.nChannels)return {};
        }
    }
    if((tag!=WAVE_FORMAT_PCM||width<1||width>4)&&(tag!=WAVE_FORMAT_IEEE_FLOAT||width!=4||bits!=32))return {};
    XAudioPcmView p{b.pAudioData,b.AudioBytes,width,f.nChannels,f.nSamplesPerSec,b.PlayBegin,b.PlayLength,b.LoopBegin,b.LoopLength,b.LoopCount,
        tag==WAVE_FORMAT_PCM&&width==4,bits};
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
       view.loopBegin!=buffer.LoopBegin||view.loopLength!=buffer.LoopLength||view.loopCount!=buffer.LoopCount){effect.end();return false;}
    EffectWindow window;
    if(!view.snapshot(state.SamplesPlayed-confirmedBufferStart,window)){effect.end();return false;}
    double rms=0;auto spectrum=analyze(window,rms);
    if(spectrum)return effect.tick(rms*gain,confidence,position,spectrum);
    if(measuredSilence(window))return effect.tick(0,confidence,position);
    effect.end();return false;
}
}
