#pragma once
// For engines which own OpenAL on the mixing thread rather than a normal
// game-update thread. Capture only fixed POD observations in the callback;
// no strings, allocation, file I/O, locks, worker wakeups or SDK calls off
// the game's context-owning thread. Worker converts snapshots into JSONL.
#include "OpenAL.hpp"
#include "EffectPcm.hpp"
#include <array>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <thread>
#include <type_traits>
#include <unordered_map>

namespace hb {
struct OpenALObservation {
    std::uint64_t instance{}; // assigned by the game, distinct per playback
    const char* id{}; // static lifetime, explicit authored label (optional)
    Category category{};
    double level{}, confidence{}, pan{};
    bool hasPan{};
    EffectWindow window{};
    std::uint32_t stableId{}; bool hasStableId{};
    Spatial coordinates{}; bool hasCoordinates{};
};
struct OpenALSnapshot {
    std::array<OpenALObservation,32> observations{};
    unsigned count{};
    std::chrono::steady_clock::time_point stamp{};
};
static_assert(std::is_trivially_copyable_v<OpenALSnapshot>);
static_assert(std::atomic<unsigned>::is_always_lock_free);

// Single callback producer, one consumer. Caller must stop the callback
// before destruction. The ring is bounded and never blocks the mixer.
class OpenALSnapshotPump {
    Writer writer_;
    std::array<OpenALSnapshot,8> queue_{};
    std::atomic<unsigned> write_{0},read_{0};
    std::atomic<bool> done_{false};
    std::atomic<std::uint64_t> dropped_{0},retired_{0},published_{0};
    std::thread worker_;
    struct Active {std::string id; Category category; std::int64_t local; bool started{}; std::chrono::steady_clock::time_point lastStart{};};
    void run() noexcept {
        std::unordered_map<std::uint64_t,Active> active;
        auto last = std::chrono::steady_clock::now(), lastHeartbeat=last-std::chrono::seconds(1);
        auto retire=[&](Active& a){ if(a.started)writer_.put({a.id,a.local,Phase::Stop,a.category,0,0,{}, {},false,a.category==Category::Unknown?std::optional<Discovery>{Discovery{}}:std::nullopt},true); ++retired_; };
        try {
            while(!done_.load() || read_.load()!=write_.load()) {
                unsigned r=read_.load(std::memory_order_relaxed);
                if(r==write_.load(std::memory_order_acquire)) {
                    if(std::chrono::steady_clock::now()-last>=std::chrono::milliseconds(100)) {
                        for(auto& entry:active)retire(entry.second);
                        active.clear();
                    }
                    std::this_thread::sleep_for(std::chrono::milliseconds(2));continue;
                }
                auto snapshot=queue_[r%queue_.size()];read_.store(r+1,std::memory_order_release);
                auto now=std::chrono::steady_clock::now();
                // Never turn a stale callback backlog into fresh vibrations.
                if(now-snapshot.stamp>std::chrono::milliseconds(100)) {++dropped_;continue;}
                last=snapshot.stamp;
                if(now-lastHeartbeat>=std::chrono::milliseconds(200)&&writer_.pulse(true))lastHeartbeat=now;
                for(auto it=active.begin();it!=active.end();) {
                    bool present=false;
                    for(unsigned k=0;k<snapshot.count;k++)if(snapshot.observations[k].instance==it->first){present=true;break;}
                    if(!present){retire(it->second);it=active.erase(it);}else ++it;
                }
                for(unsigned k=0;k<snapshot.count;k++) {
                    const auto& o=snapshot.observations[k];
                    if(!o.instance||(!o.id&&!o.hasStableId)||!name(o.category))continue;
                    std::string id=o.id?o.id:"openal.sound."+std::to_string(o.stableId);
                    if(!validId(id))continue;
                    auto found=active.find(o.instance);
                    if(found==active.end())found=active.emplace(o.instance,Active{id,o.category,writer_.allocate()}).first;
                    auto& a=found->second;
                    if(a.id!=id||a.category!=o.category) {retire(a); a=Active{id,o.category,writer_.allocate()};}
                    Phase phase=!a.started||now-a.lastStart>=std::chrono::milliseconds(80)?Phase::Start:Phase::Update;
                    double level=o.level;std::optional<Spectrum> spectrum;
                    if(o.window.frames){double rms=0;spectrum=analyze(o.window,rms);level*=rms;}
                    if(writer_.put({a.id,a.local,phase,a.category,level,o.hasPan?o.confidence:std::min(.25,o.confidence),o.hasPan&&!o.hasCoordinates?std::optional<double>{o.pan}:std::nullopt,spectrum,false,o.category==Category::Unknown?std::optional<Discovery>{Discovery{"","","",o.hasCoordinates}}:std::nullopt,o.hasCoordinates?std::optional<Spatial>{o.coordinates}:std::nullopt},true)) {
                        a.started=true;if(phase==Phase::Start)a.lastStart=now;++published_;
                    }
                }
            }
            for(auto& e:active)retire(e.second);
        } catch(...) { ++dropped_; }
    }
public:
    explicit OpenALSnapshotPump(const std::filesystem::path& log):writer_(log,Adapter::OpenAL,8000000,true),worker_([this]{run();}) {}
    OpenALSnapshotPump(const OpenALSnapshotPump&)=delete;
    ~OpenALSnapshotPump(){done_.store(true);if(worker_.joinable())worker_.join();writer_.close();}
    // Call on the owning context thread, after the game's AL error checks.
    // An AL source's gain and distance multiplier are not waveform RMS.
    static bool read(ALuint source, bool spatial, bool knownCenter, OpenALObservation& o) noexcept {
        if(!alcGetCurrentContext() || !alIsSource(source))return false;
        ALint state=AL_INITIAL,relative=AL_FALSE; ALfloat gain=0,x=0,y=0,z=0,listener[3]{},orient[6]{};
        alGetSourcei(source,AL_SOURCE_STATE,&state);alGetSourcef(source,AL_GAIN,&gain);
        if(alGetError()!=AL_NO_ERROR||state!=AL_PLAYING||!std::isfinite(gain)||gain<0)return false;
        o.level=std::clamp<double>(gain,0,1);o.confidence=.25;
        if(knownCenter){o.pan=0;o.hasPan=true;o.confidence=1;return true;}
        if(!spatial)return true;
        alGetSourcei(source,AL_SOURCE_RELATIVE,&relative);alGetSource3f(source,AL_POSITION,&x,&y,&z);
        if(relative==AL_FALSE){alGetListenerfv(AL_POSITION,listener);alGetListenerfv(AL_ORIENTATION,orient);}
        if(alGetError()!=AL_NO_ERROR)return false;
        std::optional<double> pan;
        if(relative==AL_TRUE){o.coordinates=Spatial{{x,y,z},{0,0,0},{1,0,0}};pan=project(o.coordinates);}
        else if(relative==AL_FALSE){
            auto right=cross({orient[0],orient[1],orient[2]},{orient[3],orient[4],orient[5]});auto n=std::sqrt(norm2(right));
            if(std::isfinite(n)&&n>1e-6){o.coordinates=Spatial{{x,y,z},{listener[0],listener[1],listener[2]},{right.x/n,right.y/n,right.z/n}};pan=project(o.coordinates);}
            // Optional engine-specific distance attenuation is intentionally
            // not inferred here (distance models and gain limits vary).
        }
        if(pan){o.pan=*pan;o.hasPan=true;o.hasCoordinates=true;o.confidence=1;}
        return true;
    }
    bool offer(const OpenALSnapshot& snapshot) noexcept {
        if(snapshot.count>snapshot.observations.size()||done_.load(std::memory_order_relaxed))return false;
        unsigned w=write_.load(std::memory_order_relaxed);
        if(w-read_.load(std::memory_order_acquire)>=queue_.size()){++dropped_;return false;}
        auto& slot=queue_[w%queue_.size()];slot.count=snapshot.count;slot.stamp=snapshot.stamp;
        for(unsigned k=0;k<slot.count;k++)slot.observations[k]=snapshot.observations[k];
        write_.store(w+1,std::memory_order_release);return true;
    }
    std::uint64_t dropped()const{return dropped_.load()+writer_.dropped();}
    std::uint64_t published()const{return published_.load();}
};
}
