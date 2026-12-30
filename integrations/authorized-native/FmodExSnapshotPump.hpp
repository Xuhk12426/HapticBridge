#pragma once
// FMOD Ex 4.44.x C API, NOT FMOD Studio's modern ABI.
// Read the actual software-mixer voice waveform (pre-fader) and the
// separately reported audibility and authored lateral pan. No DSP insertion,
// memory patching, mixer modification, or access to mixed listening audio.
#include <fmod.h>
#include "SourceSnapshotPump.hpp"

namespace hb {
class FmodExSnapshotPump {
    struct Track {
        FMOD_CHANNEL* channel{};
        FMOD_SOUND* sound{};
        std::uint64_t instance{};
        const char* authoredId{}; // explicit static label only
        std::uint32_t stableId{};
        Category category{Category::Unknown};
        std::array<char,129> name{};
    };
    FMOD_SYSTEM* system_;
    SourceSnapshotPump pump_;
    std::array<Track,32> tracks_{};
    std::uint64_t next_{};
    unsigned rate_{};
    std::chrono::steady_clock::time_point last_{};
    unsigned misses_{},lostTracks_{};
    SourceSnapshot snapshot_{};

    static bool read(FMOD_CHANNEL* channel, FMOD_SOUND* expected,unsigned rate,SourceObservation& out) noexcept {
        if(!channel||!expected||rate<4000||rate>384000)return false;
        FMOD_BOOL playing=0,paused=0;
        FMOD_SOUND* actual=nullptr;
        if(FMOD_Channel_IsPlaying(channel,&playing)!=FMOD_OK||!playing||
           FMOD_Channel_GetPaused(channel,&paused)!=FMOD_OK||paused||
           FMOD_Channel_GetCurrentSound(channel,&actual)!=FMOD_OK||actual!=expected)return false;
        float audibility=0,pan=0;
        if(FMOD_Channel_GetAudibility(channel,&audibility)!=FMOD_OK||!std::isfinite(audibility)||audibility<0)return false;
        int channels=0;
        if(FMOD_Sound_GetFormat(expected,nullptr,nullptr,&channels,nullptr)!=FMOD_OK||channels<1||channels>2)return false;
        std::array<float,EffectWindow::framesMax> wave{};
        out.window.frames=EffectWindow::framesMax;out.window.channels=static_cast<unsigned>(channels);out.window.rate=rate;
        for(int c=0;c<channels;c++){
            if(FMOD_Channel_GetWaveData(channel,wave.data(),static_cast<int>(wave.size()),c)!=FMOD_OK)return false;
            for(unsigned n=0;n<wave.size();n++)out.window.pcm[n*channels+c]=wave[n];
        }
        out.level=std::clamp<double>(audibility,0,1);out.confidence=.25;
        // FMOD Ex 2D authored pan is not a 3D position. Do not create coordinates.
        if(FMOD_Channel_GetPan(channel,&pan)==FMOD_OK&&std::isfinite(pan)&&pan>=-1&&pan<=1){
            out.pan=pan;out.hasPan=true;out.confidence=1;
        }
        return true;
    }
public:
    FmodExSnapshotPump(FMOD_SYSTEM* system,const std::filesystem::path& path,bool advertiseOwnership=true)
        :system_(system),pump_(path,Adapter::FmodEx,"fmodex.sound.",advertiseOwnership){
        int rate=0;
        if(!system_||FMOD_System_GetSoftwareFormat(system_,&rate,nullptr,nullptr,nullptr,nullptr,nullptr)!=FMOD_OK||rate<4000||rate>384000)
            throw std::invalid_argument("FMOD Ex mixer format unavailable");
        rate_=static_cast<unsigned>(rate);
    }
    FmodExSnapshotPump(const FmodExSnapshotPump&)=delete;
    // Called only after a successful game-owned PlaySound. The handle may
    // be reused, even for the same asset, so assign a new playback instance.
    bool started(FMOD_CHANNEL* channel,FMOD_SOUND* sound,std::uint32_t stableId,const char* authoredId,Category category,const char* sourceName=nullptr) noexcept {
        if(!channel||!sound||!name(category)||(authoredId&&!validId(authoredId)))return false;
        if(category==Category::Music||category==Category::Dialogue||category==Category::Ui){stopped(channel);return true;}
        Track* slot=nullptr;
        for(auto& t:tracks_)if(t.channel==channel){slot=&t;break;}
        if(!slot)for(auto& t:tracks_)if(!t.channel){slot=&t;break;}
        if(!slot){++lostTracks_;return false;}
        *slot=Track{};slot->channel=channel;slot->sound=sound;slot->instance=++next_;slot->authoredId=authoredId;slot->stableId=stableId;slot->category=category;
        if(sourceName){for(unsigned i=0;i<128&&sourceName[i]!=0;i++)slot->name[i]=sourceName[i];}
        return true;
    }
    void stopped(FMOD_CHANNEL* channel) noexcept {for(auto& t:tracks_)if(t.channel==channel)t=Track{};}
    // Called after the ordinary game's FMOD_System_Update. A 10 ms polling
    // cadence uses overlapping 1024 mixer-rate samples; not a claim of
    // sample-exact capture or short-event completeness across all devices.
    void tick() noexcept {
        auto now=std::chrono::steady_clock::now();
        if(now-last_<std::chrono::milliseconds(10))return;
        last_=now;snapshot_.count=0;snapshot_.stamp=now;unsigned active=0;
        for(auto& t:tracks_){
            if(!t.channel)continue;
            FMOD_BOOL playing=0;FMOD_SOUND* current=nullptr;
            if(FMOD_Channel_IsPlaying(t.channel,&playing)!=FMOD_OK||!playing||
               FMOD_Channel_GetCurrentSound(t.channel,&current)!=FMOD_OK||current!=t.sound){t=Track{};continue;}
            FMOD_BOOL paused=0;if(FMOD_Channel_GetPaused(t.channel,&paused)==FMOD_OK&&paused)continue;
            ++active;SourceObservation& o=snapshot_.observations[snapshot_.count];o=SourceObservation{};
            o.instance=t.instance;o.id=t.authoredId;o.category=t.category;o.hasStableId=true;o.stableId=t.stableId;o.sourceName=t.name;
            if(read(t.channel,t.sound,rate_,o))++snapshot_.count;
            else ++misses_;
        }
        // If every active voice is currently unreadable, do not advertise
        // a healthy primary route. The bounded worker/receiver expire and
        // deterministic stereo fallback can take ownership.
        if(active==0||snapshot_.count>0)pump_.offer(snapshot_);
    }
    unsigned misses()const noexcept{return misses_;}
    unsigned lostTracks()const noexcept{return lostTracks_;}
    std::uint64_t dropped()const noexcept{return pump_.dropped();}
    std::uint64_t published()const noexcept{return pump_.published();}
    std::uint64_t unmeasured()const noexcept{return pump_.unmeasured();}
};
}
