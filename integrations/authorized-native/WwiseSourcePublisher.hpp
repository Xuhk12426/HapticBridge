#pragma once
// Game-owned non-mixer worker for the authorized per-voice Wwise plugin.
// No proprietary SDK binary, process hook, mixed bus or guessed semantics.
// The resolver supplies actual game-owned event/node context and effective gain
// (or 1 ONLY when the observed buffer already includes that gain).
#include "WwiseVoiceTap.hpp"
#include <memory>
#include <unordered_map>

namespace hb {
struct WwiseSourceContext {
    Category category{Category::Unknown};
    std::string authoredId; // optional, otherwise exact SDK sound node identity
    std::optional<Discovery> discovery;
    std::optional<double> effectiveGain;
    double confidence{.25};
    std::optional<Spatial> spatial; // actual selected listener and emitter
};

class WwiseSourcePublisher {
    WwiseVoiceTapRegistry& registry_;
    Writer writer_;
    struct Active {
        std::string id;
        Category category;
        std::optional<Discovery> discovery;
        std::unique_ptr<Voice> voice;
        std::chrono::steady_clock::time_point lastWindow{};
    };
    std::unordered_map<std::uint64_t,Active> active_;
    std::chrono::steady_clock::time_point lastHeartbeat_{},lastMeasured_{};
    bool observed_{false},closed_{false};
    std::uint64_t rejected_{},published_{},clipped_{},stalled_{};
    static bool same(const std::optional<Discovery>& a,const std::optional<Discovery>& b) {
        if(a.has_value()!=b.has_value())return false;
        if(!a)return true;
        return a->name==b->name&&a->bus==b->bus&&a->sourceHint==b->sourceHint&&a->spatial==b->spatial;
    }
    void retire(std::uint64_t serial) {
        auto found=active_.find(serial);
        if(found!=active_.end()){found->second.voice->end();active_.erase(found);}
    }
public:
    WwiseSourcePublisher(WwiseVoiceTapRegistry& registry,const std::filesystem::path& path)
        :registry_(registry),writer_(path,Adapter::Wwise,8000000,true) {active_.reserve(32);}
    WwiseSourcePublisher(const WwiseSourcePublisher&)=delete;
    ~WwiseSourcePublisher(){close();}
    // Single game-owned worker; resolver may use the game's cached, documented
    // SDK state, never untrusted model-directed execution. Audio callbacks only
    // enqueue their preallocated PCM windows via WwiseVoiceTapRegistry.
    template<class Resolver>
    void poll(Resolver&& resolve,bool freshEngineHealth=false) {
        if(closed_)return;
        // True only on fresh authoritative owner evidence that the
        // configured isolated source acquisition is running and fully
        // updated (including genuine idle silence). A mere worker poll is
        // not an SDK heartbeat, and an old caller is safe by default.
        auto now=std::chrono::steady_clock::now();
        bool sawWindow=false,validWindow=false;
        registry_.poll([&](WwiseVoiceIdentity key){
            auto a=active_.find(key.serial);
            return a==active_.end()||a->second.voice->isTransient();
        },[&](WwiseVoiceIdentity key,const EffectWindow* window,bool ending,unsigned){
            try{if(window) {
                sawWindow=true;
                auto context=resolve(key);
                // SDK 2017+ downstream gain for a voice can be 1 even when
                // actual dry-path gain is different. Never use missing gain,
                // an unverified attenuation curve, an unidentified listener
                // or a filename as a confirmed physical event.
                if(!context||!context->effectiveGain||!std::isfinite(*context->effectiveGain)||
                   *context->effectiveGain<0||
                   !name(context->category)||context->category==Category::Any||
                   !(context->confidence>=0&&context->confidence<=1)||
                   (context->spatial&&!project(*context->spatial))||
                   (context->discovery&&!validDiscovery(*context->discovery))) {
                    ++rejected_;retire(key.serial);
                } else {
                    double rms=0;auto spectrum=analyze(*window,rms);
                    auto id=context->authoredId.empty()?discoveredWwiseNode(key.node):context->authoredId;
                    const bool silent=!spectrum&&measuredSilence(*window);
                    if((!spectrum&&!silent)||!validId(id)){++rejected_;retire(key.serial);}
                    else {
                        if((!spectrum||rms*(*context->effectiveGain)<=0)&&!observed_){
                            // Silence alone cannot establish ownership, but
                            // an ending callback still retires its old identity.
                            if(ending)retire(key.serial);
                            return;
                        }
                        auto metadata=context->discovery;
                        if(context->category==Category::Unknown&&!metadata)metadata=Discovery{};
                        if(metadata&&!metadata->spatial.has_value())metadata->spatial=context->spatial.has_value();
                        auto a=active_.find(key.serial);
                        if(a!=active_.end()&&(a->second.id!=id||a->second.category!=context->category||!same(a->second.discovery,metadata))) {
                            retire(key.serial);a=active_.end();
                        }
                        if(a==active_.end()) {
                            a=active_.emplace(key.serial,Active{id,context->category,metadata,std::make_unique<Voice>(writer_,id,context->category,metadata,true),now}).first;
                        }
                        double level=rms*(*context->effectiveGain);if(level>1)++clipped_;
                        // Pair the first measured Start and owner marker in
                        // one queue slot, with the original PCM capture time.
                        bool marker=spectrum&&level>0&&!observed_;
                        if(a->second.voice->tick(std::min(1.,level),context->confidence,context->spatial,spectrum,marker,window->captureStamp)){
                            ++published_;validWindow=true;a->second.lastWindow=now;lastMeasured_=now;
                            if(marker){observed_=true;lastHeartbeat_=now;}
                        }
                    }
                }
            }}catch(...){++rejected_;retire(key.serial);}
            if(ending)retire(key.serial);
        });
        // A configured plugin/file name is NOT live acquisition. Only begin
        // producer heartbeats after the first genuine isolated measured
        // observation. A quiet healthy game may then remain silent without
        // accidentally invoking mixed-audio fallback.
        bool stale=false;
        for(auto it=active_.begin();it!=active_.end();){
            if(now-it->second.lastWindow<std::chrono::milliseconds(100)){++it;continue;}
            it->second.voice->end();it=active_.erase(it);++stalled_;stale=true;
        }
        if((sawWindow&&!validWindow&&active_.empty())||(stale&&!validWindow)||
           (!freshEngineHealth&&!validWindow&&now-lastMeasured_>=std::chrono::milliseconds(100)))
            observed_=false;
        // Healthy, explicitly verified idle can keep ownership after a
        // first measured source. Missing/stalled SDK callbacks cannot.
        try{if(observed_&&now-lastHeartbeat_>=std::chrono::milliseconds(200)&&writer_.pulse(true))lastHeartbeat_=now;}catch(...){++rejected_;}
    }
    void close() noexcept {
        if(closed_)return;closed_=true;
        for(auto& a:active_)a.second.voice->end();
        active_.clear();writer_.close();
    }
    std::uint64_t rejected()const noexcept{return rejected_+registry_.rejected();}
    std::uint64_t published()const noexcept{return published_;}
    std::uint64_t clipped()const noexcept{return clipped_;}
    std::uint64_t stalled()const noexcept{return stalled_;}
    std::uint64_t writerDrops()const noexcept{return writer_.dropped();}
    std::uint64_t mailboxDrops()const noexcept{return registry_.droppedSnapshots();}
};
}
