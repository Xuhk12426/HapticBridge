// Public OpenAL 1.1 / SOFT loopback fixture with original nonmusical samples.
// Only static owned PCM is eligible; referenced buffer mutation and queueing
// must not silently inherit a previously computed stable identity.
#include <AL/al.h>
#include <AL/alc.h>
#include <AL/alext.h>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <thread>
int main(int argc,char** argv){
    if(argc!=2&&(argc!=3||std::strcmp(argv[2],"--distinct-devices")!=0))return 1;
    const bool distinct=argc==3;
    auto open=(LPALCLOOPBACKOPENDEVICESOFT)alcGetProcAddress(nullptr,"alcLoopbackOpenDeviceSOFT");
    auto render=(LPALCRENDERSAMPLESSOFT)alcGetProcAddress(nullptr,"alcRenderSamplesSOFT");
    if(!open||!render)return 2;
    auto file=std::fopen(argv[1],"wb");if(!file)return 3;
    // Allocate both handles while live so the second cannot reuse the first
    // allocation. Mix them sequentially; this is not simultaneous capture.
    ALCdevice* devices[2]{}; ALCdevice* unrelated=nullptr;
    if(distinct){devices[0]=open(nullptr);devices[1]=open(nullptr);
        unrelated=open(nullptr);
        if(!devices[0]||!devices[1]||!unrelated||devices[0]==devices[1]||
            unrelated==devices[0]||unrelated==devices[1])return 17;}
    for(int cycle=0;cycle<2;++cycle){
        auto d=distinct?devices[cycle]:open(nullptr);if(!d)return 4;
        const ALCint attrs[]={ALC_FORMAT_CHANNELS_SOFT,ALC_STEREO_SOFT,ALC_FORMAT_TYPE_SOFT,ALC_SHORT_SOFT,ALC_FREQUENCY,48000,0};
        auto c=alcCreateContext(d,attrs);if(!c||!alcMakeContextCurrent(c))return 5;
        auto subdata=(PFNALBUFFERSUBDATASOFTPROC)alGetProcAddress("alBufferSubDataSOFT");
        if(!subdata)return 6;
        if(cycle==0)std::printf("%s\n%s\n%s\n",alGetString(AL_VERSION),alGetString(AL_RENDERER),alGetString(AL_EXTENSIONS));
        std::array<ALshort,4800> mono{},changed{},stream{};
        std::array<ALshort,9600> stereo{};
        for(unsigned i=0;i<mono.size();++i){
            mono[i]=ALshort(8000*std::sin(.07*i)); changed[i]=ALshort(6000*std::sin(.23*i));
            stream[i]=ALshort(5000*std::sin(.39*i)); stereo[2*i]=ALshort(7000*std::sin(.19*i));
            stereo[2*i+1]=ALshort(3500*std::sin(.11*i));
        }
        ALuint b[4]{},s[5]{};alGenBuffers(4,b);alGenSources(5,s);
        alBufferData(b[0],AL_FORMAT_MONO16,mono.data(),sizeof mono,48000);
        alBufferData(b[1],AL_FORMAT_STEREO16,stereo.data(),sizeof stereo,48000);
        alBufferData(b[2],AL_FORMAT_MONO16,changed.data(),sizeof changed,48000);
        alBufferData(b[3],AL_FORMAT_MONO16,stream.data(),sizeof stream,48000);
        alSourcei(s[0],AL_BUFFER,b[0]);alSource3f(s[0],AL_POSITION,-1,0,-1);
        alSourcei(s[1],AL_BUFFER,b[0]);alSource3f(s[1],AL_POSITION,1,0,-1);
        alSourcei(s[2],AL_BUFFER,b[1]);alSourcei(s[3],AL_BUFFER,b[2]);
        // Modify the attached buffer before play. Any prior fingerprint is stale.
        subdata(b[2],AL_FORMAT_MONO16,stream.data(),0,sizeof stream);
        ALuint queue[]={b[3],b[3]}; alSourceQueueBuffers(s[4],2,queue);
        if(alGetError()!=AL_NO_ERROR)return 7;
        std::array<ALshort,480> out{};
        auto blocks=[&](int n){
            for(int block=0;block<n;++block){
                render(d,out.data(),240);
                if(std::fwrite(out.data(),sizeof(ALshort),out.size(),file)!=out.size())return false;
                std::this_thread::sleep_for(std::chrono::milliseconds(5));
            }return true;
        };
        alSourcePlay(s[0]);alSourcePlay(s[1]);alSourcePlay(s[2]);
        if(distinct&&cycle==0){
            if(!blocks(5)||!alcCloseDevice(unrelated)||!blocks(25))return 8;
        }else if(!blocks(30))return 8;
        alSourcePlay(s[0]);if(!blocks(5))return 9;
        alSourcef(s[0],AL_SEC_OFFSET,.04f);if(!blocks(30))return 10; // voice restart
        alSourcePlay(s[3]);if(!blocks(30))return 11; // invalidated fingerprint
        alSourcePlay(s[4]);if(!blocks(48))return 12; // queued source unsupported
        alSourceStopv(5,s);alDeleteSources(5,s);alDeleteBuffers(4,b);
        if(alGetError()!=AL_NO_ERROR)return 13;
        if(!blocks(5))return 14;
        alcMakeContextCurrent(nullptr);alcDestroyContext(c);if(!alcCloseDevice(d))return 15;
        std::this_thread::sleep_for(std::chrono::milliseconds(20));
    }
    return std::fclose(file)!=0?16:0;
}
