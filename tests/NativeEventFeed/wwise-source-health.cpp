#include "../../integrations/authorized-native/WwiseSourcePublisher.hpp"
#include <cassert>
#include <fstream>
#include <iostream>
#include <sstream>

static std::string read(const std::filesystem::path& path){
    std::ifstream in(path);std::ostringstream text;text<<in.rdbuf();return text.str();
}
static unsigned heartbeats(const std::string& text){
    unsigned count=0;std::size_t at=0;
    while((at=text.find("HapticBridgeEffectsAlive",at))!=std::string::npos){++count;++at;}
    return count;
}
int main(int argc,char** argv){
    assert(argc==2);
    auto path=std::filesystem::path(argv[1])/"stalled.jsonl";
    AkAudioFormat fmt{};fmt.uSampleRate=48000;fmt.channelConfig.SetStandard(AK_SPEAKER_SETUP_MONO);
    std::array<float,1024> pcm{},zero{};
    for(unsigned i=0;i<pcm.size();i++)pcm[i]=.2f*std::sin(6.283185307179586*220*i/48000);
    AkAudioBuffer a,z;a.AttachContiguousDeinterleavedData(pcm.data(),1024,1024,fmt.channelConfig);
    z.AttachContiguousDeinterleavedData(zero.data(),1024,1024,fmt.channelConfig);
    a.eState=z.eState=AK_DataReady;
    auto resolver=[](hb::WwiseVoiceIdentity)->std::optional<hb::WwiseSourceContext>{
        hb::WwiseSourceContext c;c.category=hb::Category::Impact;c.effectiveGain=1;c.confidence=1;return c;
    };
    {
        auto registry=std::make_unique<hb::WwiseVoiceTapRegistry>();
        hb::WwiseSourcePublisher p(*registry,path);
        auto lease=registry->attachVoice(1,2,3,true);
        assert(registry->offer(lease,&a,48000));p.poll(resolver);
        assert(p.published()==1);
        // Producer is stalled and never delivered Term. The owner worker
        // still calls poll but has no fresh source/engine health evidence.
        // Even a current engine-wide update does not excuse an active
        // isolated voice whose callback has stalled.
        std::this_thread::sleep_for(std::chrono::milliseconds(230));p.poll(resolver,true);
        std::this_thread::sleep_for(std::chrono::milliseconds(230));p.poll(resolver);
        assert(p.stalled()==1);
        p.close();
    }
    auto trace=read(path);
    assert(heartbeats(trace)==1); // Old publisher falsely renewed forever.
    assert(trace.find("\"Phase\":\"Stop\"")!=std::string::npos);
    auto quiet=std::filesystem::path(argv[1])/"quiet.jsonl";
    {
        auto registry=std::make_unique<hb::WwiseVoiceTapRegistry>();
        hb::WwiseSourcePublisher p(*registry,quiet);
        auto lease=registry->attachVoice(1,2,3,true);
        assert(registry->offer(lease,&z,48000));p.poll(resolver,true);
        assert(p.published()==0); // Even explicitly healthy zero is not first evidence.
        assert(registry->offer(lease,&a,48000));p.poll(resolver,true);
        assert(p.published()==1);
        registry->end(lease);p.poll(resolver,true);
        std::this_thread::sleep_for(std::chrono::milliseconds(230));p.poll(resolver,true);
        assert(p.stalled()==0);
        p.close();
    }
    assert(heartbeats(read(quiet))==2);
    std::cout<<"PASS Wwise stalled source stops renewing measured ownership; verified healthy idle remains owned only after genuine spectrum\n";
}
