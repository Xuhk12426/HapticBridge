#include "../../integrations/authorized-native/OpenALSnapshotPump.hpp"
#include <cassert>
#include <iostream>
using namespace hb;
int main(int argc,char**argv){
    if(argc!=2)return 2;
    ALCdevice* dev=alcOpenDevice(nullptr);assert(dev);
    ALCcontext* context=alcCreateContext(dev,nullptr);assert(context&&alcMakeContextCurrent(context));
    ALuint buffer=0,sources[2]{};alGenBuffers(1,&buffer);alGenSources(2,sources);
    short samples[2400]{};for(int i=0;i<2400;i++)samples[i]=static_cast<short>(4000*std::sin(6.283185307179586*110*i/48000));
    alBufferData(buffer,AL_FORMAT_MONO16,samples,sizeof(samples),48000);
    for(int i=0;i<2;i++){alSourcei(sources[i],AL_BUFFER,buffer);alSourcei(sources[i],AL_LOOPING,AL_TRUE);alSourcef(sources[i],AL_GAIN,.3f);alSource3f(sources[i],AL_POSITION,i?2:-2,0,0);alSourcePlay(sources[i]);}
    const ALfloat orientation[]={0,0,-1,0,1,0};alListenerfv(AL_ORIENTATION,orientation);assert(alGetError()==AL_NO_ERROR);
    {
        OpenALSnapshotPump pump(std::filesystem::path(argv[1])/"OpenALSnapshot.jsonl");
        auto frame=[&](bool both){OpenALSnapshot snapshot{};snapshot.stamp=std::chrono::steady_clock::now();
            for(int i=0;i<(both?2:1);i++){OpenALObservation o{static_cast<std::uint64_t>(i+1),i?"second":"first",Category::Impact};assert(OpenALSnapshotPump::read(sources[i],true,false,o));assert(o.hasPan&&o.confidence==1);o.window.frames=1024;o.window.channels=1;o.window.rate=48000;for(unsigned n=0;n<o.window.frames;n++)o.window.pcm[n]=samples[n]/32768.f;snapshot.observations[snapshot.count++]=o;}
            assert(pump.offer(snapshot));std::this_thread::sleep_for(std::chrono::milliseconds(25));};
        frame(true);alSource3f(sources[0],AL_POSITION,2,0,0);frame(true);alSourceStop(sources[1]);frame(false);alSourceStop(sources[0]);
        OpenALSnapshot empty{};empty.stamp=std::chrono::steady_clock::now();assert(pump.offer(empty));std::this_thread::sleep_for(std::chrono::milliseconds(40));assert(pump.published()>=5);
        assert(pump.dropped()==0);
    }
    {
        // Actual second playback of a numeric asset ID previously unknown to
        // the source adapter. The game/SDK owns this stable identity, not ALuint.
        OpenALSnapshotPump discovery(std::filesystem::path(argv[1])/"OpenALDiscovery.jsonl");
        alSourcePlay(sources[0]);
        OpenALSnapshot snapshot{};snapshot.stamp=std::chrono::steady_clock::now();
        OpenALObservation effect{7,nullptr,Category::Unknown};effect.stableId=321;effect.hasStableId=true;
        const std::string sourceHint="author source role";std::copy(sourceHint.begin(),sourceHint.end(),effect.sourceHint.begin());
        assert(OpenALSnapshotPump::read(sources[0],true,false,effect)&&effect.hasCoordinates);
        effect.window.frames=1024;effect.window.channels=1;effect.window.rate=48000;
        for(unsigned i=0;i<effect.window.frames;i++)effect.window.pcm[i]=samples[i]/32768.f;
        snapshot.observations[snapshot.count++]=effect;assert(discovery.offer(snapshot));
        std::this_thread::sleep_for(std::chrono::milliseconds(40));
        alSourceStop(sources[0]);OpenALSnapshot empty{};empty.stamp=std::chrono::steady_clock::now();assert(discovery.offer(empty));
        std::this_thread::sleep_for(std::chrono::milliseconds(40));assert(discovery.published()>0);
    }
    alDeleteSources(2,sources);alDeleteBuffers(1,&buffer);alcMakeContextCurrent(nullptr);alcDestroyContext(context);alcCloseDevice(dev);
    std::cout<<"PASS bounded audio-thread snapshot to worker publication\n";
}
