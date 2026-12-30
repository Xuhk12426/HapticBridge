#pragma once
// Optional source-only developer integration. No injected code or vendor binaries.
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <deque>
#include <filesystem>
#include <iomanip>
#include <locale>
#include <mutex>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <thread>
#include <utility>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <io.h>
#include <fcntl.h>
#else
#include <unistd.h>
#endif

namespace hb {
enum class Adapter { Generic, FmodStudio, Wwise, OpenAL, FmodEx };
enum class Category { Impact, Engine, Ambient, Bright, Dig, Dialogue, Music, Unknown, Any, Ui };
enum class Phase { Start, Update, Stop };
struct Vec3 { double x{}, y{}, z{}; };
struct Spatial { Vec3 source, listener, right; };
inline bool valid(Vec3 v) {
    const auto component = [](double n){return std::isfinite(n) && std::abs(n) <= 1000000;};
    return component(v.x) && component(v.y) && component(v.z);
}
inline double norm2(Vec3 v) { return v.x*v.x + v.y*v.y + v.z*v.z; }
inline std::optional<double> project(const Spatial& s) {
    if (!valid(s.source) || !valid(s.listener) || !valid(s.right) ||
        norm2(s.right)<.5 || norm2(s.right)>1.5) return {};
    Vec3 d{s.source.x-s.listener.x,s.source.y-s.listener.y,s.source.z-s.listener.z};
    if (norm2(d)<1e-8) return 0.0;
    return std::clamp((d.x*s.right.x+d.y*s.right.y+d.z*s.right.z)/
        std::sqrt(norm2(d)*norm2(s.right)),-1.0,1.0);
}
inline bool validId(std::string_view id) {
    if(id.empty() || id.size()>64) return false;
    for(char c:id) if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='-'||c=='.')) return false;
    return true;
}
inline const char* name(Adapter v) {
    switch(v){case Adapter::Generic:return "Generic";case Adapter::FmodStudio:return "FmodStudio";case Adapter::Wwise:return "Wwise";case Adapter::OpenAL:return "OpenAL";case Adapter::FmodEx:return "FmodEx";}
    return nullptr;
}
inline const char* name(Category v) {
    switch(v){case Category::Impact:return "Impact";case Category::Engine:return "Engine";case Category::Ambient:return "Ambient";case Category::Bright:return "Bright";case Category::Dig:return "Dig";case Category::Dialogue:return "Dialogue";case Category::Music:return "Music";case Category::Unknown:return "Unknown";case Category::Any:return "Any";case Category::Ui:return "Ui";}
    return nullptr;
}
inline const char* name(Phase v) {
    switch(v){case Phase::Start:return "Start";case Phase::Update:return "Update";case Phase::Stop:return "Stop";}
    return nullptr;
}
using Spectrum=std::array<double,14>;
inline bool validSpectrum(const Spectrum& spectrum){double total=0;for(double p:spectrum){if(!(p>=0&&p<=1))return false;total+=p;}return std::abs(total-1)<.001;}
// All metadata strings are optional SDK-owned names/hints, not instructions.
struct Discovery { std::string name,bus,sourceHint;std::optional<bool> spatial; };
inline bool validDiscovery(const Discovery& d) {
    auto field=[](const std::string& value) {
        if(value.size()>128)return false;
        for(unsigned char c:value)if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||
            c==' '||c==':'||c=='/'||c=='.'||c=='-'||c=='_'||c=='{'||c=='}'))return false;
        return true;
    };
    return field(d.name)&&field(d.bus)&&field(d.sourceHint);
}
struct Packet { std::string id; std::int64_t instance; Phase phase; Category category; double level, confidence; std::optional<double> pan; std::optional<Spectrum> spectrum{}; bool heartbeat{}; std::optional<Discovery> discovery{}; std::optional<Spatial> spatial{}; bool precedeHeartbeat{}; std::chrono::steady_clock::time_point capturedAt{}; };

