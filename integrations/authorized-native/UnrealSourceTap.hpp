#pragma once
// Developer-owned per-source effect observer for Unreal's native Audio Mixer.
// No master/submix analysis, UObject calls, disk or allocations on audio thread.
// The game owns this tap for one source instance and its lifetime, and passes
// the actual listener relationship from its authorized game-thread logic.
#include "EffectPcm.hpp"
namespace hb {
class UnrealSourceTap {
    EffectMailbox mailbox_;
    unsigned channels_{},rate_{};
    bool authorized_{};std::atomic<bool> closed_{false};
public:
    bool init(unsigned channels,unsigned rate,bool physicalSource)noexcept{
        channels_=channels;rate_=rate;
        authorized_=physicalSource&&channels>=1&&channels<=2&&rate>=8000&&rate<=192000;
        return authorized_;
    }
    // UE's source effect input count is total interleaved samples.
    // Always preserve original output, even when observation is disabled,
    // the source is multichannel, or the private mailbox is full.
    bool process(const float* input,float* output,int samples)noexcept{
        if(!input||!output||samples<0||samples>262144)return false;
        if(input!=output)std::memmove(output,input,std::size_t(samples)*sizeof(float));
        if(!authorized_||closed_.load(std::memory_order_acquire)||!channels_||samples%channels_)return false;
        return mailbox_.offerInterleaved(input,unsigned(samples)/channels_,channels_,rate_);
    }
    bool poll(Voice& voice,double gain,double confidence,std::optional<Spatial> position,bool ended=false){
        if(closed_.load(std::memory_order_acquire))return false;
        EffectWindow window;bool published=false;
        if((!ended||voice.isTransient())&&gain>=0&&gain<=1&&mailbox_.take(window,voice.isTransient())){
            double rms=0;auto spectrum=analyze(window,rms);
            if(spectrum)published=voice.tick(rms*gain,confidence,position,spectrum);
            else if(!ended&&measuredSilence(window))published=voice.tick(0,confidence,position);
            else if(!measuredSilence(window))voice.end();
        }
        if(ended){closed_.store(true,std::memory_order_release);voice.end();}
        return published;
    }
    unsigned dropped()const noexcept{return mailbox_.dropped();}
};
}
