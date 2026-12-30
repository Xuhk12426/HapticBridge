#pragma once
// Optional, explicit OpenAL Soft runtime adapter. Linked into a correspondingly
// versioned, user-authorized OpenAL Soft library; no game binaries edited,
// injected remote threads, protected process detection or master-mix recording.
#include "SourceSnapshotPump.hpp"
#include <atomic>
#include <cstdlib>
#include <memory>
#include <mutex>
#include <span>
#include <cstdio>
#include <cstring>
#include <variant>
#include <algorithm>
#include <thread>

namespace hb::runtime_openal {
// Bounded PCM content fingerprint. Identical audio is intentionally one
// identity; not a claim of author's event name. Build fingerprint is separate.
// No bytes leave the process: only spectral power, level and opaque identity.
inline std::uint64_t fingerprint(const auto& samples,unsigned rate,unsigned channels,unsigned frames) noexcept {
    std::uint64_t h=14695981039346656037ull;
    auto add=[&](unsigned char x){h^=x;h*=1099511628211ull;};
    auto num=[&](std::uint64_t value){for(int i=0;i<8;++i){add(value&255);value>>=8;}};
    num(rate);num(channels);num(frames);num(samples.index());
    std::size_t count{};
    std::visit([&](const auto& data){auto bytes=std::as_bytes(data);count=bytes.size();num(count);
        // Fully hash small ordinary effects; bounded representative sampling
        // of unusually long buffers. The identity remains advisory.
        constexpr std::size_t limit=65536;
        if(count<=limit)for(auto x:bytes)add(std::to_integer<unsigned char>(x));
        else for(std::size_t i=0;i<limit;++i)add(std::to_integer<unsigned char>(bytes[i*(count-1)/(limit-1)]));
    },samples);
    return count&&frames?h:0;
}
inline std::atomic<std::uint64_t> next{1};
inline std::uint64_t allocateInstance() noexcept{return next.fetch_add(1,std::memory_order_relaxed);}
class Capture {
    SourceSnapshotPump pump_;
    SourceSnapshot snapshot_{};
    std::atomic_flag busy_=ATOMIC_FLAG_INIT;
    std::atomic<bool> enabled_{true};
    const void* device_{};
    std::atomic<std::uint64_t> contention_{0},unsupported_{0},overflow_{0},blocks_{0};
public:
    // A reusable runtime experiment cannot claim COMPLETE coverage just by
    // seeing one valid effect. Keep ownership unadvertised; the deterministic
    // fallback owns the rest until the exact runtime/game coverage is qualified.
    explicit Capture(const char* path):pump_(path,Adapter::OpenAL,"openal.runtime.",false){}
    ~Capture(){enabled_.store(false,std::memory_order_release);while(busy_.test_and_set(std::memory_order_acquire)) std::this_thread::yield();
        pump_.finish();
        std::fprintf(stderr,"HapticBridge OpenAL runtime: blocks=%llu published=%llu dropped=%llu unsupported=%llu overflow=%llu contention=%llu partial-coverage-only\n",
          (unsigned long long)blocks_.load(),(unsigned long long)pump_.published(),(unsigned long long)pump_.dropped(),(unsigned long long)unsupported_.load(),(unsigned long long)overflow_.load(),(unsigned long long)contention_.load());}
    bool begin(const void* device) noexcept {
        if(!enabled_.load(std::memory_order_acquire))return false;
        if(busy_.test_and_set(std::memory_order_acquire)){++contention_;return false;}
        if(!enabled_.load(std::memory_order_acquire)|| (device_&&device_!=device)){++unsupported_;busy_.clear(std::memory_order_release);return false;}
        device_=device; snapshot_.count=0; snapshot_.stamp=std::chrono::steady_clock::now();return true;
    }
    void end() noexcept {++blocks_;pump_.offer(snapshot_);busy_.clear(std::memory_order_release);}
    // Control path only, called after the device mixer is stopped and joined.
    // Retire the active voice set and allow an explicitly reopened device.
    void deviceClosed(const void* device) noexcept {
        while(busy_.test_and_set(std::memory_order_acquire))std::this_thread::yield();
        if(device_==device){snapshot_.count=0;snapshot_.stamp=std::chrono::steady_clock::now();pump_.offer(snapshot_);device_=nullptr;}
        busy_.clear(std::memory_order_release);
    }
    void sample(std::uint64_t instance,std::uint64_t identity,bool isStatic,float gain,bool spatialKnown,float x,float y,float z,
        unsigned rate,std::span<const float> a,std::span<const float> b) noexcept {
        if(!instance||!identity||!std::isfinite(gain)||gain<0||rate<8000||rate>192000||a.size()<16||(!b.empty()&&b.size()!=a.size())){++unsupported_;return;}
        if(snapshot_.count>=snapshot_.observations.size()){++overflow_;return;}
        auto& o=snapshot_.observations[snapshot_.count++];o={};o.instance=instance;o.category=Category::Unknown;
        // A streaming buffer fingerprint can change with each new chunk;
        // it is not an authored event ID. Such sources remain observed but
        // must not be assumed equivalent across different playback sessions.
        const char* prefix=isStatic?"openal.buffer.":"openal.stream.";
        const auto n=std::strlen(prefix);std::memcpy(o.stableKey.data(),prefix,n);
        constexpr char hex[]="0123456789abcdef";for(unsigned i=0;i<16;++i)o.stableKey[n+i]=hex[(identity>>((15-i)*4))&15];
        const char* hint=isStatic?"OpenAL static buffer PCM fingerprint":"OpenAL streaming PCM fingerprint unresolved";
        std::memcpy(o.sourceHint.data(),hint,std::strlen(hint));
        o.level=std::clamp<double>(gain,0,1);o.confidence=.25;
        if(spatialKnown){o.coordinates=Spatial{{x,y,z},{0,0,0},{1,0,0}};if(auto pan=project(o.coordinates)){o.hasCoordinates=o.hasPan=true;o.pan=*pan;o.confidence=1;}}
        o.window.rate=rate;o.window.channels=b.empty()?1:2;o.window.frames=static_cast<unsigned>(std::min<std::size_t>(a.size(),EffectWindow::framesMax));
        o.window.captureStamp=snapshot_.stamp;
        for(unsigned i=0;i<o.window.frames;++i){o.window.pcm[i*o.window.channels]=a[i];if(!b.empty())o.window.pcm[2*i+1]=b[i];}
    }
};
inline std::atomic<Capture*> active{nullptr};
inline std::atomic<unsigned> acquiring{0};
inline std::once_flag once;
struct Lifetime {
    std::unique_ptr<Capture> owner;
    ~Lifetime(){active.store(nullptr);while(acquiring.load())std::this_thread::yield();owner.reset();}
};
inline Lifetime lifetime;
// Invoked on the control thread at device open, never by an audio callback.
inline void initialize() noexcept {try{std::call_once(once,[]{
    auto path=std::getenv("HB_OPENAL_RUNTIME_FEED");if(!path||!*path)return;
    lifetime.owner=std::make_unique<Capture>(path);active.store(lifetime.owner.get());
});}catch(...){std::fprintf(stderr,"HapticBridge runtime feed initialization failed; ordinary listening unchanged\n");}}
inline void deviceClosed(const void* device) noexcept {acquiring.fetch_add(1);if(auto* x=active.load())x->deviceClosed(device);acquiring.fetch_sub(1);}
inline thread_local Capture* current=nullptr;
struct Block {
    Capture* capture{};
    explicit Block(const void* device) noexcept {acquiring.fetch_add(1);auto* x=active.load();if(x&&x->begin(device)){capture=x;current=x;}else acquiring.fetch_sub(1);}
    ~Block(){if(capture){current=nullptr;capture->end();acquiring.fetch_sub(1);}}
    Block(const Block&)=delete;
};
}