// Called on a game's update thread only. SDK callbacks use an atomic signal,
// not this writer. Queue and file are bounded; no disk I/O on the update thread.
class Writer {
    Adapter adapter_;
    std::FILE* file_;
    const std::size_t cap_;
    const bool rolling_;
    std::mutex mutex_;
    std::condition_variable cv_;
    std::deque<Packet> queue_;
    bool closing_{};
    std::thread thread_;
    std::atomic<bool> full_{false}, failed_{false};
    std::atomic<std::uint64_t> dropped_{0},rollovers_{0};
    std::int64_t next_{};
    void work() noexcept {
        std::int64_t sequence=0,epoch=0; std::size_t written=0;
        auto beginEpoch=[&] {
            if(std::fflush(file_)!=0)return false;
#ifdef _WIN32
            if(_chsize_s(_fileno(file_),0)!=0)return false;
#else
            if(::ftruncate(::fileno(file_),0)!=0)return false;
#endif
            if(std::fseek(file_,0,SEEK_SET)!=0)return false;
            const auto header=std::string("{\"HapticBridgeEpoch\":")+std::to_string(++epoch)+"}\n";
            if(std::fwrite(header.data(),1,header.size(),file_)!=header.size()||std::fflush(file_)!=0)return false;
            written=header.size();return true;
        };
        try {
            if(rolling_&&!beginEpoch())throw std::runtime_error("cannot initialize rolling log");
            for(;;) {
                Packet p;
                {
                    std::unique_lock<std::mutex> lock(mutex_);
                    cv_.wait(lock,[&]{return closing_ || !queue_.empty();});
                    if(queue_.empty()) break;
                    p=std::move(queue_.front()); queue_.pop_front();
                }
                const auto now=std::chrono::steady_clock::now();
                // A stalled file writer cannot turn old queued evidence or
                // health into a fresh receiver timestamp. Stops remain safe.
                if((p.heartbeat||p.phase!=Phase::Stop)&&(p.capturedAt>now||now-p.capturedAt>std::chrono::milliseconds(100))){++dropped_;continue;}
                std::ostringstream json; json.imbue(std::locale::classic());
                if(p.precedeHeartbeat)json<<"{\"HapticBridgeEffectsAlive\":1}\n";
                if(p.heartbeat)json<<"{\"HapticBridgeEffectsAlive\":1}\n";
                else {
                json<<std::setprecision(9)<<"{\"Version\":"<<(p.discovery?3:(p.spectrum?2:1))<<",\"Adapter\":\""<<name(adapter_)
                    <<"\",\"Sequence\":"<<++sequence<<",\"Id\":\""<<p.id
                    <<"\",\"Instance\":"<<p.instance<<",\"Phase\":\""<<name(p.phase)
                    <<"\",\"Category\":\""<<name(p.category)<<"\",\"Level\":"<<(p.phase==Phase::Stop?0:p.level)
                    <<",\"Confidence\":"<<p.confidence;
                if(p.spatial) {
                    auto vec=[&](const char* field,Vec3 v){json<<",\""<<field<<"\":["<<v.x<<','<<v.y<<','<<v.z<<']';};
                    vec("Source",p.spatial->source);vec("Listener",p.spatial->listener);vec("ListenerRight",p.spatial->right);
                } else if(p.pan) json<<",\"Pan\":"<<*p.pan;
                if(p.discovery) {
                    auto field=[&](const char* key,const std::string& value){json<<'\"'<<key<<"\":";if(value.empty())json<<"null";else json<<'\"'<<value<<'\"';};
                    json<<",\"Discovery\":{";field("Name",p.discovery->name);json<<',';field("Bus",p.discovery->bus);json<<',';field("SourceHint",p.discovery->sourceHint);
                    json<<",\"Spatial\":";if(p.discovery->spatial)json<<(*p.discovery->spatial?"true":"false");else json<<"null";json<<'}';
                }
                if(p.spectrum){json<<",\"Spectrum\":[";bool first=true;for(double x:*p.spectrum){if(!first)json<<',';first=false;json<<x;}json<<']';}
                json<<"}\n";}
                auto line=json.str();
                if(full_ || written+line.size()>cap_) {
                    if(!rolling_){full_=true; ++dropped_;continue;}
                    if(!beginEpoch()){failed_=true;++dropped_;break;}
                    ++rollovers_;
                    if(written+line.size()>cap_) {++dropped_;continue;}
                }
                if(std::fwrite(line.data(),1,line.size(),file_)!=line.size() || std::fflush(file_)!=0) {
                    failed_=true; ++dropped_; break;
                }
                written+=line.size();
            }
        } catch(...) { failed_=true; }
        if(std::fclose(file_)!=0) failed_=true;
        std::lock_guard<std::mutex> lock(mutex_);
        dropped_+=queue_.size(); queue_.clear(); closing_=true;
    }
public:
    explicit Writer(const std::filesystem::path& path, Adapter adapter, std::size_t cap=8000000, bool rolling=false):
        adapter_(adapter),file_(nullptr),cap_(std::clamp<std::size_t>(cap,1024,64000000)),rolling_(rolling) {
        if(!name(adapter_)) throw std::invalid_argument("unsupported adapter");
        // The parent directory must be selected by the developer; do not write
        // inside an unrelated game's files. Exclusive-create never truncates.
#ifdef _WIN32
        // Explicit Win32 sharing is needed: the .NET receiver tails while
        // the writer holds the file. CREATE_NEW refuses existing targets.
        HANDLE handle=CreateFileW(path.c_str(),GENERIC_WRITE,FILE_SHARE_READ,
            nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
        if(handle!=INVALID_HANDLE_VALUE) {
            const int fd=_open_osfhandle(reinterpret_cast<intptr_t>(handle),_O_WRONLY|_O_BINARY);
            if(fd<0)CloseHandle(handle);
            else {file_=_fdopen(fd,"wb");if(!file_)_close(fd);}
        }
#else
        file_=std::fopen(path.c_str(),"wbx");
#endif
        if(!file_) throw std::runtime_error("cannot exclusively create event log");
        try {thread_=std::thread([this]{work();});} catch(...) {std::fclose(file_);throw;}
    }
    Writer(const Writer&)=delete; Writer& operator=(const Writer&)=delete;
    ~Writer(){close();}
    void close() {
        {std::lock_guard<std::mutex> lock(mutex_);closing_=true;}
        cv_.notify_one(); if(thread_.joinable())thread_.join();
    }
    bool full() const {return full_;} bool failed() const {return failed_;}
    std::uint64_t dropped() const {return dropped_;}
    std::uint64_t rollovers() const {return rollovers_;}
    // Allocate monotonically unique IDs for every actual playback, not every event name.
    std::int64_t allocate() {std::lock_guard<std::mutex> lock(mutex_);return next_==INT64_MAX?0:++next_;}
    bool pulse(bool worker=false){return put({"",0,Phase::Stop,Category::Unknown,0,0,{}, {},true},worker);}
    bool put(Packet p,bool worker=false) {
        const auto now=std::chrono::steady_clock::now();
        if(p.capturedAt==std::chrono::steady_clock::time_point{})p.capturedAt=now;
        if((p.heartbeat||p.phase!=Phase::Stop)&&(p.capturedAt>now||now-p.capturedAt>std::chrono::milliseconds(100))){++dropped_;return false;}
        if(p.precedeHeartbeat&&(p.heartbeat||p.phase!=Phase::Start||!p.spectrum||p.level<=0)){++dropped_;return false;}
        if(!p.heartbeat && (!validId(p.id)||p.instance<=0||!name(p.phase)||!name(p.category)||
            !(p.level>=0&&p.level<=1)||!(p.confidence>=0&&p.confidence<=1)||
            (p.pan && !(*p.pan>=-1&&*p.pan<=1)) || (p.discovery&&!validDiscovery(*p.discovery)) || (p.spatial&&(p.pan||!project(*p.spatial))) || (p.spectrum && (p.phase==Phase::Stop||!validSpectrum(*p.spectrum))))) {++dropped_;return false;}
        // Callback callers drop on contention. A dedicated non-audio worker
        // may wait only for the short queue bookkeeping mutex; file I/O is
        // outside it. The receiver expires stale voices.
        std::unique_lock<std::mutex> lock(mutex_,std::defer_lock);
        if(worker)lock.lock();else (void)lock.try_lock();
        if(!lock || closing_ || full_ || failed_) {++dropped_;return false;}
        if(queue_.size()>=128){
            auto update=std::find_if(queue_.begin(),queue_.end(),[](const Packet& item){return item.phase==Phase::Update;});
            if(p.phase==Phase::Update || update==queue_.end()) {++dropped_;return false;}
            queue_.erase(update);++dropped_;
        }
        queue_.push_back(std::move(p)); lock.unlock();cv_.notify_one();return true;
    }
};

// Owned by the authorized game on its update thread; no game audio ownership.
// Dispose/end before unloading its native event. Call update at 20–50 ms.
class Voice {
    Writer& writer_;
    std::string id_; Category cat_; std::int64_t instance_{}; std::optional<Discovery> discovery_;
    bool started_{},worker_{};
    std::chrono::steady_clock::time_point lastStart_{};
public:
    Voice(Writer& writer,std::string id,Category category,std::optional<Discovery> discovery={},bool dedicatedWorker=false):writer_(writer),id_(std::move(id)),cat_(category),discovery_(std::move(discovery)),worker_(dedicatedWorker){
        if(cat_==Category::Unknown&&!discovery_)discovery_=Discovery{};
        if(!validId(id_)||!name(cat_)||(discovery_&&!validDiscovery(*discovery_)))throw std::invalid_argument("invalid authored event");
    }
    Voice(const Voice&)=delete; Voice& operator=(const Voice&)=delete;
    ~Voice(){end();}
    bool tick(double level,double confidence,std::optional<Spatial> spatial={},std::optional<Spectrum> spectrum={},bool ownershipMarker=false,std::chrono::steady_clock::time_point capturedAt={}) {
        std::optional<double> pan;
        if(spatial) {pan=project(*spatial);if(!pan)confidence=std::min(confidence,.25);}
        else confidence=std::min(confidence,.25);
        // If an earlier Start could not enqueue, retry it instead of creating an orphan Update.
        if(!instance_) instance_=writer_.allocate();
        // An authoritative heartbeat repeats Start for the same playback
        // identity. A late consumer or a dropped initial Start can recover
        // without accepting unauthenticated/orphan Update records.
        const auto now=std::chrono::steady_clock::now();
        const auto phase=!started_ || ownershipMarker || now-lastStart_>=std::chrono::milliseconds(80)?Phase::Start:Phase::Update;
        const bool accepted=writer_.put({id_,instance_,phase,cat_,level,confidence,spatial&&pan?std::nullopt:pan,spectrum,false,discovery_,spatial&&pan?spatial:std::nullopt,ownershipMarker,capturedAt},worker_);
        if(accepted){started_=true;if(phase==Phase::Start)lastStart_=now;}
        return accepted;
    }
    bool isTransient() const noexcept { return cat_==Category::Impact || cat_==Category::Dig || cat_==Category::Unknown; }
    void end() noexcept {
        if(started_) {
            try {writer_.put({id_,instance_,Phase::Stop,cat_,0,0,{}, {},false,discovery_},worker_);} catch(...) {}
        }
        started_=false;instance_=0;
    }
};
} // namespace hb
