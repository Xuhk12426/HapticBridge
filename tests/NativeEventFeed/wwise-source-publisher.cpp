#include "../../integrations/authorized-native/WwiseSourcePublisher.hpp"
#include <cassert>
#include <iostream>
#include <fstream>
#include <thread>
int main(int argc,char** argv){
    assert(argc==2);
    hb::WwiseVoiceTapRegistry registry;
    hb::WwiseSourcePublisher publisher(registry,argv[1]);
    auto physical=registry.attachVoice(99,10,51,true);
    auto unknown=registry.attachVoice(99,11,52,true);
    auto invalid=registry.attachVoice(100,12,53,true);
    assert(physical.serial&&unknown.serial&&invalid.serial&&physical.serial!=unknown.serial);
    AkAudioFormat fmt{};fmt.uSampleRate=48000;fmt.channelConfig.SetStandard(AK_SPEAKER_SETUP_MONO);
    std::array<float,1024> high{},bass{},silent{};
    for(unsigned i=0;i<1024;i++){high[i]=.2f*std::sin(6.283185307179586*9000*i/48000);bass[i]=.2f*std::sin(6.283185307179586*220*i/48000);}
    AkAudioBuffer a,b,z;a.AttachContiguousDeinterleavedData(high.data(),1024,1024,fmt.channelConfig);b.AttachContiguousDeinterleavedData(bass.data(),1024,1024,fmt.channelConfig);z.AttachContiguousDeinterleavedData(silent.data(),1024,1024,fmt.channelConfig);
    a.eState=b.eState=z.eState=AK_DataReady;
    double gain=1;
    auto context=[&](hb::WwiseVoiceIdentity key)->std::optional<hb::WwiseSourceContext>{
        hb::WwiseSourceContext c;
        if(key.node==53)return c; // effective gain deliberately absent
        c.category=key.node==51?hb::Category::Impact:hb::Category::Unknown;
        c.discovery=hb::Discovery{key.node==51?"known physical":"opaque source","effects","",true};
        c.effectiveGain=key.node==51?gain:.5;c.confidence=1;
        c.spatial=hb::Spatial{{key.node==51?-1.:1.,0,0},{0,0,0},{1,0,0}};
        return c;
    };
    // No plugin data, no runtime heartbeat.
    publisher.poll(context);
    assert(publisher.published()==0);
    assert(registry.offer(invalid,&a,48000));publisher.poll(context);assert(publisher.published()==0&&publisher.rejected()==1);
    auto unchanged=high;
    assert(registry.offer(physical,&a,48000)&&registry.offer(unknown,&b,48000));publisher.poll(context);
    assert(high==unchanged&&publisher.published()==2);
    gain=.5;std::this_thread::sleep_for(std::chrono::milliseconds(15));
    assert(registry.offer(physical,&a,48000));publisher.poll(context);assert(publisher.published()==3);
    // A genuine zero buffer is a lifecycle update, not stale-data reuse.
    assert(registry.offer(physical,&z,48000));publisher.poll(context);assert(publisher.published()==4);
    registry.end(physical);registry.end(unknown);registry.end(invalid);publisher.poll(context);
    assert(!registry.offer(physical,&a,48000));
    publisher.close();assert(publisher.writerDrops()==0);
    std::ifstream input(argv[1]);std::string line;bool ownership=false,firstSource=false;
    while(std::getline(input,line)){
        if(line=="{\"HapticBridgeEffectsAlive\":1}")ownership=true;
        if(line.find("\"Phase\":")!=std::string::npos){assert(ownership);firstSource=true;break;}
    }
    assert(firstSource);
    std::cout<<"PASS actual SDK-header Wwise per-source publisher, effective gain, opaque discovery, silence and teardown; no live SDK/game claim\n";
}
