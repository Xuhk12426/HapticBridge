#pragma once
// OpenAL-specific source acquisition; the worker/transport is shared
// with other authorized middleware. SDK calls stay on the owning context.
#include "OpenAL.hpp"
#include "SourceSnapshotPump.hpp"

namespace hb {
using OpenALObservation=SourceObservation;
using OpenALSnapshot=SourceSnapshot;
class OpenALSnapshotPump : public SourceSnapshotPump {
public:
    explicit OpenALSnapshotPump(const std::filesystem::path& log)
        :SourceSnapshotPump(log,Adapter::OpenAL,"openal.sound."){}
    // Call on the owning context thread, after the game's AL error checks.
    // An AL source's gain and distance multiplier are not waveform RMS.
    static bool read(ALuint source, bool spatial, bool knownCenter, OpenALObservation& o) noexcept {
        if(!alcGetCurrentContext() || !alIsSource(source))return false;
        ALint state=AL_INITIAL,relative=AL_FALSE; ALfloat gain=0,x=0,y=0,z=0,listener[3]{},orient[6]{};
        alGetSourcei(source,AL_SOURCE_STATE,&state);alGetSourcef(source,AL_GAIN,&gain);
        if(alGetError()!=AL_NO_ERROR||state!=AL_PLAYING||!std::isfinite(gain)||gain<0)return false;
        o.level=std::clamp<double>(gain,0,1);o.confidence=.25;
        if(knownCenter){o.pan=0;o.hasPan=true;o.confidence=1;return true;}
        if(!spatial)return true;
        alGetSourcei(source,AL_SOURCE_RELATIVE,&relative);alGetSource3f(source,AL_POSITION,&x,&y,&z);
        if(relative==AL_FALSE){alGetListenerfv(AL_POSITION,listener);alGetListenerfv(AL_ORIENTATION,orient);}
        if(alGetError()!=AL_NO_ERROR)return false;
        std::optional<double> pan;
        if(relative==AL_TRUE){o.coordinates=Spatial{{x,y,z},{0,0,0},{1,0,0}};pan=project(o.coordinates);}
        else if(relative==AL_FALSE){
            auto right=cross({orient[0],orient[1],orient[2]},{orient[3],orient[4],orient[5]});auto n=std::sqrt(norm2(right));
            if(std::isfinite(n)&&n>1e-6){o.coordinates=Spatial{{x,y,z},{listener[0],listener[1],listener[2]},{right.x/n,right.y/n,right.z/n}};pan=project(o.coordinates);}
            // Optional engine-specific distance attenuation is intentionally
            // not inferred here (distance models and gain limits vary).
        }
        if(pan){o.pan=*pan;o.hasPan=true;o.hasCoordinates=true;o.confidence=1;}
        return true;
    }
};
}
