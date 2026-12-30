// Independent public OpenAL 1.1 + SOFT loopback fixture. The exact same
// compiled consumer is run against upstream and the runtime adapter.
#include <AL/al.h>
#include <AL/alc.h>
#include <AL/alext.h>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <thread>
#include <chrono>
#include <stdexcept>
#include <cassert>
int main(int argc,char** argv){if(argc!=2)return 2;auto open=(LPALCLOOPBACKOPENDEVICESOFT)alcGetProcAddress(nullptr,"alcLoopbackOpenDeviceSOFT");auto render=(LPALCRENDERSAMPLESSOFT)alcGetProcAddress(nullptr,"alcRenderSamplesSOFT");if(!open||!render)return 3;
 auto d=open(nullptr);if(!d)return 4;const ALCint attrs[]={ALC_FORMAT_CHANNELS_SOFT,ALC_STEREO_SOFT,ALC_FORMAT_TYPE_SOFT,ALC_SHORT_SOFT,ALC_FREQUENCY,48000,0};auto c=alcCreateContext(d,attrs);if(!c||!alcMakeContextCurrent(c))return 5;
 std::array<ALshort,4800> wave{},other{};for(unsigned i=0;i<wave.size();++i){wave[i]=(ALshort)(9000*std::sin(6.283185307179586*173*i/48000.0)*std::exp(-double(i)/4000.0));other[i]=(ALshort)(4000*std::sin(6.283185307179586*3511*i/48000.0));}
 ALuint buffers[2]{},s[3]{};alGenBuffers(2,buffers);alBufferData(buffers[0],AL_FORMAT_MONO16,wave.data(),wave.size()*sizeof(ALshort),48000);alBufferData(buffers[1],AL_FORMAT_MONO16,other.data(),other.size()*sizeof(ALshort),48000);alGenSources(3,s);
 for(unsigned i=0;i<2;++i){alSourcei(s[i],AL_BUFFER,buffers[0]);alSource3f(s[i],AL_POSITION,i==0?-1.f:1.f,0,0);alSourcef(s[i],AL_GAIN,i==0?.5f:.25f);alSourcePlay(s[i]);}
 ALuint q[]={buffers[1],buffers[1]};alSourceQueueBuffers(s[2],2,q);alSource3f(s[2],AL_POSITION,0,0,-1);alSourcef(s[2],AL_GAIN,.3f);alSourcePlay(s[2]);
 if(alGetError()!=AL_NO_ERROR)return 6;auto out=std::fopen(argv[1],"wb");if(!out)return 7;std::array<ALshort,480> stereo{};
 for(int block=0;block<80;++block){if(block==11)alSourcePause(s[1]);if(block==16)alSourcePlay(s[1]);if(block==24)alSourcePlay(s[0]);if(block==32)alSourceStop(s[2]);render(d,stereo.data(),240);if(std::fwrite(stereo.data(),sizeof(ALshort),stereo.size(),out)!=stereo.size())return 8;std::this_thread::sleep_for(std::chrono::milliseconds(5));}
 std::fclose(out);alSourceStopv(3,s);alDeleteSources(3,s);alDeleteBuffers(2,buffers);if(alGetError()!=AL_NO_ERROR)return 9;alcMakeContextCurrent(nullptr);alcDestroyContext(c);if(!alcCloseDevice(d))return 10;
 return 0;}
