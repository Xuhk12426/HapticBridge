#pragma once
// Shared bounded, SDK-independent source PCM publisher. The SDK-owned
// producer supplies isolated PCM, measured gain and lateral/position
// evidence. All FFT, JSON and file operations execute on the worker.
#include "EffectPcm.hpp"
#include <array>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <thread>
#include <type_traits>
#include <unordered_map>

namespace hb {
struct SourceObservation {
    std::uint64_t instance{}; // assigned by the game, distinct per playback
    const char* id{}; // static lifetime, explicit authored label (optional)
    Category category{};
    double level{}, confidence{}, pan{};
    bool hasPan{};
    EffectWindow window{};
    std::uint32_t stableId{}; bool hasStableId{};
    // Optional bounded copied content identity for reusable runtime adapters.
    std::array<char,65> stableKey{};
    Spatial coordinates{}; bool hasCoordinates{};
    std::array<char,129> sourceName{}; // bounded copied SDK metadata, optional
    std::array<char,129> sourceHint{}; // actual developer-owned context, never a category guess
};
struct SourceSnapshot {
    std::array<SourceObservation,32> observations{};
    unsigned count{};
    std::chrono::steady_clock::time_point stamp{};
};
static_assert(std::is_trivially_copyable_v<SourceSnapshot>);
static_assert(std::atomic<unsigned>::is_always_lock_free);

// Single callback producer, one consumer. Caller must stop the callback
// before destruction. The ring is bounded and never blocks the mixer.
class SourceSnapshotPump {
    Writer writer_;
    const std::string opaquePrefix_;
    const bool advertiseOwnership_;
    std::array<SourceSnapshot,8> queue_{};
    std::atomic<unsigned> write_{0},read_{0};
    std::atomic<bool> done_{false};
    std::atomic<std::uint64_t> dropped_{0},retired_{0},published_{0},unmeasured_{0};
    std::thread worker_;
    struct Active {std::string id; Category category; std::int64_t local; bool started{}; std::chrono::steady_clock::time_point lastStart{};};
    void run() noexcept {
        std::unordered_map<std::uint64_t,Active> active;
        auto last = std::chrono::steady_clock::now(), lastHeartbeat=last-std::chrono::seconds(1);
        bool observed=false;
        SourceSnapshot snapshot{}; // reusable worker scratch; copy active slots only
        auto retire=[&](Active& a){ if(a.started)writer_.put({a.id,a.local,Phase::Stop,a.category,0,0,{}, {},false,a.category==Category::Unknown?std::optional<Discovery>{Discovery{}}:std::nullopt},true); ++retired_; };
        try {
            while(!done_.load() || read_.load()!=write_.load()) {
                unsigned r=read_.load(std::memory_order_relaxed);
                if(r==write_.load(std::memory_order_acquire)) {
                    if(std::chrono::steady_clock::now()-last>=std::chrono::milliseconds(100)) {
                        for(auto& entry:active)retire(entry.second);
                        active.clear();observed=false;
                    }
                    std::this_thread::sleep_for(std::chrono::milliseconds(2));continue;
                }
                const auto& slot=queue_[r%queue_.size()];
                snapshot.count=slot.count;snapshot.stamp=slot.stamp;
                std::copy_n(slot.observations.begin(),snapshot.count,snapshot.observations.begin());
                read_.store(r+1,std::memory_order_release);
                auto now=std::chrono::steady_clock::now();
                // Never turn a stale callback backlog into fresh vibrations.
                if(snapshot.stamp>now||now-snapshot.stamp>std::chrono::milliseconds(100)) {++dropped_;continue;}
                last=snapshot.stamp;
                bool validWindow=false;
                for(auto it=active.begin();it!=active.end();) {
                    bool present=false;
                    for(unsigned k=0;k<snapshot.count;k++)if(snapshot.observations[k].instance==it->first){present=true;break;}
                    if(!present){retire(it->second);it=active.erase(it);}else ++it;
                }
                for(unsigned k=0;k<snapshot.count;k++) {
                    const auto& o=snapshot.observations[k];
                    auto reject=[&]{
                        ++unmeasured_;
                        auto existing=active.find(o.instance);
                        if(existing!=active.end()){retire(existing->second);active.erase(existing);}
                    };
                    if(!o.instance||(!o.id&&!o.hasStableId&&!o.stableKey[0])||!name(o.category)||o.category==Category::Any||
                       !std::isfinite(o.level)||o.level<0||!(o.confidence>=0&&o.confidence<=1)||
                       (o.hasPan&&!(o.pan>=-1&&o.pan<=1))||(o.hasCoordinates&&!project(o.coordinates))){reject();continue;}
                    std::string id=o.id?o.id:o.stableKey[0]?std::string(o.stableKey.begin(),std::find(o.stableKey.begin(),o.stableKey.end(),'\0')):opaquePrefix_+std::to_string(o.stableId);
                    if(!validId(id)){reject();continue;}
                    double rms=0;auto spectrum=analyze(o.window,rms);
                    const bool silent=!spectrum&&measuredSilence(o.window);
                    if(!spectrum&&!silent){reject();continue;}
                    validWindow=true;
                    // A gain value alone is not measured source intensity.
                    double level=spectrum?std::clamp(o.level*rms,0.0,1.0):0.0;
                    bool marker=spectrum&&level>0&&!observed;
                    if(!observed&&!marker)continue;
                    auto found=active.find(o.instance);
                    if(found==active.end())found=active.emplace(o.instance,Active{id,o.category,writer_.allocate()}).first;
                    auto& a=found->second;
                    if(a.id!=id||a.category!=o.category) {retire(a); a=Active{id,o.category,writer_.allocate()};}
                    Phase phase=!a.started||marker||now-a.lastStart>=std::chrono::milliseconds(80)?Phase::Start:Phase::Update;
                    std::optional<Discovery> discovery;
                    if(o.category==Category::Unknown){
                        auto end=std::find(o.sourceName.begin(),o.sourceName.end(),'\0');
                        auto hintEnd=std::find(o.sourceHint.begin(),o.sourceHint.end(),'\0');
                        Discovery md{std::string(o.sourceName.begin(),end),"",std::string(o.sourceHint.begin(),hintEnd),o.hasCoordinates};
                        if(!validDiscovery(Discovery{md.name,"","",{}}))md.name.clear();
                        if(!validDiscovery(Discovery{"","",md.sourceHint,{}}))md.sourceHint.clear();
                        discovery=std::move(md);
                    }
                    if(writer_.put({a.id,a.local,phase,a.category,level,o.hasPan?o.confidence:std::min(.25,o.confidence),o.hasPan&&!o.hasCoordinates?std::optional<double>{o.pan}:std::nullopt,spectrum,false,discovery,o.hasCoordinates?std::optional<Spatial>{o.coordinates}:std::nullopt,marker&&advertiseOwnership_,snapshot.stamp},true)) {
                        a.started=true;if(phase==Phase::Start)a.lastStart=now;++published_;if(marker){observed=true;lastHeartbeat=now;}
                    }
                }
                // Once genuinely measured, an empty but healthy producer
                // snapshot is a legitimate quiet game. All-invalid nonempty
                // snapshots revoke this evidence; silence does not fabricate
                // liveness after a disconnected producer resumes.
                if(snapshot.count&&!validWindow)observed=false;
                if(advertiseOwnership_&&observed&&now-lastHeartbeat>=std::chrono::milliseconds(200)&&writer_.pulse(true))lastHeartbeat=now;
            }
            for(auto& e:active)retire(e.second);
        } catch(...) { ++dropped_; }
    }
public:
    explicit SourceSnapshotPump(const std::filesystem::path& log,Adapter adapter,std::string opaquePrefix,bool advertiseOwnership=true):writer_(log,adapter,8000000,true),opaquePrefix_(std::move(opaquePrefix)),advertiseOwnership_(advertiseOwnership),worker_([this]{run();}) {}
    SourceSnapshotPump(const SourceSnapshotPump&)=delete;
    ~SourceSnapshotPump(){finish();}
    void finish(){done_.store(true);if(worker_.joinable())worker_.join();writer_.close();}
    bool offer(const SourceSnapshot& snapshot) noexcept {
        if(snapshot.count>snapshot.observations.size()||done_.load(std::memory_order_relaxed))return false;
        unsigned w=write_.load(std::memory_order_relaxed);
        if(w-read_.load(std::memory_order_acquire)>=queue_.size()){++dropped_;return false;}
        auto& slot=queue_[w%queue_.size()];slot.count=snapshot.count;slot.stamp=snapshot.stamp;
        for(unsigned k=0;k<slot.count;k++)slot.observations[k]=snapshot.observations[k];
        write_.store(w+1,std::memory_order_release);return true;
    }
    std::uint64_t dropped()const{return dropped_.load()+writer_.dropped();}
    std::uint64_t published()const{return published_.load();}
    std::uint64_t unmeasured()const{return unmeasured_.load();}
};
}
