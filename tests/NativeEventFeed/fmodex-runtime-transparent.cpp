// Consumer of the stock FMOD Ex public C ABI. No HapticBridge code or event
// labels in the consumer; exact same binary run with/without optional adapter.
#include <fmod.h>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <cassert>
#include <thread>
#include <chrono>
#include <string>
int main(int argc,char** argv){
    if(argc!=2)return 2;std::string root=argv[1];
    FMOD_SYSTEM* sys=nullptr;assert(FMOD_System_Create(&sys)==FMOD_OK);
    unsigned version=0;assert(FMOD_System_GetVersion(sys,&version)==FMOD_OK&&version==0x00044427);
    assert(FMOD_System_SetOutput(sys,FMOD_OUTPUTTYPE_WAVWRITER_NRT)==FMOD_OK);
    std::string out=root+"/output.wav";assert(FMOD_System_Init(sys,16,FMOD_INIT_NORMAL,out.data())==FMOD_OK);
    FMOD_SOUND* sound[2]{};FMOD_CHANNEL* ch[2]{};
    for(unsigned c=0;c<2;c++){
        // Original non-musical test sinusoids, exact sample counts and ratios.
        std::array<std::int16_t,48000> pcm{};
        for(unsigned i=0;i<pcm.size();i++)pcm[i]=static_cast<std::int16_t>(12000*std::sin(6.283185307179586*(c?5600:440)*i/48000.0));
        std::string path=root+(c?"/test-b.wav":"/test-a.wav");
        auto f=std::fopen(path.c_str(),"wb");assert(f);
        const std::uint32_t n=pcm.size()*2,riff=n+36,fmt=16,rate=48000,byteRate=96000;
        const std::uint16_t one=1,align=2,bits=16;
        std::fwrite("RIFF",1,4,f);std::fwrite(&riff,4,1,f);std::fwrite("WAVEfmt ",1,8,f);std::fwrite(&fmt,4,1,f);
        std::fwrite(&one,2,1,f);std::fwrite(&one,2,1,f);std::fwrite(&rate,4,1,f);std::fwrite(&byteRate,4,1,f);
        std::fwrite(&align,2,1,f);std::fwrite(&bits,2,1,f);std::fwrite("data",1,4,f);std::fwrite(&n,4,1,f);
        std::fwrite(pcm.data(),2,pcm.size(),f);std::fclose(f);
        assert(FMOD_System_CreateSound(sys,path.c_str(),FMOD_SOFTWARE,nullptr,&sound[c])==FMOD_OK);
        assert(FMOD_System_PlaySound(sys,FMOD_CHANNEL_FREE,sound[c],0,&ch[c])==FMOD_OK);
        assert(FMOD_Channel_SetVolume(ch[c],c?.2f:.5f)==FMOD_OK);
        assert(FMOD_Channel_SetPan(ch[c],c?1.f:-1.f)==FMOD_OK);
    }
    auto updates=[&](int count){for(int n=0;n<count;n++){assert(FMOD_System_Update(sys)==FMOD_OK);std::this_thread::sleep_for(std::chrono::milliseconds(14));}};
    updates(8);assert(FMOD_Channel_SetPan(ch[0],1.f)==FMOD_OK);assert(FMOD_Channel_SetVolume(ch[0],.25f)==FMOD_OK);updates(5);
    assert(FMOD_Channel_Stop(ch[0])==FMOD_OK);assert(FMOD_Channel_Stop(ch[1])==FMOD_OK);updates(2);
    assert(FMOD_System_PlaySound(sys,FMOD_CHANNEL_FREE,sound[0],0,&ch[0])==FMOD_OK);
    assert(FMOD_Channel_SetPan(ch[0],-1.f)==FMOD_OK);assert(FMOD_Channel_SetVolume(ch[0],.5f)==FMOD_OK);updates(5);
    assert(FMOD_Channel_Stop(ch[0])==FMOD_OK);updates(3);
    for(auto* s:sound)assert(FMOD_Sound_Release(s)==FMOD_OK);
    assert(FMOD_System_Close(sys)==FMOD_OK);assert(FMOD_System_Release(sys)==FMOD_OK);
}
