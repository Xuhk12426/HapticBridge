#pragma once
// Bounded, game-owned source PCM observations; only developer-authorized isolated source queues
// should call this; discovery need not provide a prior semantic class. No data taken from the master mix or persisted as audio.
#include "Feed.hpp"
#include <complex>
#include <cstring>
namespace hb {
struct EffectWindow {
    static constexpr unsigned framesMax=1024;
    std::array<float,framesMax*2> pcm{};
    unsigned frames{},channels{},rate{};
    std::chrono::steady_clock::time_point captureStamp{};
};
// Mirror the exact buffer order of a developer-owned streaming OpenAL source.
// Cursor is AL_SAMPLE_OFFSET in the current queue in sample frames. The game
// must notify this helper on every enqueue/unqueue/reset of selected effects.
class EffectPcmQueue {
    struct Buffer {unsigned id{},frames{},channels{},width{},rate{};std::array<unsigned char,8192> bytes{};};
    std::array<Buffer,4> buffers_{}; unsigned head_{},count_{};
public:
    void clear() noexcept {head_=count_=0;}
    bool push(unsigned id,const unsigned char* bytes,unsigned n,unsigned width,unsigned channels,unsigned rate) noexcept {
        if(!id||!bytes||!n||n>8192||count_>=4||(width!=1&&width!=2&&width!=4)||(channels!=1&&channels!=2)||rate<8000||rate>192000||n%(width*channels)){clear();return false;}
        auto& b=buffers_[(head_+count_)%4];b.id=id;b.width=width;b.channels=channels;b.rate=rate;b.frames=n/(width*channels);std::memcpy(b.bytes.data(),bytes,n);++count_;return true;
    }
    void pop(unsigned id) noexcept {if(!count_||buffers_[head_].id!=id){clear();return;}head_=(head_+1)%4;--count_;}
    bool read(unsigned cursor,EffectWindow& out) const noexcept {
        out.frames=0;out.rate=out.channels=0;
        // Start at the cursor, not at the last buffer queued (which may play
        // many blocks later). Capture at most the current 1024 source frames.
        for(unsigned j=0;j<count_&&out.frames<EffectWindow::framesMax;j++){
            const auto& b=buffers_[(head_+j)%4];if(cursor>=b.frames){cursor-=b.frames;continue;}
            if(!out.frames){out.rate=b.rate;out.channels=b.channels;}
            if(b.channels!=out.channels||b.rate!=out.rate)break;
            for(unsigned i=cursor;i<b.frames&&out.frames<EffectWindow::framesMax;i++,out.frames++)for(unsigned ch=0;ch<b.channels;ch++){
                auto p=b.bytes.data()+(i*b.channels+ch)*b.width;float v=0;
                if(b.width==1)v=(int(*p)-128)/128.f;
                else if(b.width==2){std::int16_t x;std::memcpy(&x,p,2);v=x/32768.f;}
                else {std::memcpy(&v,p,4);if(!std::isfinite(v))v=0;v=std::clamp(v,-1.f,1.f);}
                out.pcm[out.frames*out.channels+ch]=v;
            }
            cursor=0;
        }
        return out.frames>=16;
    }
};
// Single effect's audio-thread-to-owner mailbox. One producer (the actual
// per-instance DSP) and one consumer (game update thread). Fixed capacity;
// dropped snapshots are observable. No SDK calls, allocation or disk on mixer.
class EffectMailbox {
    struct Entry {
        EffectWindow window, peak;
        bool hasPeak{};
        std::chrono::steady_clock::time_point stamp;
    };
    std::array<Entry,4> data_{};std::atomic<unsigned> read_{0},write_{0},dropped_{0};
    // Only oversized callbacks need this bounded rolling measurement. The
    // ordinary <=1024-frame mixer path remains the original single copy.
    // Maximize actual finite-window power, not peak stretching or gain.
    template<class Sample>
    static unsigned strongestStart(unsigned frames,unsigned channels,Sample sample) noexcept {
        constexpr unsigned n=EffectWindow::framesMax;
        if(frames<=n)return 0;
        double power=0,best=-1;unsigned invalid=0,chosen=frames-n;
        auto change=[&](unsigned frame,int sign) {
            for(unsigned ch=0;ch<channels;ch++) {
                double x=sample(frame,ch);
                if(std::isfinite(x))power+=sign*x*x;
                else if(sign>0)++invalid;
                else --invalid;
            }
        };
        for(unsigned i=0;i<n;i++)change(i,1);
        if(!invalid){best=power;chosen=0;}
        for(unsigned i=n;i<frames;i++){
            change(i-n,-1);change(i,1);
            if(!invalid&&power>=best){best=power;chosen=i+1-n;}
        }
        return chosen;
    }
    template<class Sample>
    static void copyWindow(EffectWindow& destination,unsigned start,unsigned frames,unsigned channels,unsigned rate,Sample sample) noexcept {
        destination.frames=frames;destination.channels=channels;destination.rate=rate;
        for(unsigned i=0;i<frames;i++)for(unsigned ch=0;ch<channels;ch++)
            destination.pcm[i*channels+ch]=sample(start+i,ch);
    }
public:
    bool offerPlanar(const float* const* channels,unsigned frames,unsigned nChannels,unsigned rate) noexcept {
        if(!channels||frames<16||frames>65536||nChannels<1||nChannels>2||rate<4000||rate>384000)return false;
        for(unsigned ch=0;ch<nChannels;ch++)if(!channels[ch])return false;
        unsigned w=write_.load(std::memory_order_relaxed);if(w-read_.load(std::memory_order_acquire)>=4){++dropped_;return false;}
        auto& e=data_[w%4];auto sample=[&](unsigned i,unsigned ch){return channels[ch][i];};
        unsigned count=std::min(frames,EffectWindow::framesMax),latest=frames-count;
        copyWindow(e.window,latest,count,nChannels,rate,sample);
        e.hasPeak=false;
        if(latest){
            unsigned strongest=strongestStart(frames,nChannels,sample);
            if(strongest!=latest){copyWindow(e.peak,strongest,count,nChannels,rate,sample);e.hasPeak=true;}
        }
        e.stamp=std::chrono::steady_clock::now();write_.store(w+1,std::memory_order_release);return true;
    }
    bool offerInterleaved(const float* data,unsigned frames,unsigned nChannels,unsigned rate) noexcept {
        if(!data||frames<16||frames>65536||nChannels<1||nChannels>2||rate<4000||rate>384000)return false;
        unsigned w=write_.load(std::memory_order_relaxed);
        if(w-read_.load(std::memory_order_acquire)>=4){++dropped_;return false;}
        auto& e=data_[w%4];auto& x=e.window;x.rate=rate;x.channels=nChannels;x.frames=std::min(frames,EffectWindow::framesMax);
        unsigned latest=frames-x.frames;
        std::memcpy(x.pcm.data(),data+std::size_t(latest)*nChannels,std::size_t(x.frames)*nChannels*sizeof(float));
        e.hasPeak=false;
        if(latest){
            auto sample=[&](unsigned i,unsigned ch){return data[std::size_t(i)*nChannels+ch];};
            unsigned strongest=strongestStart(frames,nChannels,sample);
            if(strongest!=latest){auto& peak=e.peak;peak.frames=x.frames;peak.channels=nChannels;peak.rate=rate;
                std::memcpy(peak.pcm.data(),data+std::size_t(strongest)*nChannels,std::size_t(x.frames)*nChannels*sizeof(float));e.hasPeak=true;}
        }
        e.stamp=std::chrono::steady_clock::now();write_.store(w+1,std::memory_order_release);return true;
    }
    bool take(EffectWindow& out, bool retainTransient=false) noexcept {
        unsigned r=read_.load(std::memory_order_relaxed),w=write_.load(std::memory_order_acquire);
        if(r==w)return false;
        // Continuous effects consume the newest snapshot. A physical impact
        // may finish before the next owner-thread poll; preserve the strongest
        // still-fresh measured window, including earlier frames of a long
        // callback. Never invent a level or a physical event.
        auto now=std::chrono::steady_clock::now();
        const EffectWindow* chosen=nullptr;std::chrono::steady_clock::time_point selectedStamp{};double strongest=-1;
        if(retainTransient){
            auto consider=[&](const EffectWindow& window,std::chrono::steady_clock::time_point stamp){
                double power=0;bool valid=true;unsigned n=window.frames*window.channels;
                for(unsigned j=0;j<n;j++){double x=window.pcm[j];if(!std::isfinite(x)){valid=false;break;}power+=x*x;}
                if(valid&&n&&power/n>=strongest){strongest=power/n;chosen=&window;selectedStamp=stamp;}
            };
            for(unsigned i=r;i!=w;i++){
                const auto& e=data_[i%4];if(now-e.stamp>std::chrono::milliseconds(100))continue;
                if(e.hasPeak)consider(e.peak,e.stamp);
                consider(e.window,e.stamp);
            }
        }else{
            const auto& e=data_[(w-1)%4];if(now-e.stamp<=std::chrono::milliseconds(100)){chosen=&e.window;selectedStamp=e.stamp;}
        }
        if(chosen){out=*chosen;out.captureStamp=selectedStamp;}
        read_.store(w,std::memory_order_release);return chosen!=nullptr;
    }
    unsigned dropped()const noexcept{return dropped_.load();}
};

// An unavailable, invalid or out-of-analysis-spectrum window is not
// measured silence. Only a real bounded PCM window containing zeros is.
inline bool measuredSilence(const EffectWindow& w)noexcept{
    if(w.frames<16||w.frames>EffectWindow::framesMax||w.channels<1||w.channels>2||w.rate<4000||w.rate>384000)return false;
    return std::all_of(w.pcm.begin(),w.pcm.begin()+std::size_t(w.frames)*w.channels,[](float x){return x==0;});
}

// Worker-side FFT. No FFT, JSON, file operations or waiting in mixer callback.
// Windowing and zero padding do not manufacture spectrum above source Nyquist.
inline std::optional<Spectrum> analyze(const EffectWindow& w,double& rms) noexcept {
    rms=0;if(w.frames<16||w.frames>EffectWindow::framesMax||w.channels<1||w.channels>2||w.rate<4000||w.rate>384000)return {};
    constexpr unsigned n=EffectWindow::framesMax;
    constexpr double tau=6.2831853071795864769;
    constexpr std::array<double,14> centers{32,70,145,220,340,540,820,1300,2100,3400,5500,9000,14500,19000};
    Spectrum bands{};double sum=0,power=0;
    for(unsigned ch=0;ch<w.channels;ch++){
        std::array<std::complex<double>,n> a{};
        const double first=w.pcm[ch];double channelSum=0;bool varying=false;
        for(unsigned i=0;i<w.frames;i++){double x=w.pcm[i*w.channels+ch];if(!std::isfinite(x))return {};
            varying|=x!=first;channelSum+=x*x;a[i]=x*(.5-.5*std::cos(tau*i/(w.frames-1)));}
        // A truly constant channel has no AC acoustic energy. Hann-window
        // leakage from DC must not create an invented low-band effect.
        // Do not apply a general mean removal to short nonconstant windows:
        // that would erase genuine sub-cycle low-frequency source detail.
        if(!varying)continue;
        sum+=channelSum;
        for(unsigned i=1,j=0;i<n;i++){unsigned bit=n>>1;for(;j&bit;bit>>=1)j^=bit;j^=bit;if(i<j)std::swap(a[i],a[j]);}
        for(unsigned len=2;len<=n;len*=2){auto step=std::polar(1.0,-tau/len);for(unsigned i=0;i<n;i+=len){std::complex<double> ph=1;for(unsigned k=0;k<len/2;k++){auto u=a[i+k],v=a[i+k+len/2]*ph;a[i+k]=u+v;a[i+k+len/2]=u-v;ph*=step;}}}
        for(unsigned i=1;i<n/2;i++){double hz=double(i)*w.rate/n;if(hz>20000)break;unsigned k=0;while(k+1<centers.size()&&hz>=std::sqrt(centers[k]*centers[k+1]))k++;double p=std::norm(a[i]);bands[k]+=p;power+=p;}
    }
    // This is pre-spatial source PCM: duplicating a mono signal into two
    // channels must not artificially amplify the measured source level.
    rms=std::min(1.0,std::sqrt(sum/(w.frames*w.channels)));if(power<=1e-14)return {};
    for(double& p:bands)p=std::round(p/power*1e7)/1e7;
    return validSpectrum(bands)?std::optional<Spectrum>{bands}:std::nullopt;
}
}
