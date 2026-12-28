#include "../../integrations/authorized-native/OpenAL.hpp"
#include <cassert>
#include <chrono>
#include <iostream>

using namespace hb;
static void wait(){std::this_thread::sleep_for(std::chrono::milliseconds(20));}
template<typename F> static void accept(F f){for(int i=0;i<50;i++){if(f())return;wait();}throw std::runtime_error("enqueue failed");}

int main(int argc,char**argv){
    if(argc!=2)return 2;
    // Controlled null-output context, no game and no physical controller.
    ALCdevice* dev=alcOpenDevice(nullptr);assert(dev);
    ALCcontext* context=alcCreateContext(dev,nullptr);assert(context);
    assert(alcMakeContextCurrent(context));
    ALuint buffer=0,source=0;
    alGenBuffers(1,&buffer);alGenSources(1,&source);
    short samples[2400]{};
    for(int i=0;i<2400;i++)samples[i]=static_cast<short>(8000*std::sin(6.283185307179586*83*i/48000));
    alBufferData(buffer,AL_FORMAT_MONO16,samples,sizeof(samples),48000);
    alSourcei(source,AL_BUFFER,static_cast<ALint>(buffer));
    alSourcei(source,AL_LOOPING,AL_TRUE);
    ALfloat orientation[]={0,0,-1,0,1,0};
    alListenerfv(AL_ORIENTATION,orientation);
    alSource3f(source,AL_POSITION,-2,0,0);
    alSourcePlay(source);
    assert(alGetError()==AL_NO_ERROR);
    {
        Writer feed(std::filesystem::path(argv[1])/"OpenAL.jsonl",Adapter::OpenAL);
        Voice voice(feed,"positioned",Category::Impact);
        accept([&]{return pollOpenAL(voice,source,true,.35,1);});wait();
        alSource3f(source,AL_POSITION,2,0,0);
        accept([&]{return pollOpenAL(voice,source,true,.35,1);});wait();
        // Reverse listener forward axis: world +X becomes listener left.
        orientation[2]=1;alListenerfv(AL_ORIENTATION,orientation);
        accept([&]{return pollOpenAL(voice,source,true,.35,1);});wait();
        alSourcePause(source);assert(!pollOpenAL(voice,source,true,.35,1));wait();
        alSourcei(source,AL_SOURCE_RELATIVE,AL_TRUE);
        alSource3f(source,AL_POSITION,2,0,0);alSourcePlay(source);
        accept([&]{return pollOpenAL(voice,source,true,.35,1);});wait();
        // Explicit non-spatial source has no known direction.
        accept([&]{return pollOpenAL(voice,source,false,.35,1);});wait();
        alSourceStop(source);assert(!pollOpenAL(voice,source,true,.35,1));wait();
        assert(alGetError()==AL_NO_ERROR);
        feed.close();assert(!feed.failed()&&!feed.full());
    }
    alDeleteSources(1,&source);alDeleteBuffers(1,&buffer);
    alcMakeContextCurrent(nullptr);alcDestroyContext(context);alcCloseDevice(dev);
    std::cout<<"PASS actual OpenAL context/source polling, listener rotation, relative position, pause/resume, unknown and stop\n";
}
