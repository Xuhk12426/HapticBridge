#include "../../integrations/authorized-native/EffectPcm.hpp"
#include <AL/al.h>
#include <AL/alc.h>
#include <AL/alext.h>
#include <cassert>
#include <iostream>
int main(){
    auto open=(LPALCLOOPBACKOPENDEVICESOFT)alcGetProcAddress(nullptr,"alcLoopbackOpenDeviceSOFT");assert(open);
    auto d=open(nullptr);assert(d);auto render=(LPALCRENDERSAMPLESSOFT)alcGetProcAddress(d,"alcRenderSamplesSOFT");assert(render);
    ALCint attrs[]={ALC_FORMAT_CHANNELS_SOFT,ALC_STEREO_SOFT,ALC_FORMAT_TYPE_SOFT,ALC_SHORT_SOFT,ALC_FREQUENCY,48000,0};
    auto c=alcCreateContext(d,attrs);assert(c&&alcMakeContextCurrent(c));std::cout<<"OpenAL runtime: "<<alGetString(AL_VERSION)<<'\n';
    ALuint source,b[2];alGenSources(1,&source);alGenBuffers(2,b);
    std::array<short,2048> low{},high{};for(unsigned i=0;i<low.size();i++){low[i]=short(8000*std::sin(6.283185307179586*220*i/48000));high[i]=short(8000*std::sin(6.283185307179586*9000*i/48000));}
    hb::EffectPcmQueue q;for(unsigned i=0;i<2;i++){auto& v=i?high:low;alBufferData(b[i],AL_FORMAT_MONO16,v.data(),v.size()*2,48000);alSourceQueueBuffers(source,1,&b[i]);assert(q.push(b[i],reinterpret_cast<unsigned char*>(v.data()),v.size()*2,2,1,48000));}
    alSourcePlay(source);std::array<short,2400*2> pcm{};render(d,pcm.data(),512);
    auto measure=[&](int expected){ALint offset=-1;alGetSourcei(source,AL_SAMPLE_OFFSET,&offset);assert(offset>=0);hb::EffectWindow window;assert(q.read(unsigned(offset),window));double rms=0;auto spectrum=hb::analyze(window,rms);assert(spectrum&&hb::validSpectrum(*spectrum));auto max=std::max_element(spectrum->begin(),spectrum->end());assert(max-spectrum->begin()==expected);assert(rms>.16&&rms<.19);std::cout<<"cursor="<<offset<<" band="<<expected<<" rms="<<rms<<'\n';};
    measure(3);render(d,pcm.data(),2000);measure(11);ALint processed=0;alGetSourcei(source,AL_BUFFERS_PROCESSED,&processed);assert(processed==1);ALuint removed;alSourceUnqueueBuffers(source,1,&removed);q.pop(removed);assert(removed==b[0]);measure(11);
    alSourceStop(source);alSourcei(source,AL_BUFFER,0);q.clear();hb::EffectWindow empty;assert(!q.read(0,empty));alDeleteSources(1,&source);alDeleteBuffers(2,b);alcMakeContextCurrent(nullptr);alcDestroyContext(c);alcCloseDevice(d);
    std::cout<<"PASS actual OpenAL streaming cursor, queued-frame mapping, band/RMS, unqueue and clear\n";
}
