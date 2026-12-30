// Experimental Linux x64 explicit offline child-loader adapter. Public
// FMOD Ex C entry points only; no proprietary binary, memory patch, hidden
// process attach, auth bypass or title-specific event labels.
#include "../authorized-native/FmodExSnapshotPump.hpp"
#include <dlfcn.h>
#include <mutex>
#include <memory>
#include <cstdlib>
#include <cstdio>
#include <cstring>
static_assert(FMOD_VERSION==0x00044427,"Only exact 4.44.27 ABI is currently investigated");
namespace {
template<class F> F next(const char* name) noexcept {return reinterpret_cast<F>(dlsym(RTLD_NEXT,name));}
std::mutex control;
FMOD_SYSTEM* observedSystem=nullptr;
std::unique_ptr<hb::FmodExSnapshotPump> observer;
bool initialized=false;
std::atomic<unsigned> skipped{0};
void end(FMOD_SYSTEM* system) noexcept {
    if(system!=observedSystem)return;
    if(observer){std::fprintf(stderr,"HapticBridge FMOD Ex: published=%llu dropped=%llu misses=%u lost=%u contention=%u partial-only\n",
        static_cast<unsigned long long>(observer->published()),static_cast<unsigned long long>(observer->dropped()),observer->misses(),observer->lostTracks(),skipped.load());observer.reset();}
    observedSystem=nullptr;
}
std::uint32_t identity(FMOD_SOUND* sound,char (&name)[129]) noexcept {
    if(!sound)return 0;
    unsigned length=0;int channels=0,bits=0;
    if(FMOD_Sound_GetName(sound,name,128)!=FMOD_OK||!name[0]||
       FMOD_Sound_GetLength(sound,&length,FMOD_TIMEUNIT_PCM)!=FMOD_OK||length==0||
       FMOD_Sound_GetFormat(sound,nullptr,nullptr,&channels,&bits)!=FMOD_OK||channels<1||channels>2)return 0;
    name[128]=0;std::uint32_t h=2166136261u;
    auto byte=[&](unsigned char b){h=(h^b)*16777619u;};
    for(const char* p=name;*p;p++)byte(static_cast<unsigned char>(*p));
    for(unsigned v:{length,static_cast<unsigned>(channels),static_cast<unsigned>(bits)})for(unsigned i=0;i<4;i++){byte(v&255u);v>>=8;}
    return h==0?1:h;
}
}
extern "C" {
FMOD_RESULT F_API FMOD_System_Init(FMOD_SYSTEM* system,int maxchannels,FMOD_INITFLAGS flags,void* extra){
    auto real=next<decltype(&FMOD_System_Init)>("FMOD_System_Init");if(!real)return FMOD_ERR_UNSUPPORTED;
    auto status=real(system,maxchannels,flags,extra);
    if(status!=FMOD_OK)return status;
    std::lock_guard lock(control);
    const char* path=std::getenv("HB_FMODEX_RUNTIME_FEED");
    if(initialized||!path||!*path)return status;
    initialized=true;
    auto versionFn=next<decltype(&FMOD_System_GetVersion)>("FMOD_System_GetVersion");
    unsigned version=0;
    if(!versionFn||versionFn(system,&version)!=FMOD_OK||version!=FMOD_VERSION){
        std::fprintf(stderr,"HapticBridge FMOD Ex: exact ABI unverified; observation disabled\n");return status;}
    // Fail closed before construction if required public measurement functions
    // are not present. The normal game call already succeeded.
    for(auto name:{"FMOD_System_GetSoftwareFormat","FMOD_Channel_IsPlaying","FMOD_Channel_GetPaused","FMOD_Channel_GetCurrentSound",
        "FMOD_Channel_GetAudibility","FMOD_Channel_GetWaveData","FMOD_Channel_GetPan","FMOD_Sound_GetFormat","FMOD_Sound_GetName","FMOD_Sound_GetLength"})
        if(!dlsym(RTLD_NEXT,name))return status;
    try{observer=std::make_unique<hb::FmodExSnapshotPump>(system,path,false);observedSystem=system;}
    catch(...){observer.reset();std::fprintf(stderr,"HapticBridge FMOD Ex: observation unavailable; listening unchanged\n");}
    return status;
}
FMOD_RESULT F_API FMOD_System_PlaySound(FMOD_SYSTEM* system,FMOD_CHANNELINDEX index,FMOD_SOUND* sound,FMOD_BOOL paused,FMOD_CHANNEL** channel){
    auto real=next<decltype(&FMOD_System_PlaySound)>("FMOD_System_PlaySound");if(!real)return FMOD_ERR_UNSUPPORTED;
    auto status=real(system,index,sound,paused,channel);
    if(status==FMOD_OK&&channel&&*channel){
        std::unique_lock lock(control,std::try_to_lock);if(!lock){++skipped;return status;}
        if(observer&&system==observedSystem){char name[129]{};if(auto id=identity(sound,name))observer->started(*channel,sound,id,nullptr,hb::Category::Unknown,name);}
    }
    return status;
}
FMOD_RESULT F_API FMOD_System_Update(FMOD_SYSTEM* system){
    auto real=next<decltype(&FMOD_System_Update)>("FMOD_System_Update");if(!real)return FMOD_ERR_UNSUPPORTED;
    auto status=real(system);
    if(status==FMOD_OK){std::unique_lock lock(control,std::try_to_lock);if(!lock){++skipped;return status;}
        if(observer&&system==observedSystem)observer->tick();}
    return status;
}
FMOD_RESULT F_API FMOD_System_Close(FMOD_SYSTEM* system){
    auto real=next<decltype(&FMOD_System_Close)>("FMOD_System_Close");if(!real)return FMOD_ERR_UNSUPPORTED;
    {std::lock_guard lock(control);end(system);}return real(system);
}
FMOD_RESULT F_API FMOD_System_Release(FMOD_SYSTEM* system){
    auto real=next<decltype(&FMOD_System_Release)>("FMOD_System_Release");if(!real)return FMOD_ERR_UNSUPPORTED;
    {std::lock_guard lock(control);end(system);}return real(system);
}
}
