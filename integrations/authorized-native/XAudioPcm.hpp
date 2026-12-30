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
    bool valid()const noexcept{
        if(!data||!bytes||bytes>0x80000000u||(width!=1&&width!=2&&width!=4)||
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
                else{std::memcpy(&v,p,4);if(!std::isfinite(v))return false;v=std::clamp(v,-1.f,1.f);}
                out.pcm[i*channels+ch]=v;
            }
            ++out.frames;
        }
        return out.frames>=16;
    }
};
}
