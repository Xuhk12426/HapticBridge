#pragma once
// Developer-registered, transparent Wwise in-place actor/voice effect.
// The owner must register its own approved plugin ID and author it on isolated authorized
// source voices only (explicit discovery may include unclassified sources); no runtime patch, arbitrary process hook, vendor binaries,
// master/bus tap, or automatic compatibility claim.
#include "WwiseVoiceTap.hpp"
#include <AK/AkWwiseSDKVersion.h>
#include <AK/SoundEngine/Common/IAkPluginMemAlloc.h>

namespace hb {
class WwiseSourceEffect final : public AK::IAkInPlaceEffectPlugin {
public:
    // On Init, resolve the game-owned sound node and authorization from
    // configured plugin parameters. Returning 0 disables observation.
    // On SDKs exposing GetNodeID(), the result must match the SDK identity.
    using AuthorizedNode=AkUniqueID(*)(AK::IAkEffectPluginContext*,AK::IAkPluginParam*) noexcept;
    WwiseSourceEffect(WwiseVoiceTapRegistry& registry,AuthorizedNode authorize,bool discoverUnclassified=false) noexcept
        :registry_(registry),authorize_(authorize),discover_(discoverUnclassified){}
    ~WwiseSourceEffect() override{close();}
    static WwiseSourceEffect* create(AK::IAkPluginMemAlloc* allocator,WwiseVoiceTapRegistry& registry,AuthorizedNode authorize,bool discoverUnclassified=false) noexcept{
        if(!allocator)return nullptr;
        return AK_PLUGIN_NEW(allocator,WwiseSourceEffect(registry,authorize,discoverUnclassified));
    }
    AKRESULT Init(AK::IAkPluginMemAlloc*,AK::IAkEffectPluginContext* context,
        AK::IAkPluginParam* params,AkAudioFormat& format)override{
        close();key_={};rate_=0;channels_=0;ended_=false;
        // Failure in the private observer must not disrupt original playback.
        if(!context||(!authorize_&&!discover_)||context->IsSendModeEffect()||format.GetNumChannels()<1||
            format.GetNumChannels()>2||format.uSampleRate<4000||format.uSampleRate>384000||
            format.GetBitsPerSample()!=32||format.GetTypeID()!=AK_FLOAT||format.GetInterleaveID()!=AK_NONINTERLEAVED)return AK_Success;
        auto* voice=context->GetVoiceInfo();
        if(!voice)return AK_Success;
        auto node=authorize_?authorize_(context,params):AK_INVALID_UNIQUE_ID;
#if AK_WWISESDK_VERSION_MAJOR >= 2017
        // Explicit developer opt-in permits opaque node discovery on SDKs
        // exposing a real node identity. The plugin still only attaches to
        // isolated game-owned voices, never a bus or foreign process.
        if(node==AK_INVALID_UNIQUE_ID&&discover_)node=context->GetNodeID();
        if(node!=context->GetNodeID())return AK_Success;
#endif
        if(node==AK_INVALID_UNIQUE_ID||voice->GetPlayingID()==AK_INVALID_PLAYING_ID||
            voice->GetGameObjectID()==AK_INVALID_GAME_OBJECT)return AK_Success;
        key_={voice->GetPlayingID(),voice->GetGameObjectID(),node,0};
        rate_=format.uSampleRate;channels_=format.GetNumChannels();
        return AK_Success;
    }
    AKRESULT GetPluginInfo(AkPluginInfo& info)override{
        info=AkPluginInfo{};info.eType=AkPluginTypeEffect;
        info.uBuildVersion=AK_WWISESDK_VERSION_COMBINED;info.bIsInPlace=true;info.bCanChangeRate=false;
        return AK_Success;
    }
    void Execute(AkAudioBuffer* buffer)override{
        // No mutation, gain adjustment, effect tail, allocation, SDK/IO calls
        // or lock. A fresh lease only on actual resumed audio.
        if(!buffer||!rate_||ended_)return;
        if(buffer->HasData()&&buffer->uValidFrames>0&&buffer->NumChannels()==channels_){
            if(!lease_.serial)lease_=registry_.attachVoice(key_.playing,key_.object,key_.node,true);
            if(lease_.serial)registry_.offer(lease_,buffer,rate_);
        }
        if(buffer->eState==AK_NoMoreData){close();ended_=true;}
    }
    AKRESULT Reset()override{close();ended_=false;return AK_Success;}
    AKRESULT TimeSkip(AkUInt32)override{close();return ended_?AK_NoMoreData:AK_DataReady;}
    AKRESULT Term(AK::IAkPluginMemAlloc* allocator)override{
        close();if(!allocator)return AK_Fail;
        AK_PLUGIN_DELETE(allocator,this);return AK_Success;
    }
private:
    WwiseVoiceTapRegistry& registry_;
    AuthorizedNode authorize_;
    bool discover_{};
    WwiseVoiceIdentity key_{};
    WwiseVoiceTapRegistry::Lease lease_{};
    AkUInt32 rate_{},channels_{};bool ended_{};
    void close()noexcept{if(lease_.serial)registry_.end(lease_);lease_={};}
};
}
