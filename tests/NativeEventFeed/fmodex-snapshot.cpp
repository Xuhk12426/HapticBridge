// Real licensed FMOD Ex 4.44.27 runtime / header qualification.
// Original generated isolated PCM test tones, no external media.
#include "../../integrations/authorized-native/FmodExSnapshotPump.hpp"
#include <cassert>
#include <iostream>
using namespace hb;
int main(int argc,char**argv){
    if(argc!=2)return 2;
    FMOD_SYSTEM* sys=nullptr;assert(FMOD_System_Create(&sys)==FMOD_OK);
    unsigned version=0;assert(FMOD_System_GetVersion(sys,&version)==FMOD_OK&&version==0x00044427);
    assert(FMOD_System_SetOutput(sys,FMOD_OUTPUTTYPE_NOSOUND_NRT)==FMOD_OK);
    assert(FMOD_System_Init(sys,16,FMOD_INIT_NORMAL,nullptr)==FMOD_OK);
    int rate=0;assert(FMOD_System_GetSoftwareFormat(sys,&rate,nullptr,nullptr,nullptr,nullptr,nullptr)==FMOD_OK&&rate>0);
    std::array<std::array<std::int16_t,48000>,2> pcm{};
    FMOD_SOUND* sounds[2]{};
    FMOD_CHANNEL* channels[2]{};
    for(unsigned c=0;c<2;c++){
        for(unsigned i=0;i<pcm[c].size();i++)pcm[c][i]=static_cast<std::int16_t>(12000*std::sin(6.283185307179586*(c?5600:440)*i/48000));
        FMOD_CREATESOUNDEXINFO ex{};ex.cbsize=sizeof(ex);ex.length=pcm[c].size()*sizeof(std::int16_t);
        ex.format=FMOD_SOUND_FORMAT_PCM16;ex.defaultfrequency=48000;ex.numchannels=1;
        assert(FMOD_System_CreateSound(sys,reinterpret_cast<const char*>(pcm[c].data()),FMOD_OPENMEMORY|FMOD_OPENRAW|FMOD_SOFTWARE,&ex,&sounds[c])==FMOD_OK);
        assert(FMOD_System_PlaySound(sys,FMOD_CHANNEL_FREE,sounds[c],0,&channels[c])==FMOD_OK);
        assert(FMOD_Channel_SetVolume(channels[c],c?.2f:.5f)==FMOD_OK);
        assert(FMOD_Channel_SetPan(channels[c],c?1.f:-1.f)==FMOD_OK);
    }
    {
        FmodExSnapshotPump pump(sys,std::filesystem::path(argv[1])/ "FmodExSnapshot.jsonl");
        assert(pump.started(channels[0],sounds[0],1,"low",Category::Impact));
        assert(pump.started(channels[1],sounds[1],2,nullptr,Category::Unknown,"bright source"));
        for(int n=0;n<8;n++){assert(FMOD_System_Update(sys)==FMOD_OK);pump.tick();std::this_thread::sleep_for(std::chrono::milliseconds(14));}
        assert(FMOD_Channel_SetVolume(channels[0],.25f)==FMOD_OK);
        assert(FMOD_Channel_SetPan(channels[0],1.f)==FMOD_OK);
        for(int n=0;n<5;n++){assert(FMOD_System_Update(sys)==FMOD_OK);pump.tick();std::this_thread::sleep_for(std::chrono::milliseconds(14));}
        for(int i=0;i<2;i++){assert(FMOD_Channel_Stop(channels[i])==FMOD_OK);pump.stopped(channels[i]);}
        pump.tick();std::this_thread::sleep_for(std::chrono::milliseconds(40));
        assert(FMOD_System_PlaySound(sys,FMOD_CHANNEL_FREE,sounds[0],0,&channels[0])==FMOD_OK);
        assert(FMOD_Channel_SetVolume(channels[0],.5f)==FMOD_OK);assert(FMOD_Channel_SetPan(channels[0],-1.f)==FMOD_OK);
        assert(pump.started(channels[0],sounds[0],1,"low",Category::Impact));
        for(int n=0;n<5;n++){assert(FMOD_System_Update(sys)==FMOD_OK);pump.tick();std::this_thread::sleep_for(std::chrono::milliseconds(14));}
        assert(FMOD_Channel_Stop(channels[0])==FMOD_OK);pump.stopped(channels[0]);pump.tick();
        std::this_thread::sleep_for(std::chrono::milliseconds(40));
        assert(pump.published()>10&&pump.dropped()==0&&pump.lostTracks()==0);
    }
    for(auto* sound:sounds)assert(FMOD_Sound_Release(sound)==FMOD_OK);
    assert(FMOD_System_Close(sys)==FMOD_OK);assert(FMOD_System_Release(sys)==FMOD_OK);
    std::cout<<"PASS real FMOD Ex 4.44.27 read-only source PCM, audibility, pan, distinct instances, Stop\n";
}
