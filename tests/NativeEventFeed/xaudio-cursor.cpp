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
    // Signed little-endian high-resolution source PCM. XAudio2 explicitly
    // supports 24-bit (including 20 valid bits) and 32-bit integer containers.
    std::array<unsigned char,48> pcm24{};
    for(unsigned i=0;i<16;i++){pcm24[i*3]=0;pcm24[i*3+1]=0;pcm24[i*3+2]=i%2?0xC0:0x40;}
    hb::XAudioPcmView hi24{pcm24.data(),unsigned(pcm24.size()),3,1,48000};
    assert(hi24.valid()&&hi24.snapshot(0,window));
    assert(window.pcm[0]==.5f&&window.pcm[1]==-.5f);
    hi24.validBits=20;assert(hi24.snapshot(0,window)&&window.pcm[0]==.5f);
    pcm24[0]=1;assert(!hi24.snapshot(0,window));pcm24[0]=0;
    hi24.validBits=25;assert(!hi24.valid());
    std::array<unsigned char,64> pcm32{};
    for(unsigned i=0;i<16;i++)pcm32[i*4+3]=i%2?0xC0:0x40;
    hb::XAudioPcmView hi32{pcm32.data(),unsigned(pcm32.size()),4,1,48000,0,0,0,0,0,true,24};
    assert(hi32.valid()&&hi32.snapshot(0,window)&&window.pcm[0]==.5f&&window.pcm[1]==-.5f);
    hi32.validBits=20;assert(hi32.snapshot(0,window)&&window.pcm[0]==.5f);
    pcm32[0]=1;assert(!hi32.snapshot(0,window));pcm32[0]=0;
    std::array<float,16> floating{};floating[0]=.5f;floating[1]=-.5f;
    hb::XAudioPcmView f32{reinterpret_cast<unsigned char*>(floating.data()),sizeof(floating),4,1,48000};
    assert(f32.snapshot(0,window)&&window.pcm[0]==.5f&&window.pcm[1]==-.5f);
    f32.validBits=24;assert(!f32.valid());
    std::cout<<"PASS independent XAudio2 documented PCM play/loop cursor, finite/infinite, malformed bounds; no Windows runtime claim\n";
}
