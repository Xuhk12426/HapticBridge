// Controlled nonmusical numeric waveform, real OpenAL loopback voice path.
// No stock game content or externally sourced audio.
#include <AL/al.h>
#include <AL/alc.h>
#include <AL/alext.h>
#include "alc/inprogext.h" // exact old-version experimental mapping declarations
#include <array>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <thread>
#include <vector>
int main(int argc,char** argv){
 if(argc!=2 && (argc!=3 || (std::strcmp(argv[2],"mutate")!=0 && std::strcmp(argv[2],"mapped-write")!=0)))return 2;
 auto open=(LPALCLOOPBACKOPENDEVICESOFT)alcGetProcAddress(nullptr,"alcLoopbackOpenDeviceSOFT");
 auto render=(LPALCRENDERSAMPLESSOFT)alcGetProcAddress(nullptr,"alcRenderSamplesSOFT");
 if(!open||!render)return 3;
 auto d=open(nullptr);if(!d)return 4;
 const ALCint attrs[]={ALC_FORMAT_CHANNELS_SOFT,ALC_STEREO_SOFT,ALC_FORMAT_TYPE_SOFT,ALC_SHORT_SOFT,ALC_FREQUENCY,48000,0};
 auto c=alcCreateContext(d,attrs);if(!c||!alcMakeContextCurrent(c))return 5;
 std::vector<ALshort> wave(144000),other(144000);
 for(unsigned i=0;i<wave.size();++i){wave[i]=static_cast<ALshort>((int(i%31)-15)*500);other[i]=static_cast<ALshort>((int(i%17)-8)*300);}
 ALuint buffers[2]{},sources[2]{};alGenBuffers(2,buffers);alGenSources(2,sources);
 for(unsigned i=0;i<2;++i){auto& data=i?other:wave;alBufferData(buffers[i],AL_FORMAT_MONO16,data.data(),static_cast<ALsizei>(data.size()*sizeof(ALshort)),48000);
   alSourcei(sources[i],AL_BUFFER,buffers[i]);alSource3f(sources[i],AL_POSITION,i?1.f:-1.f,0,0);alSourcef(sources[i],AL_GAIN,.5f);}
 // A successful write (even identical bytes) revokes the research grant.
 // Use an independently generated nonmusical fixture; ordinary listening unchanged.
 if(argc==3 && std::strcmp(argv[2],"mutate")==0){
   auto write=(PFNALBUFFERSUBDATASOFTPROC)alGetProcAddress("alBufferSubDataSOFT");if(!write)return 11;
   write(buffers[0],AL_FORMAT_MONO16,wave.data(),0,sizeof(ALshort));if(alGetError()!=AL_NO_ERROR)return 12;
 }
 if(argc==3 && std::strcmp(argv[2],"mapped-write")==0){
   // Successful write-map on an UNSELECTED, unplayed buffer must still
   // revoke the whole session. Actual selected source bytes remain unchanged.
   auto storage=(LPALBUFFERSTORAGESOFT)alGetProcAddress("alBufferStorageSOFT");
   auto map=(LPALMAPBUFFERSOFT)alGetProcAddress("alMapBufferSOFT");
   auto unmap=(LPALUNMAPBUFFERSOFT)alGetProcAddress("alUnmapBufferSOFT");
   if(!storage||!map||!unmap)return 13;
   ALuint extra{};alGenBuffers(1,&extra);
   storage(extra,AL_FORMAT_MONO16,other.data(),static_cast<ALsizei>(other.size()*sizeof(ALshort)),48000,
           AL_MAP_WRITE_BIT_SOFT|AL_MAP_PERSISTENT_BIT_SOFT);
   auto ptr=map(extra,0,sizeof(ALshort),AL_MAP_WRITE_BIT_SOFT|AL_MAP_PERSISTENT_BIT_SOFT);
   if(!ptr||alGetError()!=AL_NO_ERROR)return 14;
   std::memcpy(ptr,other.data(),sizeof(ALshort));unmap(extra);alDeleteBuffers(1,&extra);
   if(alGetError()!=AL_NO_ERROR)return 15;
 }
 std::printf("%s\n%s\n%s\n",alGetString(AL_VERSION),alGetString(AL_RENDERER),alGetString(AL_EXTENSIONS));
 alSourcePlayv(2,sources);if(alGetError()!=AL_NO_ERROR)return 6;
 auto out=std::fopen(argv[1],"wb");if(!out)return 7;
 std::array<ALshort,480> stereo{};
 for(unsigned i=0;i<650;++i){render(d,stereo.data(),240);if(std::fwrite(stereo.data(),sizeof(ALshort),stereo.size(),out)!=stereo.size())return 8;
   std::this_thread::sleep_for(std::chrono::milliseconds(5));}
 std::fclose(out);alSourceStopv(2,sources);alDeleteSources(2,sources);alDeleteBuffers(2,buffers);
 if(alGetError()!=AL_NO_ERROR)return 9;alcMakeContextCurrent(nullptr);alcDestroyContext(c);if(!alcCloseDevice(d))return 10;
}
