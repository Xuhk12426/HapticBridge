// Independent public API regression: async null backend, streaming queue,
// concurrent voices, source reuse, context/device reopen and process exit.
// No game files, audio assets, or internal OpenAL types.
#include <AL/al.h>
#include <AL/alc.h>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <thread>
#include <vector>
#include <cstdint>
static bool check(const char* where) {
    ALenum e=alGetError();
    if(e!=AL_NO_ERROR)std::fprintf(stderr,"%s error %04x\n",where,e);
    return e==AL_NO_ERROR;
}
static int experiment(bool earlyExit,bool simultaneous) {
    for(int cycle=0;cycle<3;++cycle){
        auto* device=alcOpenDevice(nullptr);
        auto* ctx=device?alcCreateContext(device,nullptr):nullptr;
        if(!ctx||!alcMakeContextCurrent(ctx))return 1;
        std::array<ALuint,24> sources{};
        std::array<ALuint,6> buffers{};
        alGenSources(sources.size(),sources.data());
        alGenBuffers(buffers.size(),buffers.data());
        for(unsigned b=0;b<buffers.size();++b){
            std::vector<int16_t> pcm(768);
            for(unsigned n=0;n<pcm.size();++n)pcm[n]=int16_t(4000*std::sin((n+.3)*(.05+.03*b)));
            alBufferData(buffers[b],AL_FORMAT_MONO16,pcm.data(),pcm.size()*sizeof(int16_t),48000);
        }
        if(!check("setup"))return 2;
        for(unsigned i=0;i<sources.size();++i){
            alSource3f(sources[i],AL_POSITION,float(i%5)-2.f,0.f,-1.f);
            alSourcef(sources[i],AL_GAIN,.2f+.03f*(i%10));
            if(i%2){alSourceQueueBuffers(sources[i],buffers.size(),buffers.data());}
            else {alSourcei(sources[i],AL_BUFFER,buffers[i%buffers.size()]);alSourcei(sources[i],AL_LOOPING,AL_TRUE);}
        }
        alSourcePlayv(sources.size(),sources.data());
        if(!check("play"))return 3;
        std::this_thread::sleep_for(std::chrono::milliseconds(30));
        if(simultaneous){
            bool secondaryOk=false;
            std::thread secondary([&]{
                auto* d=alcOpenDevice(nullptr);
                if(!d)return;
                auto* c=alcCreateContext(d,nullptr);
                std::this_thread::sleep_for(std::chrono::milliseconds(25));
                if(c)alcDestroyContext(c);
                const bool closed=alcCloseDevice(d)==ALC_TRUE;
                secondaryOk = c != nullptr && closed;
            });
            secondary.join();
            if(!secondaryOk)return 7;
        }
        for(int poll=0;poll<5;++poll){
            for(unsigned i=1;i<sources.size();i+=2){
                ALint processed{};
                alGetSourcei(sources[i],AL_BUFFERS_PROCESSED,&processed);
                while(processed-->0){
                    ALuint b{};alSourceUnqueueBuffers(sources[i],1,&b);alSourceQueueBuffers(sources[i],1,&b);
                }
                ALint state{};alGetSourcei(sources[i],AL_SOURCE_STATE,&state);
                if(state==AL_STOPPED)alSourcePlay(sources[i]);
            }
            for(unsigned i=0;i<sources.size();i+=2){
                alSource3f(sources[i],AL_POSITION,float(poll)-2.f,0.f,-1.f);
                if(poll==1)alSourcePause(sources[i]);
                if(poll==2)alSourcePlay(sources[i]);
                if(poll==3)alSourceStop(sources[i]);
                if(poll==4)alSourcePlay(sources[i]);
            }
            if(!check("service"))return 4;
            std::this_thread::sleep_for(std::chrono::milliseconds(15));
        }
        if(earlyExit&&cycle==2)return 0;
        alSourceStopv(sources.size(),sources.data());
        alDeleteSources(sources.size(),sources.data());
        alDeleteBuffers(buffers.size(),buffers.data());
        if(!check("cleanup"))return 5;
        alcMakeContextCurrent(nullptr);
        alcDestroyContext(ctx);
        if(!alcCloseDevice(device))return 6;
    }
    return 0;
}
int main(int argc,char** argv){
    return experiment(argc>1&&!std::strcmp(argv[1],"early"),argc>1&&!std::strcmp(argv[1],"multi"));
}
