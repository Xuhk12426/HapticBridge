#pragma once
// Portable worker-side queue correlator for an explicitly authorized XAudio2
// voice owner. Never reads game memory or modifies playback. The owner MUST pin
// decoded PCM while this object retains a view and serialize all methods. A
// native callback must not call this class: relay bounded notifications instead.
#include "../authorized-native/XAudioPcm.hpp"
namespace hb::runtime {
class SourceVoiceCursor {
    struct Entry {
        std::uintptr_t context{};
        XAudioPcmView view{};
        std::uint64_t start{};
        bool eos{};
    };
    static constexpr unsigned capacity=16;
    std::array<Entry,capacity> queue_{};
    unsigned count_{};
    std::uint64_t next_{},last_{};
    bool known_{},observed_{};
    static bool duration(const XAudioPcmView& v,std::uint64_t& samples) noexcept {
        if(!v.valid()||v.loopCount==255)return false;
        auto frames=v.bytes/(v.width*v.channels);
        samples=(v.playLength?v.playLength:frames)+
            std::uint64_t(v.loopCount)*(v.loopLength?v.loopLength:frames);
        return true;
    }
public:
    // Call only at an independently established stream boundary (initial
    // creation or completed EOS); flush/ExitLoop is NOT proof of a reset.
    void begin(std::uint64_t confirmedStart=0) noexcept {
        count_=0;next_=last_=confirmedStart;known_=true;observed_=false;
    }
    void invalidate() noexcept {count_=0;known_=observed_=false;}
    bool submit(std::uintptr_t context,const XAudioPcmView& view,bool eos) noexcept {
        if(!known_||!context||!view.valid()||count_==capacity||
            (count_&&(queue_[count_-1].eos||queue_[count_-1].view.loopCount==255))){
            invalidate();return false;
        }
        for(unsigned i=0;i<count_;++i)if(queue_[i].context==context){invalidate();return false;}
        std::uint64_t n=0;
        if(view.loopCount!=255&&(!duration(view,n)||n>std::numeric_limits<std::uint64_t>::max()-next_)){
            invalidate();return false;
        }
        queue_[count_++]={context,view,next_,eos};
        next_+=n;
        return true;
    }
    // OnBufferEnd can refer to flushed or out-of-order submissions; the
    // owner must invalidate on FlushSourceBuffers, ExitLoop and voice errors.
    // Return/release the PCM only after this call on the serialized worker.
    bool end(std::uintptr_t context) noexcept {
        if(!known_||!count_||queue_[0].context!=context){invalidate();return false;}
        const bool eos=queue_[0].eos;
        for(unsigned i=1;i<count_;++i)queue_[i-1]=queue_[i];
        queue_[--count_]={};
        if(eos)invalidate(); // the stream counter's next value needs confirmation
        return true;
    }
    struct State {
        std::uintptr_t context{};
        unsigned buffersQueued{};
        std::uint64_t samplesPlayed{};
        bool running{}; // explicit owner/voice state; stopped state context is next buffer
    };
    bool snapshot(const State& state,EffectWindow& out) noexcept {
        out.frames=0;
        if(!known_||!state.running)return false;
        if(!state.buffersQueued||!state.context)return false;
        // Correlation need not be exact queue length: callback delivery may
        // transiently lag, but context and sample count must agree.
        if(observed_&&state.samplesPlayed<last_){invalidate();return false;}
        for(unsigned i=0;i<count_;++i)if(queue_[i].context==state.context){
            auto& e=queue_[i];
            if(state.samplesPlayed<e.start)return false;
            unsigned frame=0;
            if(!e.view.frameAt(state.samplesPlayed-e.start,frame))return false;
            last_=state.samplesPlayed;observed_=true;
            return e.view.snapshot(last_-e.start,out);
        }
        return false;
    }
    bool known()const noexcept{return known_;}
    unsigned queued()const noexcept{return count_;}
};
}
