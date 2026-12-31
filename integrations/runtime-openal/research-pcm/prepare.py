#!/usr/bin/env python3
"""Separate, Linux-only experimental tree; default OpenAL preparation unchanged."""
import argparse, hashlib, json, pathlib, shutil, subprocess, sys
p=argparse.ArgumentParser()
p.add_argument("--source",type=pathlib.Path,required=True)
p.add_argument("--output",type=pathlib.Path,required=True)
a=p.parse_args()
here=pathlib.Path(__file__).resolve().parent
out=a.output.resolve()
subprocess.run([sys.executable,str(here.parent/"prepare_openal_soft.py"),"--source",str(a.source),"--output",str(out)],check=True)
headers=out/"core/hb-runtime"
shutil.copyfile(here/"IsolatedPcm.hpp",headers/"IsolatedPcm.hpp")
def edit(path,pairs):
    f=out/path;s=f.read_text()
    for before,after in pairs:
        if s.count(before)!=1:raise RuntimeError(f"exact research hook missing or ambiguous: {path}: {before[:80]}")
        s=s.replace(before,after,1)
    f.write_text(s)
edit("core/hb-runtime/SourceSnapshotPump.hpp",[
    ('#include "EffectPcm.hpp"','#include "EffectPcm.hpp"\n#include "IsolatedPcm.hpp"'),
    ('    Writer writer_;','    Writer writer_;\n    hb::research_pcm::Capture* research_{};'),
    ('a.started=true;if(phase==Phase::Start)', 'if(research_)research_->mapAccepted(o.instance,a.local,id,phase==Phase::Start?0:1,level>0,snapshot.stamp);\n                        a.started=true;if(phase==Phase::Start)'),
    ('std::string opaquePrefix,bool advertiseOwnership=true):writer_(log,adapter,8000000,true),opaquePrefix_', 'std::string opaquePrefix,bool advertiseOwnership=true,hb::research_pcm::Capture* research=nullptr):writer_(log,adapter,8000000,true),research_(research),opaquePrefix_'),
    ('    std::uint64_t unmeasured()const{return unmeasured_.load();}', '    std::uint64_t unmeasured()const{return unmeasured_.load();}\n    bool researchSettled()const{return !writer_.failed()&&!writer_.full();}\n    std::uint64_t researchRollovers()const{return writer_.rollovers();}')
])
edit("core/hb-runtime/RuntimeOpenALFeed.hpp",[
    ('#include "SourceSnapshotPump.hpp"', '#include "SourceSnapshotPump.hpp"\n#include "IsolatedPcm.hpp"'),
    ('    SourceSnapshotPump pump_;','    std::unique_ptr<hb::research_pcm::Capture> research_;\n    SourceSnapshotPump pump_;'),
    ('explicit Capture(const char* path):pump_(path,Adapter::OpenAL,"openal.runtime.",false){}','explicit Capture(const char* path):research_(hb::research_pcm::Capture::openAuthorized()),pump_(path,Adapter::OpenAL,"openal.runtime.",false,research_.get()){}'),
    ('        pump_.finish();','        pump_.finish();\n        if(research_)research_->sealOrdinary(pump_.researchSettled(),pump_.dropped(),pump_.published(),pump_.unmeasured(),pump_.researchRollovers(),unsupported_.load(),overflow_.load(),contention_.load());'),
    ('snapshot_.stamp=std::chrono::steady_clock::now();return true;','snapshot_.stamp=std::chrono::steady_clock::now();if(research_)research_->begin(snapshot_.stamp);return true;'),
    ('void end() noexcept {++blocks_;pump_.offer(snapshot_);busy_.clear(std::memory_order_release);}', 'void end() noexcept {++blocks_;auto accepted=pump_.offer(snapshot_);if(research_)research_->end(accepted);busy_.clear(std::memory_order_release);}'),
    ('if(device_==device){snapshot_.count=0;', 'if(device_==device){if(research_)research_->deviceClosed();snapshot_.count=0;'),
    ('    void sample(std::uint64_t instance,','    void researchMutation() noexcept {if(research_)research_->invalidateMutation();}\n    template<class Samples> bool researchAuthorize(std::uint64_t id,const Samples& s,unsigned rate,unsigned channels,unsigned frames) noexcept {return research_&&research_->authorizeSource(id,s,rate,channels,frames); }\n    void researchSample(hb::research_pcm::BlockMeta meta,std::span<const float> a,std::span<const float> b) noexcept {if(research_){meta.steadyNs=std::chrono::duration_cast<std::chrono::nanoseconds>(snapshot_.stamp.time_since_epoch()).count();research_->sample(meta,a,b);}}\n    bool sample(std::uint64_t instance,'),
    ('{++unsupported_;return;}\n        if(snapshot_.count>=snapshot_.observations.size()){++overflow_;return;}',
     '{++unsupported_;return false;}\n        if(snapshot_.count>=snapshot_.observations.size()){++overflow_;return false;}'),
    ('if(!b.empty())o.window.pcm[2*i+1]=b[i];}\n    }','if(!b.empty())o.window.pcm[2*i+1]=b[i];}\n        return true;\n    }')
])
edit("core/voice.h",[
    ('std::uint64_t mHbFingerprint{}; // bounded content evidence; no authored label','std::uint64_t mHbFingerprint{}; // bounded content evidence; no authored label\n    bool mHbResearchApproved{};')
])
# Only the source's static buffer binding is eligible. Check full digest and
# shape in the already existing control-thread source bind, not mixer.
edit("al/source.cpp",[
    ('item.mHbFingerprint = hb::runtime_openal::fingerprint(buffer->mData,buffer->mSampleRate,buffer->channelsFromFmt(),buffer->mSampleLen);',
     '''item.mHbFingerprint = hb::runtime_openal::fingerprint(buffer->mData,buffer->mSampleRate,buffer->channelsFromFmt(),buffer->mSampleLen);
                if(auto* hb=hb::runtime_openal::active.load(std::memory_order_relaxed); hb&&!buffer->mCallback&&!buffer->mMappedAccess)
                {
                    // alBufferDataStatic can reference externally mutable
                    // memory. Require exact OpenAL-owned copied storage.
                    auto actual=std::visit([](auto const& data){return std::as_bytes(data);},buffer->mData);
                    auto owned=std::visit([](auto const& data){return std::as_bytes(std::span{data});},buffer->mDataStorage);
                    if(!actual.empty()&&actual.data()==owned.data()&&actual.size()==owned.size())
                        item.mHbResearchApproved=hb->researchAuthorize(item.mHbFingerprint,buffer->mData,buffer->mSampleRate,buffer->channelsFromFmt(),buffer->mSampleLen);
                }''')
])
# OpenAL Soft permits SubData while referenced, and persistent mapped write.
# Fail the entire research authorization closed before these mutation APIs
# can modify any attached audio. Ordinary update semantics are untouched.
edit("al/buffer.cpp",[
    ('#include "buffer.h"','#include "buffer.h"\n#include "core/hb-runtime/RuntimeOpenALFeed.hpp"'),
    ('    auto bufferbytes = std::visit([](auto &datavec)\n    { return std::as_writable_bytes(datavec); }, albuf->mData);\n    std::ranges::copy(std::views::counted(static_cast<std::byte const*>(data), length),',
     '    if(auto* hb=hb::runtime_openal::active.load(std::memory_order_relaxed))hb->researchMutation();\n    auto bufferbytes = std::visit([](auto &datavec)\n    { return std::as_writable_bytes(datavec); }, albuf->mData);\n    std::ranges::copy(std::views::counted(static_cast<std::byte const*>(data), length),'),
    ('    albuf->mMappedAccess = access;', '    if(access&AL_MAP_WRITE_BIT_SOFT)if(auto* hb=hb::runtime_openal::active.load(std::memory_order_relaxed))hb->researchMutation();\n    albuf->mMappedAccess = access;')
])
edit("core/voice.cpp",[
    ('hbCapture->sample(mHbInstance,mHbFingerprint,mFlags.test(VoiceFlag::IsStatic),mHbDryGain,mHbPanKnown,mHbX,mHbY,mHbZ,device->mSampleRate,left,right);',
     '''auto hbAccepted = hbCapture->sample(mHbInstance,mHbFingerprint,mFlags.test(VoiceFlag::IsStatic),mHbDryGain,mHbPanKnown,mHbX,mHbY,mHbZ,device->mSampleRate,left,right);
        // Exact approved static nonlooping source, accepted by ordinary
        // observation snapshot. Recheck the actual original loop flag.
        if(hbAccepted && mFlags.test(VoiceFlag::IsStatic) && !mFlags.test(VoiceFlag::IsCallback) &&
            !mLoopBuffer.load(std::memory_order_relaxed) && bufferListItem && bufferListItem->mHbResearchApproved)
        {
            auto stamp = deviceTime.count() + std::int64_t{outPos}*1000000000ll/device->mSampleRate;
            hbCapture->researchSample({mHbInstance,mHbFingerprint,mFrequency,device->mSampleRate,
                static_cast<unsigned>(realChannels),MixerFracBits,increment,bufferListItem->mSampleLen,
                bufPosInt,stamp,0,bufPosFrac,true},left,right);
        }''')
])
# Research-only dependency for full byte SHA-256 matching on control path.
with (out/"CMakeLists.txt").open("a") as f:
    f.write("\n# HapticBridge research-only full source digest\nfind_package(OpenSSL REQUIRED COMPONENTS Crypto)\ntarget_link_libraries(${IMPL_TARGET} PRIVATE OpenSSL::Crypto)\n")
r=json.loads((out/"HapticBridgeRuntimeReceipt.json").read_text())
r["adapter"]="RESEARCH ONLY: OpenAL Soft isolated playback PCM, separate opt-in"
r["researchOnly"]=True
r["modifiedUpstreamFiles"] += ["al/buffer.cpp","CMakeLists.txt"]
r["ownership"]="unchanged partial-only observations; no new playback authority"
r["adapterHeaders"]={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in headers.iterdir()}
(out/"HapticBridgeRuntimeReceipt.json").write_text(json.dumps(r,indent=2)+"\n")
print("Prepared separate research-only tree; no build, installation or capture performed.")
