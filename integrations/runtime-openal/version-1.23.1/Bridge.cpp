#include "Bridge.hpp"
#include "RuntimeOpenALFeed.hpp"
#include <limits>

namespace hb123 {
namespace current_runtime=hb::runtime_openal;
bool enabled() noexcept {return current_runtime::active.load(std::memory_order_acquire)!=nullptr;}
void initialize() noexcept {current_runtime::initialize();}
void closeDevice(const void* device) noexcept {current_runtime::deviceClosed(device);}
std::uint64_t instance() noexcept {return enabled()?current_runtime::allocateInstance():0;}
std::uint64_t fingerprint(const void* data,std::size_t bytes,unsigned rate,unsigned channels,
    unsigned frames,unsigned format,unsigned bytesPerSample) noexcept {
    // Only immutable owned interleaved PCM (u8/s16/f32); never claim the
    // SampleVariant fingerprint from 1.25.2 or an authored source identity.
    if(!data||!frames||rate<8000||rate>192000||channels<1||channels>2||
       (format==0?bytesPerSample!=1:format==1?bytesPerSample!=2:format==2?bytesPerSample!=4:true))
        return 0;
    if(frames>std::numeric_limits<std::size_t>::max()/channels/bytesPerSample||
       bytes!=std::size_t{frames}*channels*bytesPerSample)return 0;
    std::uint64_t hash=14695981039346656037ull;
    auto add=[&](unsigned char x){hash^=x;hash*=1099511628211ull;};
    auto num=[&](std::uint64_t x){for(unsigned i=0;i<8;++i){add(x&255);x>>=8;}};
    for(const unsigned char x: "HB-ALSOFT-1.23.1-owned-pcm-v1")add(x);
    num(rate);num(channels);num(frames);num(format);num(bytesPerSample);num(bytes);
    const auto* p=static_cast<const unsigned char*>(data);
    constexpr std::size_t limit=65536;
    if(bytes<=limit){for(std::size_t i=0;i<bytes;++i)add(p[i]);}
    else for(std::size_t i=0;i<limit;++i){
        // Avoid overflowing size_t in i*(bytes-1).
        const auto stride=(bytes-1)/(limit-1), remainder=(bytes-1)%(limit-1);
        add(p[i*stride+i*remainder/(limit-1)]);
    }
    return hash;
}
void* begin(const void* device,void** previous) noexcept {
    *previous=current_runtime::current;
    current_runtime::current=nullptr;
    // Nested callbacks cannot accidentally observe into the outer device.
    if(*previous)return nullptr;
    current_runtime::acquiring.fetch_add(1);
    auto* capture=current_runtime::active.load();
    if(capture&&capture->begin(device)){current_runtime::current=capture;return capture;}
    current_runtime::acquiring.fetch_sub(1);
    return nullptr;
}
void end(void* opaque,void* previous) noexcept {
    if(auto* capture=static_cast<current_runtime::Capture*>(opaque)){
        current_runtime::current=nullptr;
        capture->end();
        current_runtime::acquiring.fetch_sub(1);
    }
    current_runtime::current=static_cast<current_runtime::Capture*>(previous);
}
void reject() noexcept {
    if(auto* capture=current_runtime::current)
        capture->sample(0,0,true,0,false,0,0,0,0,{},{});
}
void observe(std::uint64_t id,std::uint64_t fp,float gain,bool spatial,float x,float y,float z,
    unsigned rate,const float* left,const float* right,std::size_t frames) noexcept {
    if(auto* capture=current_runtime::current)
        capture->sample(id,fp,true,gain,spatial,x,y,z,rate,{left,frames},
            right?std::span<const float>{right,frames}:std::span<const float>{});
}
}
