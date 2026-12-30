#include "../../integrations/authorized-native/XAudioPcm.hpp"
#include <cassert>
#include <iostream>
int main(){
    std::array<short,1024> pcm{};for(unsigned i=0;i<pcm.size();i++)pcm[i]=short(i);
    hb::XAudioPcmView v{reinterpret_cast<const unsigned char*>(pcm.data()),sizeof(pcm),2,1,48000,100,400,80,120,2};
    assert(v.valid()); unsigned x=0;
    assert(v.frameAt(0,x)&&x==100);assert(v.frameAt(99,x)&&x==199);
    assert(v.frameAt(100,x)&&x==80);assert(v.frameAt(219,x)&&x==199);
    assert(v.frameAt(220,x)&&x==80);assert(v.frameAt(339,x)&&x==199);
    assert(v.frameAt(340,x)&&x==200);assert(v.frameAt(639,x)&&x==499);assert(!v.frameAt(640,x));
    hb::EffectWindow window;assert(v.snapshot(95,window));assert(window.pcm[0]==195.f/32768&&window.pcm[5]==80.f/32768);
    v.loopCount=255;assert(v.frameAt(1000000000ULL,x)&&x>=80&&x<200);
    v.loopCount=0;assert(!v.valid());v.loopBegin=v.loopLength=0;assert(v.valid());
    v.playLength=0;assert(!v.valid());v.playBegin=0;assert(v.valid());assert(v.frameAt(1023,x)&&x==1023&&!v.frameAt(1024,x));
    v.bytes--;assert(!v.valid());v.bytes++;v.rate=0;assert(!v.valid());
    std::cout<<"PASS independent XAudio2 documented PCM play/loop cursor, finite/infinite, malformed bounds; no Windows runtime claim\n";
}
