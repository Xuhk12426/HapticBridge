// Compile against the real Windows-compatible XAudio2 binding. Execution
// requires a native Windows environment; the platform-neutral PCM fixture
// independently executes the actual conversion and cursor behavior on Linux.
#include "../../integrations/authorized-native/XAudio2.hpp"
#include <cassert>
int main(){
    std::array<unsigned char,64> pcm{};
    XAUDIO2_BUFFER buffer{};buffer.AudioBytes=unsigned(pcm.size());buffer.pAudioData=pcm.data();
    WAVEFORMATEXTENSIBLE ext{};
    ext.Format.wFormatTag=WAVE_FORMAT_EXTENSIBLE;ext.Format.nChannels=1;
    ext.Format.nSamplesPerSec=48000;ext.Format.wBitsPerSample=32;
    ext.Format.nBlockAlign=4;ext.Format.nAvgBytesPerSec=192000;
    ext.Format.cbSize=sizeof(WAVEFORMATEXTENSIBLE)-sizeof(WAVEFORMATEX);
    ext.Samples.wValidBitsPerSample=20;
    ext.SubFormat={WAVE_FORMAT_PCM,0,0x0010,{0x80,0,0,0xaa,0,0x38,0x9b,0x71}};
    assert(!hb::xAudioPcmView(buffer,ext.Format)); // extended storage not proved
    auto v=hb::xAudioPcmView(buffer,ext.Format,sizeof(ext));
    assert(v&&v->integer32&&v->validBits==20);
    ext.Samples.wValidBitsPerSample=33;assert(!hb::xAudioPcmView(buffer,ext.Format,sizeof(ext)));
    ext.Samples.wValidBitsPerSample=32;ext.SubFormat.Data1=WAVE_FORMAT_IEEE_FLOAT;
    v=hb::xAudioPcmView(buffer,ext.Format,sizeof(ext));assert(v&&!v->integer32);
    ext.SubFormat.Data4[7]^=1;assert(!hb::xAudioPcmView(buffer,ext.Format,sizeof(ext)));
    WAVEFORMATEX ordinary{};ordinary.wFormatTag=WAVE_FORMAT_PCM;ordinary.nChannels=1;
    ordinary.nSamplesPerSec=48000;ordinary.nBlockAlign=3;ordinary.wBitsPerSample=24;
    buffer.AudioBytes=48;v=hb::xAudioPcmView(buffer,ordinary);assert(v&&v->width==3);
}
