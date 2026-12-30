// Uses actual Audiokinetic public header types; does NOT load a proprietary
// Wwise sound engine or pretend this fixture is real gameplay.
#include "../../integrations/authorized-native/WwiseVoiceTap.hpp"
#include <AK/AkWwiseSDKVersion.h>
#include <cassert>
#include <iostream>
int main(int argc,char** argv){
    if(argc!=2)return 2;
    std::array<float,2048> pcm{};
    for(unsigned i=0;i<1024;i++)pcm[i]=pcm[i+1024]=.2f*std::sin(6.283185307179586*9000*i/48000);
    auto original=pcm;
    AkAudioBuffer audio; AkChannelConfig config; config.SetStandard(AK_SPEAKER_SETUP_STEREO);
    hb::EffectMailbox mailbox; audio.AttachContiguousDeinterleavedData(pcm.data(),1024,1024,config);
    assert(hb::captureWwiseEffectBuffer(mailbox,&audio,48000)); assert(pcm==original);
    // An ended one-shot with a subsequent silent mixer snapshot must retain
    // its measured attack rather than silently disappear before polling.
    pcm.fill(0); assert(hb::captureWwiseEffectBuffer(mailbox,&audio,48000));
    hb::WwiseEndSignal ended; ended.ended.store(true);
    hb::Writer writer(std::filesystem::path(argv[1])/"WwiseSpectrum.jsonl",hb::Adapter::Wwise);
    hb::Voice cue(writer,"fixture.effect",hb::Category::Impact);
    assert(hb::pollWwiseSpectrum(cue,1,ended,mailbox,1,1,hb::Spatial{{2,0,0},{0,0,0},{1,0,0}}));
    assert(!hb::pollWwiseSpectrum(cue,1,ended,mailbox,1,1,std::nullopt));
    // A late/duplicate producer callback may not resurrect the ended ID.
    pcm=original; assert(hb::captureWwiseEffectBuffer(mailbox,&audio,48000));
    assert(!hb::pollWwiseSpectrum(cue,1,ended,mailbox,1,1,std::nullopt));
    // Invalid backing buffer or claimed valid size must not be dereferenced.
    audio.uValidFrames=1025; assert(!hb::captureWwiseEffectBuffer(mailbox,&audio,48000));
    audio.ClearData(); audio.uValidFrames=1024; assert(!hb::captureWwiseEffectBuffer(mailbox,&audio,48000));
    // Exact SDK layout with a callback longer than the analysis window.
    // The early impact must not be lost because the final 1024 frames are silent.
    constexpr unsigned longFrames=3072;
    std::array<float,longFrames*2> longPcm{};
    for(unsigned i=384;i<1408;i++)longPcm[i]=longPcm[i+longFrames]=.2f*std::sin(6.283185307179586*9000*(i-384)/48000);
    auto longOriginal=longPcm;AkAudioBuffer longAudio;hb::EffectMailbox longMailbox;
    longAudio.AttachContiguousDeinterleavedData(longPcm.data(),longFrames,longFrames,config);
    assert(hb::captureWwiseEffectBuffer(longMailbox,&longAudio,48000));
    hb::EffectWindow longWindow;double longRms=0;
    assert(longMailbox.take(longWindow,true));
    auto longSpectrum=hb::analyze(longWindow,longRms);
    assert(longSpectrum&&longRms>.13&&longRms<.15&&(*longSpectrum)[11]>.9&&longPcm==longOriginal);
    // One playing ID can instantiate several actor-mixer voices. Distinct
    // fixed mailboxes preserve those sources and lifecycle independently.
    hb::WwiseVoiceTapRegistry registry;
    auto first=registry.attachVoice(11,101,51,true);
    auto second=registry.attachVoice(11,101,51,true);
    assert(first.serial&&second.serial&&first.serial!=second.serial);
    assert(!registry.attachVoice(11,101,51,false).serial);
    audio.AttachContiguousDeinterleavedData(pcm.data(),1024,1024,config);
    pcm=original;assert(registry.offer(first,&audio,48000));
    for(unsigned i=0;i<1024;i++)pcm[i]=pcm[i+1024]=.1f*std::sin(6.283185307179586*220*i/48000);
    auto independent=pcm;assert(registry.offer(second,&audio,48000));assert(pcm==independent);
    registry.end(first);assert(!registry.offer(first,&audio,48000));
    unsigned seen=0,ends=0;
    registry.poll([](auto){return true;},[&](auto key,const hb::EffectWindow* win,bool end,unsigned){
        assert(win);double rms=0;auto spectrum=hb::analyze(*win,rms);assert(spectrum);
        if(key.serial==first.serial){assert(end&&rms>.13&&rms<.15&&(*spectrum)[11]>.9);++ends;}
        else {assert(key.serial==second.serial&&!end&&rms>.06&&rms<.08&&(*spectrum)[3]>.8);}
        ++seen;
    });
    assert(seen==2&&ends==1);
    auto replacement=registry.attachVoice(12,102,52,true);assert(replacement.serial&&replacement.serial!=first.serial);
    assert(!registry.offer(first,&audio,48000));registry.end(first); // stale end cannot close new voice
    assert(registry.offer(replacement,&audio,48000));registry.end(replacement);registry.end(second);
    unsigned drained=0;registry.poll([](auto){return true;},[&](auto,const hb::EffectWindow*,bool end,unsigned){assert(end);++drained;});
    assert(drained==2);
    hb::Writer combined(std::filesystem::path(argv[1])/"WwiseRegistry.jsonl",hb::Adapter::Wwise);
    hb::Voice left(combined,"fixture.left",hb::Category::Impact),right(combined,"fixture.right",hb::Category::Impact);
    auto l=registry.attachVoice(31,301,61,true),r=registry.attachVoice(31,301,61,true);
    pcm=original;assert(registry.offer(l,&audio,48000));
    pcm=independent;assert(registry.offer(r,&audio,48000));
    auto publish=[&](auto key,const hb::EffectWindow* win,bool end,unsigned){
        auto& v=key.serial==l.serial?left:right;double pan=key.serial==l.serial?-2:2;
        if(win){double rms=0;auto spectrum=hb::analyze(*win,rms);assert(spectrum);
            assert(v.tick(rms,1,hb::Spatial{{pan,0,0},{0,0,0},{1,0,0}},spectrum));}
        if(end)v.end();
    };
    registry.poll([](auto){return true;},publish);
    registry.end(l);registry.end(r);registry.poll([](auto){return true;},publish);
    combined.close();
    writer.close();
    std::cout<<"PASS actual SDK header buffer "<<AK_WWISESDK_VERSION_MAJOR<<'.'<<AK_WWISESDK_VERSION_MINOR<<'.'<<AK_WWISESDK_VERSION_SUBMINOR<<'.'<<AK_WWISESDK_VERSION_BUILD<<"; fresh ended impact, bounds and unchanged PCM\n";
}
