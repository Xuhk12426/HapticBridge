// Independent asynchronous-backend lifecycle regression. No game or audio assets.
#include <AL/al.h>
#include <AL/alc.h>
#include <chrono>
#include <thread>
#include <array>
#include <cstring>
int main(int argc,char** argv){
    auto* device=alcOpenDevice(nullptr);
    if(!device)return 1;
    auto* context=alcCreateContext(device,nullptr);
    if(!context||!alcMakeContextCurrent(context))return 2;
    const bool allocated=argc>1&&std::strcmp(argv[1],"allocated")==0;
    std::array<ALuint,32> sources{},buffers{};
    if(allocated){
        alGenSources(sources.size(),sources.data());
        alGenBuffers(buffers.size(),buffers.data());
        if(alGetError()!=AL_NO_ERROR)return 4;
        // Failed host setup: allocated but never started any audio voices.
        for(unsigned i=0;i<sources.size();i++)alSourcei(sources[i],AL_BUFFER,buffers[i]);
    }
    std::this_thread::sleep_for(std::chrono::milliseconds(30));
    if(allocated){alDeleteSources(sources.size(),sources.data());alDeleteBuffers(buffers.size(),buffers.data());if(alGetError()!=AL_NO_ERROR)return 5;}
    if(argc>1&&!allocated)return 0; // host process can terminate without explicit teardown
    alcMakeContextCurrent(nullptr);
    alcDestroyContext(context);
    if(!alcCloseDevice(device))return 3;
    return 0;
}
