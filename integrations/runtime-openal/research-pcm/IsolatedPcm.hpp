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
#include <mutex>
#include <span>
#include <sstream>
#include <string>
#include <thread>
#include <vector>
#include <variant>
#include <algorithm>
#include <bit>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#include <dlfcn.h>
#include <dirent.h>
#include <cerrno>
#include <openssl/sha.h>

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
    struct Selection {std::uint64_t identity{};std::array<unsigned char,32> sha{};unsigned rate{},channels{},frames{},format{};std::size_t bytes{};};
    std::array<Selection,maxIdentities> selections{}; unsigned count{};bool hashOnly{};
    std::string grantBytes,dirPath;dev_t dirDev{},grantDev{};ino_t dirIno{},grantIno{};
    bool selected(std::uint64_t id) const noexcept {for(unsigned i=0;i<count;++i)if(selections[i].identity==id)return true;return false;}
    std::int64_t captureUntil{},retainUntil{};
    Clock::time_point deadline{},retention{};
    ~Scope(){if(dir>=0)close(dir);}
    Scope()=default; Scope(const Scope&)=delete; Scope& operator=(const Scope&)=delete;
    static std::unique_ptr<Scope> load() {
        static_assert(std::endian::native==std::endian::little);
        auto path=std::getenv("HB_OPENAL_RESEARCH_DIR"), session=std::getenv("HB_OPENAL_RESEARCH_SESSION"), expected=std::getenv("HB_OPENAL_RESEARCH_GRANT_TEXT");
        if(!path||!session||!expected||!*path||!hexExact(session,32))return {};
        auto s=std::make_unique<Scope>();s->dir=open(path,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
        struct stat ds{},fs{};if(s->dir<0||fstat(s->dir,&ds)||!ownPrivate(ds,true))return {};
        int fd=openat(s->dir,"grant.txt",O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
        if(fd<0)return {};
        bool ok=!fstat(fd,&fs)&&ownPrivate(fs,false)&&fs.st_nlink==1&&fs.st_size>0&&fs.st_size<4097;
        char bytes[4097]{};auto n=ok?read(fd,bytes,sizeof(bytes)):-1;close(fd);
        if(!ok||n!=fs.st_size||std::string(bytes,static_cast<std::size_t>(n))!=expected)return {};
        s->grantBytes=expected;s->dirPath=path;s->dirDev=ds.st_dev;s->dirIno=ds.st_ino;s->grantDev=fs.st_dev;s->grantIno=fs.st_ino;
        // Refuse non-fresh namespace; never unlink preexisting window names.
        auto listDir=fdopendir(dup(s->dir));if(!listDir)return {};
        bool fresh=true;unsigned entries=0;
        while(auto item=readdir(listDir)){std::string name=item->d_name;if(name=="."||name=="..")continue;
            if(name!="grant.txt"&&name!="host-scope.json"&&name!="private-capture-owned"&&name!="cleanup-pid"){fresh=false;break;}++entries;}
        closedir(listDir);if(!fresh||entries!=4)return {};
        std::istringstream in(s->grantBytes);
        std::string magic, ids;
        unsigned long long ed{},ei{},rd{},ri{};
        if(!(in>>magic>>s->session>>s->game>>s->build>>s->runtime>>ed>>ei>>rd>>ri>>s->captureUntil>>s->retainUntil>>ids)||
           (magic!="HB_OPENAL_PCM_V1"&&magic!="HB_OPENAL_HASH_V1")||s->session!=session||!hexExact(s->game,64)||!hexExact(s->build,64)||!hexExact(s->runtime,64))return {};
        std::string extra;if(in>>extra)return {};
        struct stat exe{},lib{};Dl_info info{};
        if(stat("/proc/self/exe",&exe)||!dladdr(reinterpret_cast<const void*>(&scopeAnchor),&info)||!info.dli_fname||stat(info.dli_fname,&lib)||
           static_cast<unsigned long long>(exe.st_dev)!=ed||static_cast<unsigned long long>(exe.st_ino)!=ei||
           static_cast<unsigned long long>(lib.st_dev)!=rd||static_cast<unsigned long long>(lib.st_ino)!=ri)return {};
        auto now=std::chrono::duration_cast<std::chrono::seconds>(std::chrono::system_clock::now().time_since_epoch()).count();
        if(s->captureUntil<=now||s->captureUntil-now>1800||s->retainUntil<=s->captureUntil||s->retainUntil-now>86400)return {};
        s->hashOnly=magic=="HB_OPENAL_HASH_V1";
        std::istringstream list(ids);std::string id;
        while(std::getline(list,id,',')){
            if(s->count>=maxIdentities)return {};
            if(s->hashOnly){
                if(!hexExact(id,16))return {};Selection sel;sel.identity=std::stoull(id,nullptr,16);
                if(!sel.identity||s->selected(sel.identity))return {};s->selections[s->count++]=sel;continue;
            }
            std::replace(id.begin(),id.end(),':',' ');std::istringstream row(id);
            std::string opaque,digest,extra;Selection sel;
            if(!(row>>opaque>>digest>>sel.rate>>sel.channels>>sel.frames>>sel.format>>sel.bytes)||row>>extra||
                !hexExact(opaque,16)||!hexExact(digest,64)||sel.rate<8000||sel.rate>192000||sel.channels<1||sel.channels>2||
                !sel.frames||sel.format>32||!sel.bytes||sel.bytes>16*1024*1024)return {};
            sel.identity=std::stoull(opaque,nullptr,16);if(!sel.identity||s->selected(sel.identity))return {};
            for(unsigned i=0;i<32;++i)sel.sha[i]=static_cast<unsigned char>(std::stoul(digest.substr(2*i,2),nullptr,16));
            s->selections[s->count++]=sel;
        }
        if(!s->count)return {};
        // One-use grant. A repeated launch must not overwrite or delete
        // earlier private comparison evidence. Marker never contains audio.
        struct stat revoke{};if(fstatat(s->dir,"revoke",&revoke,AT_SYMLINK_NOFOLLOW)==0||errno!=ENOENT)return {};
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
    std::int64_t sourcePosition{},deviceNs{},steadyNs{}; unsigned sourceFraction{};bool fullSourceApproved{};
};
struct Window {
    // Producer owns metadata and PCM until state transitions 1->2; worker
    // consumes immutable state 2 and never reuses any window during launch.
    std::atomic<unsigned> state{0};
    BlockMeta first{}; unsigned frames{};std::uint64_t lastBlock{};
    std::int64_t nextFixed{},lastNs{},lastSteadyNs{}; bool observationDrop{};
    End end{End::Shutdown};
    std::unique_ptr<float[]> pcm;
};
class Capture {
    std::unique_ptr<Scope> scope_;
    std::array<Window,maxWindows> slots_{};
    std::array<unsigned,maxIdentities> used_{};
    std::atomic<bool> revoked_{false},done_{false},writerFailed_{false};
    struct Mapping {std::uint64_t source{},identity{};std::int64_t local{},stamp{};unsigned phase{};bool positive{};};
    static constexpr unsigned maxMappings=16384;
    std::vector<Mapping> mappings_;bool mapOverflow_{},ordinarySettled_{};
    std::mutex authMutex_;std::array<unsigned,maxIdentities> authAttempts_{};
    std::vector<Scope::Selection> hashRows_;
    std::uint64_t ordinaryDrops_{},ordinaryPublished_{},ordinaryUnmeasured_{},ordinaryRollovers_{},ordinaryUnsupported_{},ordinaryOverflow_{},ordinaryContention_{};
    struct Owned {bool valid{};dev_t dev{};ino_t ino{};};
    std::array<Owned,maxWindows> rawOwned_{},metaOwned_{};Owned mappingOwned_{},completeOwned_{},hashOwned_{};
    std::thread worker_;std::uint64_t block_{};
    bool allow_{};
    static bool writeAll(int fd,const void* bytes,std::size_t n) noexcept {
        auto p=static_cast<const unsigned char*>(bytes);while(n){auto count=write(fd,p,n);if(count<=0)return false;p+=count;n-=static_cast<std::size_t>(count);}return true;
    }
    void unlinkOwned(const char* name,Owned& o) noexcept {
        struct stat st{};if(o.valid&&fstatat(scope_->dir,name,&st,AT_SYMLINK_NOFOLLOW)==0&&
            st.st_dev==o.dev&&st.st_ino==o.ino)unlinkat(scope_->dir,name,0);
        o.valid=false;
    }
    bool save(const char* name,const void* bytes,std::size_t n,Owned& o) noexcept {
        int fd=openat(scope_->dir,name,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
        if(fd<0)return false;struct stat st{};bool statOk=!fstat(fd,&st);
        if(statOk)o={true,st.st_dev,st.st_ino};
        bool ok=statOk&&writeAll(fd,bytes,n)&&fsync(fd)==0;ok=(close(fd)==0)&&ok;
        if(!ok)unlinkOwned(name,o);return ok;
    }
    void erase() noexcept {
        for(unsigned i=0;i<maxWindows;++i){
            char name[40];std::snprintf(name,sizeof(name),"window-%02u.f32le",i);unlinkOwned(name,rawOwned_[i]);
            std::snprintf(name,sizeof(name),"window-%02u.json",i);unlinkOwned(name,metaOwned_[i]);
        }
        unlinkOwned("ordinary-mapping.json",mappingOwned_);unlinkOwned("complete.json",completeOwned_);unlinkOwned("hash-preflight.json",hashOwned_);fsync(scope_->dir);
    }
    bool cancelled() noexcept {
        if(revoked_.load(std::memory_order_acquire)||Clock::now()>=scope_->retention||
           std::chrono::duration_cast<std::chrono::seconds>(std::chrono::system_clock::now().time_since_epoch()).count()>=scope_->retainUntil)return true;
        struct stat st{};if(fstatat(scope_->dir,"revoke",&st,AT_SYMLINK_NOFOLLOW)==0||errno!=ENOENT)return true;
        if(lstat(scope_->dirPath.c_str(),&st)||st.st_dev!=scope_->dirDev||st.st_ino!=scope_->dirIno||!ownPrivate(st,true))return true;
        int fd=openat(scope_->dir,"grant.txt",O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
        if(fd<0)return true;
        bool ok=!fstat(fd,&st)&&ownPrivate(st,false)&&st.st_nlink==1&&st.st_dev==scope_->grantDev&&st.st_ino==scope_->grantIno&&
            st.st_size==static_cast<off_t>(scope_->grantBytes.size());
        char bytes[4097]{};auto n=ok?read(fd,bytes,sizeof(bytes)):-1;close(fd);
        return !ok||n!=static_cast<ssize_t>(scope_->grantBytes.size())||std::memcmp(bytes,scope_->grantBytes.data(),scope_->grantBytes.size());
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
           <<",\"deviceStartNs\":"<<b.deviceNs<<",\"lastBlockNs\":"<<w.lastNs<<",\"steadyStartNs\":"<<b.steadyNs<<",\"steadyLastNs\":"<<w.lastSteadyNs<<",\"observationDrop\":"<<(w.observationDrop?"true":"false")<<",\"frames\":"<<w.frames
           <<",\"encoding\":\"float32-le-interleaved\",\"endReason\":\""<<endName(w.end)<<"\",\"completeClip\":"
           <<((b.sourcePosition==0&&b.sourceFraction==0&&w.end==End::NaturalEnd)?"true":"false")<<"}\n";
        auto str=out.str();
        if(!save(name,w.pcm.get(),std::size_t{w.frames}*b.channels*sizeof(float),rawOwned_[i])||cancelled()||
           !save(meta,str.data(),str.size(),metaOwned_[i])||fsync(scope_->dir)||cancelled()){
            unlinkOwned(name,rawOwned_[i]);unlinkOwned(meta,metaOwned_[i]);writerFailed_.store(true,std::memory_order_release);
        }
    }
    void worker() noexcept {
        try{
            while(true){
                bool stopping=done_.load(std::memory_order_acquire);
                if(cancelled()){revoked_.store(true,std::memory_order_release);erase();return;}
                if(std::chrono::duration_cast<std::chrono::seconds>(std::chrono::system_clock::now().time_since_epoch()).count()>=scope_->captureUntil)
                    captureExpired_.store(true,std::memory_order_release);
                for(unsigned i=0;i<maxWindows;++i)if(slots_[i].state.load(std::memory_order_acquire)==2){
                    writeWindow(i,slots_[i]); slots_[i].state.store(3,std::memory_order_release);
                }
                if(writerFailed_.load(std::memory_order_acquire)){revoked_.store(true,std::memory_order_release);erase();return;}
                if(stopping)return;
                std::this_thread::sleep_for(std::chrono::milliseconds(20));
            }
        }catch(...){writerFailed_.store(true);revoked_.store(true);erase();}
    }
    std::atomic<bool> captureExpired_{false};
    void finalize(Window& w,End e,bool deferred=false) noexcept {w.end=e;w.state.store(deferred?4:2,std::memory_order_release);}
public:
    explicit Capture(std::unique_ptr<Scope> scope):scope_(std::move(scope)){
        mappings_.reserve(maxMappings);hashRows_.reserve(maxIdentities*2);
        if(!scope_->hashOnly)for(auto& slot:slots_)slot.pcm=std::make_unique<float[]>(capacity);
        worker_=std::thread([this]{worker();});
    }
    static std::unique_ptr<Capture> openAuthorized() noexcept {
        try{auto s=Scope::load();return s?std::make_unique<Capture>(std::move(s)):nullptr;}catch(...){return {};}
    }
    ~Capture(){
        for(auto& w:slots_)if(w.state.load(std::memory_order_acquire)==1||w.state.load(std::memory_order_relaxed)==4)finalize(w,End::Shutdown);
        done_.store(true,std::memory_order_release);worker_.join();
        if(scope_->hashOnly&&!writerFailed_.load()&&!cancelled()&&ordinarySettled_){
            std::ostringstream out;out<<"{\"session\":\""<<scope_->session<<"\",\"mode\":\"hash-only\",\"rows\":[";
            bool comma=false;constexpr char hex[]="0123456789abcdef";
            for(auto& row:hashRows_){if(comma)out<<",";comma=true;
                char id[17];std::snprintf(id,sizeof(id),"%016llx",static_cast<unsigned long long>(row.identity));
                out<<"{\"identity\":\""<<id<<"\",\"sha256\":\"";for(auto b:row.sha)out<<hex[b>>4]<<hex[b&15];
                out<<"\",\"rate\":"<<row.rate<<",\"channels\":"<<row.channels<<",\"frames\":"<<row.frames<<",\"format\":"<<row.format<<",\"bytes\":"<<row.bytes<<"}";
            }out<<"]}\n";auto result=out.str();
            if(!save("hash-preflight.json",result.data(),result.size(),hashOwned_)||fsync(scope_->dir)||cancelled()){writerFailed_.store(true);erase();}
        }else if(!writerFailed_.load()&&!cancelled()&&ordinarySettled_&&!mapOverflow_){
            std::ostringstream data;data<<"[";
            bool first=true;for(auto& m:mappings_){if(!first)data<<",";first=false;
                data<<"["<<m.source<<","<<m.identity<<","<<m.local<<","<<m.stamp<<","<<m.phase<<","<<(m.positive?"true":"false")<<"]";}
            data<<"]\n";auto map=data.str();
            std::ostringstream completion;completion<<"{\"session\":\""<<scope_->session<<"\",\"ordinarySettled\":true,\"drops\":"<<ordinaryDrops_<<
                ",\"published\":"<<ordinaryPublished_<<",\"unmeasured\":"<<ordinaryUnmeasured_<<",\"rollovers\":"<<ordinaryRollovers_<<",\"unsupported\":"<<ordinaryUnsupported_<<
                ",\"overflow\":"<<ordinaryOverflow_<<",\"contention\":"<<ordinaryContention_<<",\"windows\":[";
            bool comma=false;for(unsigned i=0;i<maxWindows;++i)if(rawOwned_[i].valid&&metaOwned_[i].valid){if(comma)completion<<",";comma=true;completion<<i;}
            completion<<"]}\n";auto complete=completion.str();
            if(!save("ordinary-mapping.json",map.data(),map.size(),mappingOwned_)||!save("complete.json",complete.data(),complete.size(),completeOwned_)||
                fsync(scope_->dir)||cancelled()){writerFailed_.store(true);erase();}
        }else erase();
        std::fprintf(stderr,"HapticBridge OpenAL private PCM research: writerFailed=%d revoked=%d\n",
            int(writerFailed_.load()),int(revoked_.load()));
    }
    void begin(Clock::time_point stamp) noexcept {
        ++block_;allow_=!scope_->hashOnly&&!revoked_.load(std::memory_order_acquire)&&!captureExpired_.load(std::memory_order_acquire)&&stamp<scope_->deadline;
        if(!allow_)for(auto& w:slots_)if(w.state.load(std::memory_order_relaxed)==1)finalize(w,End::CaptureExpired);
    }
    void end(bool ordinaryAccepted) noexcept {
        if(!allow_)return;
        for(auto& w:slots_){
            auto state=w.state.load(std::memory_order_relaxed);
            if((state==1||state==4)&&w.lastBlock==block_&&!ordinaryAccepted)w.observationDrop=true;
            if(state==4)w.state.store(2,std::memory_order_release);
            else if(state==1&&w.lastBlock!=block_)finalize(w,End::NotObserved);
        }
    }
    void deviceClosed() noexcept {for(auto& w:slots_)if(w.state.load(std::memory_order_relaxed)==1)finalize(w,End::NotObserved);}
    void invalidateMutation() noexcept {revoked_.store(true,std::memory_order_release);}
    // Control thread: only pre-selected candidate bytes are fully hashed.
    template<class Samples> bool authorizeSource(std::uint64_t id,const Samples& samples,unsigned rate,unsigned channels,unsigned frames) noexcept {
        if(revoked_.load()||captureExpired_.load()||Clock::now()>=scope_->deadline||
           std::chrono::duration_cast<std::chrono::seconds>(std::chrono::system_clock::now().time_since_epoch()).count()>=scope_->captureUntil||
           !scope_->selected(id))return false;
        // Existing source-control thread only. Bounded digest attempts,
        // no need to hash unrelated opaque IDs or scan files/assets.
        std::lock_guard lock(authMutex_);
        for(unsigned i=0;i<scope_->count;++i){auto& sel=scope_->selections[i];if(sel.identity!=id)continue;
            if(authAttempts_[i]>= (scope_->hashOnly?2u:8u))return false;
            ++authAttempts_[i];
            if(!scope_->hashOnly&&(sel.rate!=rate||sel.channels!=channels||sel.frames!=frames||sel.format!=samples.index()))return false;
            return std::visit([&](auto const& data){
                auto bytes=std::as_bytes(data);if(!bytes.size()||bytes.size()>16*1024*1024||(!scope_->hashOnly&&bytes.size()!=sel.bytes))return false;
                std::array<unsigned char,32> digest{};
                if(!SHA256(reinterpret_cast<const unsigned char*>(bytes.data()),bytes.size(),digest.data()))return false;
                if(scope_->hashOnly){
                    if(rate>=8000&&rate<=192000&&channels>=1&&channels<=2&&frames&&samples.index()<=32)
                        hashRows_.push_back({id,digest,rate,channels,frames,static_cast<unsigned>(samples.index()),bytes.size()});
                    // Even an exact digest discovered here cannot authorize PCM.
                    return false;
                }return digest==sel.sha;
            },samples);
        }return false;
    }
    // Only the existing off-mixer ordinary worker invokes this function.
    void mapAccepted(std::uint64_t source,std::int64_t local,const std::string& id,unsigned phase,
        bool positive,std::chrono::steady_clock::time_point stamp) noexcept {
        if(id.size()!=30||id.compare(0,14,"openal.buffer.")!=0)return;
        std::uint64_t key=0;for(unsigned i=14;i<30;++i){char c=id[i];
            if(!((c>='0'&&c<='9')||(c>='a'&&c<='f')))return;
            key=(key<<4)|static_cast<unsigned>(c<='9'?c-'0':c-'a'+10);}
        if(!scope_->selected(key))return;
        if(mappings_.size()>=maxMappings){mapOverflow_=true;return;}
        mappings_.push_back({source,key,local,std::chrono::duration_cast<std::chrono::nanoseconds>(stamp.time_since_epoch()).count(),phase,positive});
    }
    // Control path after ordinary pump and writer joined. No callback writer
    // mutation can occur afterward.
    void sealOrdinary(bool settled,std::uint64_t drops,std::uint64_t published,std::uint64_t unmeasured,std::uint64_t rollovers,
        std::uint64_t unsupported,std::uint64_t overflow,std::uint64_t contention) noexcept {
        ordinarySettled_=settled;ordinaryDrops_=drops;ordinaryPublished_=published;ordinaryUnmeasured_=unmeasured;
        ordinaryRollovers_=rollovers;ordinaryUnsupported_=unsupported;ordinaryOverflow_=overflow;ordinaryContention_=contention;
    }
    void sample(BlockMeta m,std::span<const float> a,std::span<const float> b) noexcept {
        if(!allow_||revoked_.load(std::memory_order_acquire)||!m.fullSourceApproved||!m.instance||!m.identity||
           m.sourcePosition<0||!m.sourceLength||m.sourceRate<8000||m.sourceRate>192000||
           m.captureRate<8000||m.captureRate>maxRate||m.channels<1||m.channels>2||
           m.fractionBits<1||m.fractionBits>24||!m.step||m.deviceNs<0||a.empty()||
           (m.channels==2?b.size()!=a.size():!b.empty()))return;
        unsigned choice=0;while(choice<scope_->count&&scope_->selections[choice].identity!=m.identity)++choice;
        if(choice==scope_->count)return;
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
        w->frames+=count;w->lastBlock=block_;w->lastNs=m.deviceNs;w->lastSteadyNs=m.steadyNs;w->nextFixed=position+std::int64_t{count}*m.step;
        if(w->nextFixed>=limit)finalize(*w,End::NaturalEnd,true);
        else if(w->frames==f.captureRate*maxSeconds)finalize(*w,End::WindowCap,true);
    }
};
}
