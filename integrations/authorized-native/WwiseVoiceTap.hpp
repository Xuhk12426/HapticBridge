#pragma once
// Developer-owned Wwise in-place effect adapter. A distinct mailbox belongs
// to each plugin INSTANCE, not merely to a playing event ID (one PostEvent
// can start several voices). A licensed plugin's Init/Execute/Term delegates
// to this helper; no hook, bus replacement, registration ID or vendor code.
#include "Wwise.hpp"
#include <limits>

namespace hb {
inline std::string discoveredWwiseNode(AkUniqueID node){return "wwise.node."+std::to_string(node);}
struct WwiseVoiceIdentity {
    AkPlayingID playing{AK_INVALID_PLAYING_ID};
    AkGameObjectID object{AK_INVALID_GAME_OBJECT};
    AkUniqueID node{AK_INVALID_UNIQUE_ID};
    std::uint64_t serial{};
};
class WwiseVoiceTapRegistry {
    enum : std::uint64_t { Free, Reserving, Active, Writing, EndRequested, Ending };
    static constexpr std::uint64_t StateMask=7;
    static std::uint64_t token(std::uint64_t serial,std::uint64_t state)noexcept{return (serial<<3)|state;}
    static constexpr unsigned capacity=32;
    struct Slot {
        std::atomic<std::uint64_t> state{Free};
        WwiseVoiceIdentity key;
        EffectMailbox mailbox;
    };
    std::array<Slot,capacity> slots_{};
    std::atomic<std::uint64_t> generation_{0};
    std::atomic<unsigned> rejected_{0};
public:
    struct Lease {unsigned index{capacity};std::uint64_t serial{};};
    unsigned rejected()const noexcept{return rejected_.load(std::memory_order_relaxed);}
    std::uint64_t droppedSnapshots()const noexcept{std::uint64_t total=0;for(const auto& s:slots_)total+=s.mailbox.dropped();return total;}
    // Use exact developer-approved isolated actor/voice plugin instances.
    // 2016.1 does not expose GetNodeID; the registered plugin must pass its
    // explicitly authorized sound node from game-owned configuration.
    Lease attachVoice(AkPlayingID playing,AkGameObjectID object,AkUniqueID node,bool authorized)noexcept{
        if(!authorized||playing==AK_INVALID_PLAYING_ID||object==AK_INVALID_GAME_OBJECT||node==AK_INVALID_UNIQUE_ID){++rejected_;return {};}
        for(unsigned i=0;i<capacity;i++){
            auto& s=slots_[i];std::uint64_t expected=Free;
            if(!s.state.compare_exchange_strong(expected,Reserving,std::memory_order_acq_rel))continue;
            auto serial=generation_.fetch_add(1,std::memory_order_relaxed)+1;
            if(serial==0||serial>(std::numeric_limits<std::uint64_t>::max()>>3)){s.state.store(Free,std::memory_order_release);++rejected_;return {};}
            s.key={playing,object,node,serial};
            s.state.store(token(serial,Active),std::memory_order_release);return {i,serial};
        }
        ++rejected_;return {};
    }
    // Call from the real plugin Init after negotiation. A null voice denotes
    // a bus; send/aux mixes are not isolated and are explicitly rejected.
    Lease attach(AK::IAkEffectPluginContext* context,AkUniqueID authorizedNode,bool allowed)noexcept{
        if(!context||context->IsSendModeEffect()){++rejected_;return {};}
        auto* voice=context->GetVoiceInfo();
        if(!voice){++rejected_;return {};}
        return attachVoice(voice->GetPlayingID(),voice->GetGameObjectID(),authorizedNode,allowed);
    }
    bool offer(Lease l,AkAudioBuffer* buffer,AkUInt32 rate)noexcept{
        if(l.index>=capacity||l.serial==0)return false;
        auto& s=slots_[l.index];
        auto active=token(l.serial,Active);
        if(!s.state.compare_exchange_strong(active,token(l.serial,Writing),std::memory_order_acq_rel))return false;
        bool accepted=captureWwiseEffectBuffer(s.mailbox,buffer,rate);
        auto writing=token(l.serial,Writing);
        if(!s.state.compare_exchange_strong(writing,token(l.serial,Active),std::memory_order_acq_rel)){
            // A concurrent Term requested ending while the callback owned
            // the slot. Publish final state only after that write finishes.
            s.state.store(token(l.serial,Ending),std::memory_order_release);
        }
        return accepted;
    }
    // SDK owner calls Term only after Execute is quiescent for that instance.
    // The slot can't be reused until the single consumer finishes its final
    // measured snapshot. A stale lease cannot publish to a successor.
    void end(Lease l)noexcept{
        if(l.index>=capacity||l.serial==0)return;
        auto& s=slots_[l.index];auto state=s.state.load(std::memory_order_acquire);
        for(unsigned retry=0;retry<3;retry++){
            if((state>>3)!=l.serial)return;
            auto phase=state&StateMask;
            if(phase!=Active&&phase!=Writing)return;
            if(s.state.compare_exchange_strong(state,token(l.serial,phase==Writing?EndRequested:Ending),std::memory_order_acq_rel))return;
        }
    }
    // One game update consumer. Visitor maps playing/object/node/serial to
    // the actual authorized game event, publishes using Voice, then ends the
    // lifecycle when ending=true. The callback never receives mixed PCM.
    // The authorized game worker may construct a Voice with discoveredWwiseNode(node), Category::Unknown and optional Discovery metadata. It does not invent a semantic category or select a listener.
    template<typename IsTransient,typename Visitor>
    void poll(IsTransient&& transient,Visitor&& visit){
        for(auto& s:slots_){
            auto state=s.state.load(std::memory_order_acquire)&StateMask;
            if(state!=Active&&state!=Ending)continue;
            auto key=s.key;EffectWindow window;
            bool has=s.mailbox.take(window,transient(key));
            if(has||state==Ending)visit(key,has?&window:nullptr,state==Ending,s.mailbox.dropped());
            if(state==Ending)s.state.store(Free,std::memory_order_release);
        }
    }
};
}
