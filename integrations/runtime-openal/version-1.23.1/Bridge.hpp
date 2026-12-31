#pragma once
// C++14-compatible interface; the shared observer remains C++20 in its own TU.
#include <cstddef>
#include <cstdint>
namespace hb123 {
bool enabled() noexcept;
void initialize() noexcept;
void closeDevice(const void*) noexcept;
std::uint64_t instance() noexcept;
std::uint64_t fingerprint(const void*,std::size_t,unsigned rate,unsigned channels,
    unsigned frames,unsigned format,unsigned bytesPerSample) noexcept;
void* begin(const void*,void** previous) noexcept;
void end(void* capture,void* previous) noexcept;
struct Block {
    void* previous=nullptr;
    void* capture=nullptr;
    explicit Block(const void* device) noexcept : capture(begin(device,&previous)) {}
    ~Block(){end(capture,previous);}
    Block(const Block&)=delete;
    Block& operator=(const Block&)=delete;
};
void reject() noexcept;
void observe(std::uint64_t instance,std::uint64_t fingerprint,float gain,bool spatial,
    float x,float y,float z,unsigned rate,const float* left,const float* right,std::size_t frames) noexcept;
}
