#include "../../integrations/authorized-native/EffectPcm.hpp"
#include <cassert>
#include <iostream>
int main(int argc,char** argv){if(argc!=2)return 2; hb::EffectMailbox mailbox;
    std::array<float,1024> a{},b{};for(unsigned i=0;i<a.size();i++){a[i]=float(.2*std::sin(6.283185307179586*9000*i/48000));b[i]=-a[i];}
    const float* data[]={a.data(),b.data()};assert(mailbox.offerPlanar(data,a.size(),2,48000));hb::EffectWindow w;
    assert(mailbox.take(w)&&!mailbox.take(w));double rms=0;auto spectrum=hb::analyze(w,rms);assert(spectrum&&rms>.13&&rms<.15&&(*spectrum)[11]>.9);
    double stereoRms=rms;assert(mailbox.offerPlanar(data,a.size(),1,48000));assert(mailbox.take(w));double monoRms=0;assert(hb::analyze(w,monoRms));assert(std::abs(monoRms-stereoRms)<1e-6);
    for(unsigned k=0;k<4;k++){assert(mailbox.offerPlanar(data,a.size(),2,48000));}
    assert(!mailbox.offerPlanar(data,a.size(),2,48000)&&mailbox.dropped()==1);assert(mailbox.take(w));
    assert(mailbox.offerPlanar(data,a.size(),2,48000));std::this_thread::sleep_for(std::chrono::milliseconds(110));assert(!mailbox.take(w));
    hb::Writer writer(std::filesystem::path(argv[1])/"WwiseSpectrum.jsonl",hb::Adapter::Wwise);hb::Voice voice(writer,"fixture.effect",hb::Category::Impact);
    assert(voice.tick(rms,1,hb::Spatial{{2,0,0},{0,0,0},{1,0,0}},spectrum));voice.end();writer.close();
    std::cout<<"PASS SDK-neutral per-effect PCM tap: phase-independent power, bounds, stale expiry, Wwise-labelled spectral wire\n";
}
