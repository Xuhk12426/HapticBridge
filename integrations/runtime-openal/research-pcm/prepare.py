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
edit("core/hb-runtime/RuntimeOpenALFeed.hpp",[
    ('#include "SourceSnapshotPump.hpp"', '#include "SourceSnapshotPump.hpp"\n#include "IsolatedPcm.hpp"'),
    ('    SourceSnapshotPump pump_;','    SourceSnapshotPump pump_;\n    std::unique_ptr<hb::research_pcm::Capture> research_;'),
    ('explicit Capture(const char* path):pump_(path,Adapter::OpenAL,"openal.runtime.",false){}','explicit Capture(const char* path):pump_(path,Adapter::OpenAL,"openal.runtime.",false),research_(hb::research_pcm::Capture::openAuthorized()){}'),
    ('snapshot_.stamp=std::chrono::steady_clock::now();return true;','snapshot_.stamp=std::chrono::steady_clock::now();if(research_)research_->begin(snapshot_.stamp);return true;'),
    ('void end() noexcept {++blocks_;','void end() noexcept {if(research_)research_->end();++blocks_;'),
    ('    void sample(std::uint64_t instance,','    void researchSample(hb::research_pcm::BlockMeta meta,std::span<const float> a,std::span<const float> b) noexcept {if(research_)research_->sample(meta,a,b);}\n    void sample(std::uint64_t instance,')
])
edit("core/voice.cpp",[
    ('hbCapture->sample(mHbInstance,mHbFingerprint,mFlags.test(VoiceFlag::IsStatic),mHbDryGain,mHbPanKnown,mHbX,mHbY,mHbZ,device->mSampleRate,left,right);',
     '''hbCapture->sample(mHbInstance,mHbFingerprint,mFlags.test(VoiceFlag::IsStatic),mHbDryGain,mHbPanKnown,mHbX,mHbY,mHbZ,device->mSampleRate,left,right);
        // Explicitly separate static nonlooping source playback only.
        // Device-rate samples already present before mixing; source-native
        // position/fraction and step are separate provenance, not fabricated
        // native-rate recordings. Trim source-boundary padding in capture.
        if(mFlags.test(VoiceFlag::IsStatic) && !mFlags.test(VoiceFlag::IsCallback) && !bufferLoopItem && bufferListItem)
        {
            auto stamp = deviceTime.count() + std::int64_t{outPos}*1000000000ll/device->mSampleRate;
            hbCapture->researchSample({mHbInstance,mHbFingerprint,mFrequency,device->mSampleRate,
                static_cast<unsigned>(realChannels),MixerFracBits,increment,bufferListItem->mSampleLen,
                bufPosInt,stamp,bufPosFrac},left,right);
        }''')
])
r=json.loads((out/"HapticBridgeRuntimeReceipt.json").read_text())
r["adapter"]="RESEARCH ONLY: OpenAL Soft isolated playback PCM, separate opt-in"
r["researchOnly"]=True
r["ownership"]="unchanged partial-only observations; no new playback authority"
r["adapterHeaders"]={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in headers.iterdir()}
(out/"HapticBridgeRuntimeReceipt.json").write_text(json.dumps(r,indent=2)+"\n")
print("Prepared separate research-only tree; no build, installation or capture performed.")
