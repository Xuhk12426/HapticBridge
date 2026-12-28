#pragma once
// OpenAL 1.1, for an authorized game that owns its context and source.
// No hook, global enumeration, error interception or foreign process access.
#include "Feed.hpp"
#include <AL/al.h>
#include <AL/alc.h>

namespace hb {
inline Vec3 cross(Vec3 a,Vec3 b) {return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}

// Call on the thread owning the current context, after the game's ordinary
// alGetError checks. Caller confirms a spatialized mono source; multi-channel
// buffers/direct output may not acquire the authored position in the mix.
// Level/category are authored values, not inferred from AL_GAIN or hardware.
inline bool pollOpenAL(Voice& voice,ALuint source,bool spatializedMono,double authoredLevel,double confidence) {
    if(alcGetCurrentContext()==nullptr || !alIsSource(source)){voice.end();return false;}
    ALint state=AL_INITIAL,relative=AL_FALSE;
    alGetSourcei(source,AL_SOURCE_STATE,&state);
    if(alGetError()!=AL_NO_ERROR || state!=AL_PLAYING){voice.end();return false;}
    if(!spatializedMono)return voice.tick(authoredLevel,std::min(confidence,.25));
    ALfloat x=0,y=0,z=0,listener[3]{},orientation[6]{};
    alGetSourcei(source,AL_SOURCE_RELATIVE,&relative);
    alGetSource3f(source,AL_POSITION,&x,&y,&z);
    if(relative==AL_FALSE){
        alGetListenerfv(AL_POSITION,listener);
        alGetListenerfv(AL_ORIENTATION,orientation);
    }
    if(alGetError()!=AL_NO_ERROR){voice.end();return false;}
    if(relative==AL_TRUE)
        return voice.tick(authoredLevel,confidence,Spatial{{x,y,z},{0,0,0},{1,0,0}});
    if(relative!=AL_FALSE)return voice.tick(authoredLevel,std::min(confidence,.25));
    auto right=cross({orientation[0],orientation[1],orientation[2]},
                    {orientation[3],orientation[4],orientation[5]});
    auto n=std::sqrt(norm2(right));
    if(!std::isfinite(n)||n<1e-6)return voice.tick(authoredLevel,std::min(confidence,.25));
    right={right.x/n,right.y/n,right.z/n};
    return voice.tick(authoredLevel,confidence,Spatial{{x,y,z},{listener[0],listener[1],listener[2]},right});
}
}
