#pragma once
// Public Unreal Engine 5.5 SoundEffectSource.h API bridge, source-level only
// until compiled and run in a licensed exact Unreal game project.
// In the developer's FSoundEffectSource::Init, use init; in ProcessAudio,
// use process. Game owner supplies one tap per specific approved source,
// not a global preset that conflates multiple playing instances.
#include "UnrealSourceTap.hpp"
#include "Sound/SoundEffectSource.h"
namespace hb {
inline bool initUnreal55(UnrealSourceTap& tap,const FSoundEffectSourceInitData& data,bool authorized)noexcept{
    if(data.NumSourceChannels<1||!std::isfinite(data.SampleRate)||data.SampleRate<8000||data.SampleRate>192000)
        return tap.init(0,0,false);
    return tap.init(unsigned(data.NumSourceChannels),unsigned(data.SampleRate),authorized);
}
inline bool processUnreal55(UnrealSourceTap& tap,const FSoundEffectSourceInputData& data,float* output)noexcept{
    return tap.process(data.InputSourceEffectBufferPtr,output,data.NumSamples);
}
}
