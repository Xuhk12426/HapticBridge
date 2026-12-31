#pragma once
// Linux-only research capture, deliberately not linked by the production
// adapter preparation script. No PCM write, locks, allocation or file checks
// on the mixer. Host must explicitly authorize selected static fingerprints.
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <memory>
#include <span>
#include <sstream>
#include <string>
#include <thread>
#include <vector>
#include <algorithm>
#include <bit>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#include <dlfcn.h>

namespace hb::research_pcm {
using Clock=std::chrono::steady_clock;
inline constexpr unsigned maxRate=96000, maxSeconds=4, maxWindows=8, maxIdentities=4, repeats=2;
inline constexpr unsigned capacity=maxRate*maxSeconds*2;
static_assert(std::atomic<unsigned>::is_always_lock_free&&std::atomic<bool>::is_always_lock_free);
inline bool hexExact(const std::string& s,std::size_t n) {
    return s.size()==n&&std::all_of(s.begin(),s.end(),[](char c){return (c>='0'&&c<='9')||(c>='a'&&c<='f');});
}
inline bool ownPrivate(const struct stat& s,bool dir) noexcept {
    return s.st_uid==getuid()&&(s.st_mode&0777)==(dir?0700:0600)&&
        (dir?S_ISDIR(s.st_mode):S_ISREG(s.st_mode));
}
// Internal linkage: verify the actual loaded ELF containing this research
// implementation, not a potentially interposed exported inline symbol.
static inline void scopeAnchor() noexcept {}
struct Scope {
    int dir{-1}; std::string session,game,build,runtime;
    std::array<std::uint64_t,maxIdentities> ids{}; unsigned count{};
    std::int64_t captureUntil{},retainUntil{};
    Clock::time_point deadline{},retention{};
    ~Scope(){if(dir>=0)close(dir);}
    Scope()=default; Scope(const Scope&)=delete; Scope& operator=(const Scope&)=delete;
    static std::unique_ptr<Scope> load() {
        static_assert(std::endian::native==std::endian::little);
        auto path=std::getenv("HB_OPENAL_RESEARCH_DIR"), session=std::getenv("HB_OPENAL_RESEARCH_SESSION");
        if(!path||!session||!*path||!hexExact(session,32))return {};
        auto s=std::make_unique<Scope>();s->dir=open(path,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
        struct stat ds{},fs{};if(s->dir<0||fstat(s->dir,&ds)||!ownPrivate(ds,true))return {};
        int fd=openat(s->dir,"grant.txt",O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
        if(fd<0)return {};
        bool ok=!fstat(fd,&fs)&&ownPrivate(fs,false)&&fs.st_nlink==1&&fs.st_size>0&&fs.st_size<4097;
        char bytes[4097]{};auto n=ok?read(fd,bytes,sizeof(bytes)):-1;close(fd);
        if(!ok||n!=fs.st_size)return {};
        std::istringstream in(std::string(bytes,static_cast<std::size_t>(n)));
        std::string magic, ids;
        unsigned long long ed{},ei{},rd{},ri{};
        if(!(in>>magic>>s->session>>s->game>>s->build>>s->runtime>>ed>>ei>>rd>>ri>>s->captureUntil>>s->retainUntil>>ids)||
           magic!="HB_OPENAL_PCM_V1"||s->session!=session||!hexExact(s->game,64)||!hexExact(s->build,64)||!hexExact(s->runtime,64))return {};
        std::string extra;if(in>>extra)return {};
        struct stat exe{},lib{};Dl_info info{};
        if(stat("/proc/self/exe",&exe)||!dladdr(reinterpret_cast<const void*>(&scopeAnchor),&info)||!info.dli_fname||stat(info.dli_fname,&lib)||
           static_cast<unsigned long long>(exe.st_dev)!=ed||static_cast<unsigned long long>(exe.st_ino)!=ei||
           static_cast<unsigned long long>(lib.st_dev)!=rd||static_cast<unsigned long long>(lib.st_ino)!=ri)return {};
        auto now=std::chrono::duration_cast<std::chrono::seconds>(std::chrono::system_clock::now().time_since_epoch()).count();
        if(s->captureUntil<=now||s->captureUntil-now>1800||s->retainUntil<=s->captureUntil||s->retainUntil-now>86400)return {};
        std::istringstream list(ids);std::string id;
        while(std::getline(list,id,',')){
            if(s->count>=maxIdentities||!hexExact(id,16))return {};
            auto x=std::stoull(id,nullptr,16);
            if(!x||std::find(s->ids.begin(),s->ids.begin()+s->count,x)!=s->ids.begin()+s->count)return {};
            s->ids[s->count++]=x;
        }
        if(!s->count)return {};
        // One-use grant. A repeated launch must not overwrite or delete
        // earlier private comparison evidence. Marker never contains audio.
        struct stat revoke{};if(fstatat(s->dir,"revoke",&revoke,AT_SYMLINK_NOFOLLOW)==0)return {};
        fd=openat(s->dir,"started",O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
        if(fd<0)return {};
        char pid[32]{};int length=std::snprintf(pid,sizeof(pid),"%lld\n",static_cast<long long>(getpid()));
        bool marker=length>0&&length<static_cast<int>(sizeof(pid))&&write(fd,pid,length)==length&&fsync(fd)==0;
        marker=(close(fd)==0)&&marker&&fsync(s->dir)==0;
        if(!marker)return {};
        auto steady=Clock::now();s->deadline=steady+std::chrono::seconds(s->captureUntil-now);
        s->retention=steady+std::chrono::seconds(s->retainUntil-now);return s;
    }
};
enum class End : unsigned { NaturalEnd=1, WindowCap, Discontinuity, NotObserved, CaptureExpired, Shutdown };
inline const char* endName(End e) noexcept {
    switch(e){case End::NaturalEnd:return "natural-source-end";case End::WindowCap:return "bounded-window-cap";
        case End::Discontinuity:return "discontinuity";case End::NotObserved:return "source-no-longer-observed";
        case End::CaptureExpired:return "capture-expired";default:return "shutdown";}
}
struct BlockMeta {
    std::uint64_t instance{},identity{};
    unsigned sourceRate{},captureRate{},channels{},fractionBits{},step{},sourceLength{};
    std::int64_t sourcePosition{},deviceNs{}; unsigned sourceFraction{};
};
struct Window {
    // Producer owns metadata and PCM until state transitions 1->2; worker
    // consumes immutable state 2 and never reuses any window during launch.
    std::atomic<unsigned> state{0};
    BlockMeta first{}; unsigned frames{};std::uint64_t lastBlock{};
    std::int64_t nextFixed{},lastNs{};
    End end{End::Shutdown};
    std::unique_ptr<float[]> pcm=std::make_unique<float[]>(capacity);
};
class Capture {
    std::unique_ptr<Scope> scope_;
    std::array<Window,maxWindows> slots_{};
    std::array<unsigned,maxIdentities> used_{};
    std::atomic<bool> revoked_{false},done_{false},writerFailed_{false};
    std::thread worker_;std::uint64_t block_{};
    bool allow_{};
    static bool writeAll(int fd,const void* bytes,std::size_t n) noexcept {
        auto p=static_cast<const unsigned char*>(bytes);while(n){auto count=write(fd,p,n);if(count<=0)return false;p+=count;n-=static_cast<std::size_t>(count);}return true;
    }
    bool save(const char* name,const void* bytes,std::size_t n) noexcept {
        int fd=openat(scope_->dir,name,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
        if(fd<0)return false;bool ok=writeAll(fd,bytes,n)&&fsync(fd)==0;ok=(close(fd)==0)&&ok;
        if(!ok)unlinkat(scope_->dir,name,0);return ok;
    }
    void erase() noexcept {
        for(unsigned i=0;i<maxWindows;++i){
            char name[40];std::snprintf(name,sizeof(name),"window-%02u.f32le",i);unlinkat(scope_->dir,name,0);
            std::snprintf(name,sizeof(name),"window-%02u.json",i);unlinkat(scope_->dir,name,0);
        }fsync(scope_->dir);
    }
    bool cancelled() noexcept {
        struct stat st{};return Clock::now()>=scope_->retention||fstatat(scope_->dir,"revoke",&st,AT_SYMLINK_NOFOLLOW)==0;
    }
    void writeWindow(unsigned i,Window& w) {
        if(!w.frames)return;
        char name[40],meta[40];
        std::snprintf(name,sizeof(name),"window-%02u.f32le",i);std::snprintf(meta,sizeof(meta),"window-%02u.json",i);
        auto& b=w.first;
        std::ostringstream out;out<<"{\"version\":1,\"session\":\""<<scope_->session<<"\",\"game\":\""<<scope_->game
            <<"\",\"build\":\""<<scope_->build<<"\",\"runtime\":\""<<scope_->runtime<<"\",\"identity\":\"";
        char id[17];std::snprintf(id,sizeof(id),"%016llx",static_cast<unsigned long long>(b.identity));
        out<<id<<"\",\"instance\":"<<b.instance<<",\"sourceRate\":"<<b.sourceRate<<",\"captureRate\":"<<b.captureRate
           <<",\"channels\":"<<b.channels<<",\"sourceLength\":"<<b.sourceLength<<",\"startPosition\":"<<b.sourcePosition
           <<",\"startFraction\":"<<b.sourceFraction<<",\"fractionBits\":"<<b.fractionBits<<",\"pitchStep\":"<<b.step
           <<",\"deviceStartNs\":"<<b.deviceNs<<",\"lastBlockNs\":"<<w.lastNs<<",\"frames\":"<<w.frames
           <<",\"encoding\":\"float32-le-interleaved\",\"endReason\":\""<<endName(w.end)<<"\",\"completeClip\":"
           <<((b.sourcePosition==0&&b.sourceFraction==0&&w.end==End::NaturalEnd)?"true":"false")<<"}\n";
        auto str=out.str();
        if(!save(name,w.pcm.get(),std::size_t{w.frames}*b.channels*sizeof(float))||cancelled()||
           !save(meta,str.data(),str.size())||fsync(scope_->dir)||cancelled()){
            unlinkat(scope_->dir,name,0);unlinkat(scope_->dir,meta,0);writerFailed_.store(true,std::memory_order_release);
        }
    }
    void worker() noexcept {
        try{
            while(true){
                bool stopping=done_.load(std::memory_order_acquire);
                if(cancelled()){revoked_.store(true,std::memory_order_release);erase();return;}
                for(unsigned i=0;i<maxWindows;++i)if(slots_[i].state.load(std::memory_order_acquire)==2){
                    writeWindow(i,slots_[i]); slots_[i].state.store(3,std::memory_order_release);
                }
                if(writerFailed_.load(std::memory_order_acquire)){revoked_.store(true,std::memory_order_release);erase();return;}
                if(stopping)return;
                std::this_thread::sleep_for(std::chrono::milliseconds(20));
            }
        }catch(...){writerFailed_.store(true);revoked_.store(true);erase();}
    }
    void finalize(Window& w,End e) noexcept {w.end=e;w.state.store(2,std::memory_order_release);}
public:
    explicit Capture(std::unique_ptr<Scope> scope):scope_(std::move(scope)),worker_([this]{worker();}){}
    static std::unique_ptr<Capture> openAuthorized() noexcept {
        try{auto s=Scope::load();return s?std::make_unique<Capture>(std::move(s)):nullptr;}catch(...){return {};}
    }
    ~Capture(){
        for(auto& w:slots_)if(w.state.load(std::memory_order_acquire)==1)finalize(w,End::Shutdown);
        done_.store(true,std::memory_order_release);worker_.join();
        std::fprintf(stderr,"HapticBridge OpenAL private PCM research: writerFailed=%d revoked=%d\n",
            int(writerFailed_.load()),int(revoked_.load()));
    }
    void begin(Clock::time_point stamp) noexcept {
        ++block_;allow_=!revoked_.load(std::memory_order_acquire)&&stamp<scope_->deadline;
        if(!allow_)for(auto& w:slots_)if(w.state.load(std::memory_order_relaxed)==1)finalize(w,End::CaptureExpired);
    }
    void end() noexcept {
        if(!allow_)return;
        for(auto& w:slots_)if(w.state.load(std::memory_order_relaxed)==1&&w.lastBlock!=block_)
            finalize(w,End::NotObserved);
    }
    void sample(BlockMeta m,std::span<const float> a,std::span<const float> b) noexcept {
        if(!allow_||revoked_.load(std::memory_order_acquire)||!m.instance||!m.identity||
           m.sourcePosition<0||!m.sourceLength||m.sourceRate<8000||m.sourceRate>192000||
           m.captureRate<8000||m.captureRate>maxRate||m.channels<1||m.channels>2||
           m.fractionBits<1||m.fractionBits>24||!m.step||m.deviceNs<0||a.empty()||
           (m.channels==2?b.size()!=a.size():!b.empty()))return;
        auto* sel=std::find(scope_->ids.begin(),scope_->ids.begin()+scope_->count,m.identity);
        if(sel==scope_->ids.begin()+scope_->count)return;
        unsigned choice=static_cast<unsigned>(sel-scope_->ids.begin());
        std::int64_t one=std::int64_t{1}<<m.fractionBits;
        if(m.sourceFraction>=one||m.sourcePosition>=m.sourceLength)return;
        std::int64_t position=m.sourcePosition*one+m.sourceFraction,limit=std::int64_t{m.sourceLength}*one;
        auto valid=static_cast<unsigned>(std::min<std::int64_t>(a.size(),(limit-position+m.step-1)/m.step));
        if(!valid)return;
        Window* w=nullptr;
        for(auto& slot:slots_)if(slot.state.load(std::memory_order_relaxed)!=0&&slot.first.instance==m.instance){
            if(slot.state.load(std::memory_order_relaxed)!=1)return;
            w=&slot;break;
        }
        if(!w){
            if(used_[choice]>=repeats)return;
            for(auto& slot:slots_)if(slot.state.load(std::memory_order_relaxed)==0){w=&slot;break;}
            if(!w)return;
            ++used_[choice];w->first=m;w->nextFixed=position;w->lastNs=m.deviceNs;
            w->state.store(1,std::memory_order_relaxed);
        }
        auto& f=w->first;
        auto expectedNs=f.deviceNs+std::int64_t{w->frames}*1000000000ll/f.captureRate;
        auto delta=m.deviceNs-expectedNs;auto tolerance=2*1000000000ll/f.captureRate;
        if(m.identity!=f.identity||m.sourceLength!=f.sourceLength||m.fractionBits!=f.fractionBits||
           m.sourceRate!=f.sourceRate||m.captureRate!=f.captureRate||m.channels!=f.channels||m.step!=f.step||
           position!=w->nextFixed||delta < -tolerance||delta>tolerance||(w->frames&&w->lastBlock+1!=block_)){
            finalize(*w,End::Discontinuity);return;
        }
        auto count=std::min(valid,f.captureRate*maxSeconds-w->frames);
        for(unsigned i=0;i<count;++i){
            if(!std::isfinite(a[i])||(m.channels==2&&!std::isfinite(b[i]))){finalize(*w,End::Discontinuity);return;}
        }
        for(unsigned i=0;i<count;++i){auto j=(w->frames+i)*m.channels;w->pcm[j]=a[i];if(m.channels==2)w->pcm[j+1]=b[i];}
        w->frames+=count;w->lastBlock=block_;w->lastNs=m.deviceNs;w->nextFixed=position+std::int64_t{count}*m.step;
        if(w->nextFixed>=limit)finalize(*w,End::NaturalEnd);
        else if(w->frames==f.captureRate*maxSeconds)finalize(*w,End::WindowCap);
    }
};
}
