#include "../../integrations/authorized-native/WwiseSourceEffect.hpp"
#include <cassert>
#include <cstdlib>
#include <type_traits>
#include <iostream>
struct Alloc final:AK::IAkPluginMemAlloc{
    unsigned allocated{},freed{};
    void* Malloc(size_t n)override{++allocated;return std::malloc(n);}
    void Free(void* p)override{++freed;std::free(p);}
#if defined(AK_MEMDEBUG)
    void* dMalloc(size_t n,const char*,AkUInt32)override{return Malloc(n);}
#endif
};
struct Voice final:AK::IAkVoicePluginInfo{
    AkGameObjectID GetGameObjectID()const override{return 101;}
    AkUInt32 GetNumEmitterListenerPairs()const override{return 0;}
    AKRESULT GetEmitterListenerPair(AkUInt32,AkEmitterListenerPair&)const override{return AK_Fail;}
    AkUInt32 GetNumGameObjectPositions()const override{return 0;}
    AKRESULT GetGameObjectPosition(AkUInt32,AkSoundPosition&)const override{return AK_Fail;}
    AK::SoundEngine::MultiPositionType GetGameObjectMultiPositionType()const override{return AK::SoundEngine::MultiPositionType_SingleSource;}
    AkReal32 GetGameObjectScaling()const override{return 1;}
#if AK_WWISESDK_VERSION_MAJOR >= 2017
    bool GetListeners(AkGameObjectID*,AkUInt32& count)const override{count=0;return true;}
    AKRESULT GetListenerData(AkGameObjectID,AkListener&)const override{return AK_Fail;}
#else
    AkUInt32 GetListenerMask()const override{return 0;}
    AKRESULT GetListenerData(AkUInt32,AkListener&)const override{return AK_Fail;}
#endif
    AkPlayingID GetPlayingID()const override{return 11;}
    AkPriority GetPriority()const override{return 1;}
    AkPriority ComputePriorityWithDistance(AkReal32)const override{return 1;}
};
struct Context final:AK::IAkEffectPluginContext{
    Voice voice;bool bus{},send{};AkUniqueID node=51;
    AK::IAkGlobalPluginContext* GlobalContext()const override{return nullptr;}
#if AK_WWISESDK_VERSION_MAJOR >= 2017
    AK::IAkGameObjectPluginInfo* GetGameObjectInfo()override{return &voice;}
    AkUniqueID GetNodeID()const override{return node;}
#endif
    AKRESULT GetOutputID(AkUInt32&,AkUInt32&)const override{return AK_Fail;}
    void GetPluginMedia(AkUInt32,AkUInt8*& p,AkUInt32& n)override{p=nullptr;n=0;}
    void GetPluginCustomGameData(void*& p,AkUInt32& n)override{p=nullptr;n=0;}
    AKRESULT PostMonitorData(void*,AkUInt32)override{return AK_Fail;}
    bool CanPostMonitorData()override{return false;}
    AKRESULT PostMonitorMessage(const char*,AK::Monitor::ErrorLevel)override{return AK_Fail;}
    AkReal32 GetDownstreamGain()override{return 1;}
    AKRESULT GetParentChannelConfig(AkChannelConfig&)const override{return AK_Fail;}
#if (defined AK_CPU_X86 || defined AK_CPU_X86_64) && !(defined AK_IOS)
    AK::IAkProcessorFeatures* GetProcessorFeatures()override{return nullptr;}
#endif
    bool IsSendModeEffect()const override{return send;}
    AK::IAkVoicePluginInfo* GetVoiceInfo()override{return bus?nullptr:&voice;}
};
int main(){
    static_assert(!std::is_abstract<hb::WwiseSourceEffect>::value,"Actual SDK interface must be implemented.");
    Alloc alloc;Context context;hb::WwiseVoiceTapRegistry registry;
    auto* effect=hb::WwiseSourceEffect::create(&alloc,registry,[](auto*,auto*)noexcept->AkUniqueID{return 51;});
    assert(effect&&alloc.allocated==1);
    AkPluginInfo info;assert(effect->GetPluginInfo(info)==AK_Success&&info.bIsInPlace&&info.uBuildVersion==AK_WWISESDK_VERSION_COMBINED);
    AkAudioFormat format{};AkChannelConfig stereo;stereo.SetStandard(AK_SPEAKER_SETUP_STEREO);
    format.SetAll(48000,stereo,32,8,AK_FLOAT,AK_NONINTERLEAVED);
    std::array<float,2048> pcm{};for(unsigned i=0;i<1024;i++)pcm[i]=pcm[i+1024]=.1f*std::sin(6.283185307179586*220*i/48000);
    auto unchanged=pcm;AkAudioBuffer audio;audio.AttachContiguousDeinterleavedData(pcm.data(),1024,1024,format.channelConfig);audio.eState=AK_DataReady;
    assert(effect->Init(&alloc,&context,nullptr,format)==AK_Success);
    effect->Execute(&audio);assert(pcm==unchanged&&audio.eState==AK_DataReady&&audio.uValidFrames==1024);
    unsigned count=0,stops=0;std::uint64_t first=0,last=0;
    auto visit=[&](auto key,const hb::EffectWindow* w,bool end,unsigned){
        assert(key.playing==11&&key.object==101&&key.node==51);if(w){++count;double rms=0;auto s=hb::analyze(*w,rms);assert(s&&(*s)[3]>.8);if(!first)first=key.serial;last=key.serial;}if(end)++stops;
    };
    auto poll=[&]{registry.poll([](auto){return true;},visit);};
    poll();assert(count==1&&stops==0);
    assert(effect->TimeSkip(960)==AK_DataReady);poll();assert(stops==1);
    effect->Execute(&audio);poll();assert(count==2&&first!=last);
    audio.eState=AK_NoMoreData;effect->Execute(&audio);poll();assert(count==3&&stops==2&&audio.eState==AK_NoMoreData&&pcm==unchanged);
    audio.eState=AK_DataReady;effect->Execute(&audio);poll();assert(count==3); // stale callback cannot resurrect an ended voice
    assert(effect->TimeSkip(960)==AK_NoMoreData);
    // Unsupported negotiated interleaved/integer PCM is transparent and must
    // never be read as a planar float buffer.
    AkAudioFormat unsupported;unsupported.SetAll(48000,stereo,16,4,AK_INT,AK_INTERLEAVED);
    std::array<short,32> small{};small[0]=1234;auto unchangedSmall=small;
    AkAudioBuffer wrongFormat;wrongFormat.AttachInterleavedData(small.data(),16,16,stereo);wrongFormat.eState=AK_DataReady;
    assert(effect->Init(&alloc,&context,nullptr,unsupported)==AK_Success);effect->Execute(&wrongFormat);poll();
    assert(count==3&&small==unchangedSmall&&wrongFormat.uValidFrames==16);
    context.bus=true;assert(effect->Init(&alloc,&context,nullptr,format)==AK_Success);effect->Execute(&audio);poll();assert(count==3);
    context.bus=false;context.send=true;assert(effect->Init(&alloc,&context,nullptr,format)==AK_Success);effect->Execute(&audio);poll();assert(count==3);
#if AK_WWISESDK_VERSION_MAJOR >= 2017
    context.send=false;context.node=52;assert(effect->Init(&alloc,&context,nullptr,format)==AK_Success);effect->Execute(&audio);poll();assert(count==3);
#endif
    assert(effect->Term(&alloc)==AK_Success&&alloc.freed==1&&pcm==unchanged);
    // Developer explicitly registered the source plugin, but did not supply
    // a game-specific classification or preselected sound node.
    context.bus=false;context.send=false;
    auto* discovered=hb::WwiseSourceEffect::create(&alloc,registry,nullptr,true);
    assert(discovered&&discovered->Init(&alloc,&context,nullptr,format)==AK_Success);
    discovered->Execute(&audio);unsigned discoveredCount=0;
    registry.poll([](auto){return true;},[&](auto key,const hb::EffectWindow* w,bool,unsigned){
        if(w){++discoveredCount;assert(hb::discoveredWwiseNode(key.node)=="wwise.node.52");}
    });
#if AK_WWISESDK_VERSION_MAJOR >= 2017
    assert(discoveredCount==1);
#else
    assert(discoveredCount==0); // exact node not exposed by this 2016 SDK
#endif
    assert(discovered->Term(&alloc)==AK_Success&&alloc.freed==2&&pcm==unchanged);

    std::cout<<"PASS actual Wwise SDK effect interface, virtual resume, end, bus/send rejection and transparent PCM\n";
}
