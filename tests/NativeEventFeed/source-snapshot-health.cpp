#include "../../integrations/authorized-native/SourceSnapshotPump.hpp"
#include <cassert>
#include <fstream>
#include <iostream>
#include <sstream>
using namespace hb;
static std::string contents(const std::filesystem::path& p){
    std::ifstream f(p);std::ostringstream out;out<<f.rdbuf();return out.str();
}
int main(int argc,char** argv){
    if(argc!=2)return 2;
    auto dir=std::filesystem::path(argv[1]);
    auto metadata=dir/"metadata.jsonl", measured=dir/"measured.jsonl";
    auto snapshot=[](bool pcm,bool silent=false){
        SourceSnapshot s{};s.stamp=std::chrono::steady_clock::now();s.count=1;
        auto& o=s.observations[0];o.instance=1;o.id="fixture";o.category=Category::Impact;o.level=.5;o.confidence=1;o.pan=1;o.hasPan=true;
        if(pcm){o.window.frames=1024;o.window.channels=1;o.window.rate=48000;
            if(!silent)for(unsigned i=0;i<1024;i++)o.window.pcm[i]=float(.2*std::sin(6.283185307179586*220*i/48000));}
        return s;
    };
    {
        SourceSnapshotPump p(metadata,Adapter::OpenAL,"openal.sound.");
        for(unsigned i=0;i<5;i++){assert(p.offer(snapshot(false)));std::this_thread::sleep_for(std::chrono::milliseconds(55));}
        // Gain, name and pan alone are not a live isolated source.
        assert(p.published()==0);assert(p.unmeasured()==5);
    }
    assert(contents(metadata).find("HapticBridgeEffectsAlive")==std::string::npos);
    {
        auto muted=dir/"muted.jsonl";SourceSnapshotPump p(muted,Adapter::OpenAL,"openal.sound.");
        auto s=snapshot(true);s.observations[0].level=0;assert(p.offer(s));std::this_thread::sleep_for(std::chrono::milliseconds(30));
        assert(p.published()==0);assert(contents(muted).find("HapticBridgeEffectsAlive")==std::string::npos);
    }
    {
        auto paired=dir/"paired.jsonl";Writer writer(paired,Adapter::OpenAL,8000000,true);
        Spectrum spectrum{};spectrum[5]=1;
        Packet packet{"paired",1,Phase::Start,Category::Impact,.2,1,1,spectrum,false,{}, {},true,std::chrono::steady_clock::now()-std::chrono::milliseconds(101)};
        assert(!writer.put(packet,true));packet.capturedAt=std::chrono::steady_clock::now();
        assert(writer.put(packet,true));writer.close();auto wire=contents(paired);
        auto marker=wire.find("HapticBridgeEffectsAlive");assert(marker<wire.find("\"Version\"")&&wire.find("HapticBridgeEffectsAlive",marker+1)==std::string::npos);
    }
    {
        SourceSnapshotPump p(measured,Adapter::OpenAL,"openal.sound.");
        assert(p.offer(snapshot(true)));std::this_thread::sleep_for(std::chrono::milliseconds(30));
        assert(p.offer(snapshot(true,true)));std::this_thread::sleep_for(std::chrono::milliseconds(30));
        for(unsigned i=0;i<5;i++){assert(p.offer(snapshot(false)));std::this_thread::sleep_for(std::chrono::milliseconds(55));}
        assert(p.published()==2);assert(p.unmeasured()==5);
    }
    auto data=contents(measured);
    assert(data.find("HapticBridgeEffectsAlive")<data.find("\"Version\""));
    auto first=data.find("HapticBridgeEffectsAlive");
    assert(data.find("HapticBridgeEffectsAlive",first+1)==std::string::npos);
    assert(data.find("\"Phase\":\"Stop\"")!=std::string::npos);
    std::cout<<"PASS actual source snapshot pump rejects metadata-only ownership, measured-first heartbeat, silence and invalid-source teardown\n";
}
