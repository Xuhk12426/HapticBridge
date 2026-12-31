// Controlled deterministic nonmusical numeric fixtures. No game PCM or
// claim that fixture ordinary records are actual OpenAL gameplay.
#include "IsolatedPcm.hpp"
#include <stdexcept>
#include <string_view>
#include <iostream>
#include <set>

static void need(bool x,const char* what){if(!x)throw std::runtime_error(what);}
int main(int argc,char** argv) {
    using namespace hb::research_pcm;
    auto c=Capture::openAuthorized();
    if(argc==2&&std::string_view(argv[1])=="deny"){need(!c,"unauthorized scope accepted");return 0;}
    need(bool(c),"valid scoped worker authorization failed");
    auto feedPath=std::getenv("HB_OPENAL_RUNTIME_FEED");need(feedPath!=nullptr,"missing fixture ordinary path");
    std::ofstream feed(feedPath);need(bool(feed),"fixture feed open");
    feed<<"{\"HapticBridgeEpoch\":1}\n";
    std::array<float,480> a{},b{};
    for(unsigned i=0;i<a.size();i++){a[i]=float(int(i%31)-15)/32;b[i]=-a[i]*0.5f;}
    auto bytes=[&](unsigned len){std::vector<float> v(len*2);for(unsigned i=0;i<len;i++){v[2*i]=a[i%480];v[2*i+1]=b[i%480];}return v;};
    auto authorized=[&](std::uint64_t id,unsigned len,unsigned rate){
        auto v=bytes(len);std::variant<std::span<const float>> content{std::span<const float>(v)};
        bool ok=c->authorizeSource(id,content,rate,2,len);
        v[0]+=1;need(!c->authorizeSource(id,content,rate,2,len),"different full source accepted");return ok;
    };
    bool hashOnly=argc==2&&std::string_view(argv[1])=="hash";
    for(auto entry:std::array<std::array<unsigned,3>,4>{{{0x11,144000,48000},{0x22,100,48000},{0x33,144000,48000},{0x44,120000,24000}}})
        need(authorized(entry[0],entry[1],entry[2])!=hashOnly,"exact source digest grant mismatch");
    std::uint64_t seq=0,published=0;std::set<std::uint64_t> started;auto steady=Clock::now();
    auto record=[&](std::uint64_t instance,std::uint64_t id,bool stop){
        char key[31];std::snprintf(key,sizeof(key),"openal.buffer.%016llx",static_cast<unsigned long long>(id));
        bool first=started.insert(instance).second;
        feed<<"{\"Version\":3,\"Adapter\":\"OpenAL\",\"Sequence\":"<<++seq<<",\"Id\":\""<<key
            <<"\",\"Instance\":"<<instance+1000<<",\"Phase\":\""<<(stop?"Stop":first?"Start":"Update")<<"\",\"Category\":\"Unknown\",\"Level\":"<<(stop?0:0.1);
        if(!stop){feed<<",\"Spectrum\":[1,0,0,0,0,0,0,0,0,0,0,0,0,0]";++published;
            c->mapAccepted(instance,instance+1000,key,first?0:1,true,steady);}
        feed<<"}\n";
    };
    auto sample=[&](std::uint64_t instance,std::uint64_t id,unsigned length,unsigned pos,unsigned frames,
                    std::int64_t stamp,unsigned rate=48000,unsigned sourceRate=48000,unsigned step=4096){
        record(instance,id,false);
        auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(steady.time_since_epoch()).count();
        c->sample({instance,id,sourceRate,rate,2,12,step,length,pos,stamp,ns,0,id!=0x99},
            std::span<const float>(a).first(frames),std::span<const float>(b).first(frames));};
    auto block=[&](auto emit){steady=Clock::now();c->begin(steady);emit();c->end(true);};
    if(hashOnly){
        // Hash-only never authorizes PCM even if the caller attempts a sample.
        block([&]{sample(10,0x22,100,0,480,0);});record(10,0x22,true);
        feed.close();c->sealOrdinary(true,0,published,0,0,0,0,0);c.reset();
        std::cout<<"PASS hash-only controlled worker (no PCM)\n";return 0;
    }
    if(argc==2&&(std::string_view(argv[1])=="revoke"||std::string_view(argv[1])=="tamper")){
        block([&]{sample(10,0x22,100,0,480,0);});record(10,0x22,true);
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
        auto dir=std::getenv("HB_OPENAL_RESEARCH_DIR");need(dir!=nullptr,"no private dir");
        bool tamper=std::string_view(argv[1])=="tamper";
        std::string path=std::string(dir)+(tamper?"/grant.txt":"/revoke");
        int fd=open(path.c_str(),tamper?(O_WRONLY|O_TRUNC):(O_CREAT|O_EXCL|O_WRONLY),0600);need(fd>=0,"revoke/tamper opening");
        if(tamper)need(write(fd,"bad\n",4)==4,"tamper write");close(fd);
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
        c.reset();std::cout<<"PASS revocation worker path\n";return 0;
    }
    // Two complete 3s repeats; unauthorized 0x99 is ordinary metadata only.
    for(unsigned rep=0;rep<2;++rep){
        for(unsigned pos=0;pos<144000;pos+=480)block([&]{
            auto ns=std::int64_t{rep}*4000000000ll+std::int64_t{pos}*1000000000ll/48000;
            sample(1+rep,0x11,144000,pos,480,ns);
            if(rep==0)sample(100,0x99,144000,pos,480,ns);
        });
        record(1+rep,0x11,true);if(rep==0)record(100,0x99,true);
    }
    block([&]{sample(3,0x11,144000,0,480,8000000000ll);});record(3,0x11,true); // repeat cap
    block([&]{sample(4,0x22,100,0,480,9000000000ll);});record(4,0x22,true); // trim padding
    block([&]{sample(5,0x33,144000,0,480,10000000000ll);});
    block([&]{sample(5,0x33,144000,481,480,10010000000ll);});
    block([&]{sample(5,0x33,144000,961,480,10020000000ll);});record(5,0x33,true); // seek
    block([&]{sample(6,0x33,144000,0,480,11000000000ll);});block([]{});record(6,0x33,true);
    for(unsigned pos=0;pos<120000;pos+=240)block([&]{
        sample(7,0x44,120000,pos,480,12000000000ll+std::int64_t{pos}*1000000000ll/24000,48000,24000,2048);
    });record(7,0x44,true);
    feed.close();c->sealOrdinary(true,0,published,0,0,0,0,0);
    c.reset();std::cout<<"PASS controlled worker capture producer\n";
    if(argc==2&&std::string_view(argv[1])=="fail")return 7;
}
