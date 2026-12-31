// Controlled deterministic nonmusical numeric fixtures. No game audio.
#include "IsolatedPcm.hpp"
#include <stdexcept>
#include <string_view>
#include <iostream>

static void need(bool x,const char* what){if(!x)throw std::runtime_error(what);}
int main(int argc,char** argv) {
    using namespace hb::research_pcm;
    auto c=Capture::openAuthorized();
    if(argc==2&&std::string_view(argv[1])=="deny"){need(!c,"unauthorized scope accepted");return 0;}
    need(bool(c),"valid scoped worker authorization failed");
    std::array<float,480> a{},b{};
    for(unsigned i=0;i<a.size();i++){a[i]=float(int(i%31)-15)/32;b[i]=-a[i]*0.5f;}
    auto sample=[&](std::uint64_t instance,std::uint64_t id,unsigned length,unsigned pos,unsigned frames,
                    std::int64_t stamp,unsigned rate=48000,unsigned sourceRate=48000,unsigned step=4096){
        c->sample({instance,id,sourceRate,rate,2,12,step,length,pos,stamp,0},
            std::span<const float>(a).first(frames),std::span<const float>(b).first(frames));};
    auto block=[&](auto emit){c->begin(Clock::now());emit();c->end();};
    if(argc==2&&std::string_view(argv[1])=="revoke"){
        block([&]{sample(10,0x11,100,0,480,0);});
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
        auto dir=std::getenv("HB_OPENAL_RESEARCH_DIR");need(dir!=nullptr,"no private dir");
        std::string path=std::string(dir)+"/revoke";
        int fd=open(path.c_str(),O_CREAT|O_EXCL|O_WRONLY,0600);need(fd>=0,"revoke creation");close(fd);
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
        block([&]{sample(11,0x11,100,0,480,10000000);});
        c.reset();
        std::cout<<"PASS revocation worker path\n";return 0;
    }
    // 3 seconds exact stereo playback, grant selects only 0x11,0x22,0x33,0x44.
    for(unsigned pos=0;pos<144000;pos+=480)block([&]{
        sample(1,0x11,144000,pos,480,std::int64_t{pos}*1000000000ll/48000);
        sample(100,0x99,144000,pos,480,std::int64_t{pos}*1000000000ll/48000);
    });
    // Exact source-boundary trimming despite padded mixer span.
    block([&]{sample(2,0x11,100,0,480,4000000000ll);});
    block([&]{sample(3,0x11,100,0,480,4100000000ll);}); // repeat cap
    // Seek +1 source sample: preserve prefix but never join across the gap.
    block([&]{sample(4,0x22,144000,0,480,5000000000ll);});
    block([&]{sample(4,0x22,144000,481,480,5010000000ll);});
    block([&]{sample(4,0x22,144000,961,480,5020000000ll);}); // no resurrection
    // Longer source cap; actual rendered rate differs from source-native
    // (24k source, 48k captured; source cursor advances 240 per 480 output).
    for(unsigned pos=0;pos<120000;pos+=240)block([&]{
        sample(5,0x33,120000,pos,480,6000000000ll+std::int64_t{pos}*1000000000ll/24000,48000,24000,2048);
    });
    // No future observation, not an inferred natural end.
    block([&]{sample(6,0x44,144000,0,480,12000000000ll);});block([]{});
    c.reset();std::cout<<"PASS controlled worker capture producer\n";
}
