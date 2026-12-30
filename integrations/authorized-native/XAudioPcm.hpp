#pragma once
// Developer-owned XAudio2 source buffer cursor. Independent of Windows SDK
// so exact play/loop semantics can be regression-tested on other platforms.
// No buffer allocation/copy beyond a bounded snapshot; the owner retains the
// decoded interleaved PCM memory for the full worker read. No master mix.
#include "EffectPcm.hpp"
#include <limits>

namespace hb {
struct XAudioPcmView {
    const unsigned char* data{};
    unsigned bytes{},width{},channels{},rate{};
    unsigned playBegin{},playLength{},loopBegin{},loopLength{},loopCount{};
    // Existing 4-byte views remain float by default. Integer 32-bit and
    // declared valid precision must be supplied explicitly, never guessed.
    bool integer32{};
    unsigned validBits{}; // 0 means the full sample container
    bool formatValid()const noexcept{
        if(width<1||width>4||(integer32&&width!=4))return false;
        unsigned bits=validBits?validBits:width*8;
        if(width==1||width==2)return bits==width*8;
        if(width==3)return bits==20||bits==24;
        if(!integer32)return bits==32;
        return bits==20||bits==24||bits==32;
    }
    bool valid()const noexcept{
        if(!data||!bytes||bytes>0x80000000u||!formatValid()||
           (channels!=1&&channels!=2)||rate<8000||rate>192000||bytes%(width*channels))return false;
        auto frames=bytes/(width*channels);
        if(!playLength&&playBegin)return false;
        auto count=playLength?playLength:frames;
        if(playBegin>=frames||count>frames-playBegin||loopCount>255)return false;
        if(!loopCount)return loopBegin==0&&loopLength==0;
        auto playEnd=playBegin+count;
        if(!loopLength)return loopBegin==0&&playBegin==0&&count==frames;
        return loopBegin<playEnd&&loopLength<=playEnd-loopBegin&&loopBegin+loopLength>playBegin;
    }
    // XAudio2 LoopCount denotes additional repeats; 255 is infinite.
    bool frameAt(std::uint64_t played,unsigned& frame)const noexcept{
        if(!valid())return false;
        auto frames=bytes/(width*channels);
        auto count=playLength?playLength:frames;
        if(!loopCount){if(played>=count)return false;frame=playBegin+unsigned(played);return true;}
        auto loop=loopLength?loopLength:frames;
        auto loopEnd=loopBegin+loop;
        std::uint64_t first=loopEnd-playBegin;
        if(played<first){frame=playBegin+unsigned(played);return true;}
        played-=first;
        auto additional=std::uint64_t(loop)*loopCount;
        if(loopCount==255||played<additional){frame=loopBegin+unsigned(played%loop);return true;}
        played-=additional;
        auto tail=playBegin+count-loopEnd;
        if(played>=tail)return false;
        frame=loopEnd+unsigned(played);return true;
    }
    bool snapshot(std::uint64_t played,EffectWindow& out)const noexcept{
        out.frames=0;out.channels=channels;out.rate=rate;
        if(!valid())return false;
        for(unsigned i=0;i<EffectWindow::framesMax;i++){
            if(played>std::numeric_limits<std::uint64_t>::max()-i)break;
            unsigned frame=0;if(!frameAt(played+i,frame))break;
            for(unsigned ch=0;ch<channels;ch++){
                auto p=data+(std::size_t(frame)*channels+ch)*width;float v;
                if(width==1)v=(int(*p)-128)/128.f;
                else if(width==2){std::int16_t s;std::memcpy(&s,p,2);v=s/32768.f;}
                else if(width==3||integer32){
                    // XAudio PCM is little-endian. WAVEFORMATEXTENSIBLE
                    // puts valid bits in the high portion of the container.
                    std::uint32_t raw=std::uint32_t(p[0])|(std::uint32_t(p[1])<<8)|(std::uint32_t(p[2])<<16);
                    if(width==4)raw|=std::uint32_t(p[3])<<24;
                    unsigned padding=width*8-(validBits?validBits:width*8);
                    if(padding&&(raw&((1u<<padding)-1)))return false;
                    double scale=width==3?8388608.0:2147483648.0;
                    double signedValue=raw>=scale?double(raw)-2*scale:double(raw);
                    v=float(signedValue/scale);
                }else{std::memcpy(&v,p,4);if(!std::isfinite(v))return false;v=std::clamp(v,-1.f,1.f);}
                out.pcm[i*channels+ch]=v;
            }
            ++out.frames;
        }
        return out.frames>=16;
    }
};
}
