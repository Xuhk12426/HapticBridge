// Uses actual Audiokinetic public header types; does NOT load a proprietary
// Wwise sound engine or pretend this fixture is real gameplay.
#include "../../integrations/authorized-native/Wwise.hpp"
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
    writer.close();
    std::cout<<"PASS actual SDK header buffer "<<AK_WWISESDK_VERSION_MAJOR<<'.'<<AK_WWISESDK_VERSION_MINOR<<'.'<<AK_WWISESDK_VERSION_SUBMINOR<<'.'<<AK_WWISESDK_VERSION_BUILD<<"; fresh ended impact, bounds and unchanged PCM\n";
}
