#!/usr/bin/env python3
"""Prepare a private, exact OpenAL Soft 1.25.2 runtime adapter source tree.
The game binary/source remains untouched. Only explicit authorized game launch
may select the resulting library; no global DLL replacement or process injection.
"""
import argparse, pathlib, subprocess, shutil, hashlib, json
PIN='b2c48f7718ef3fcf67921a8b6534c4914e328970'
p=argparse.ArgumentParser();p.add_argument('--source',type=pathlib.Path,required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
source=a.source.resolve();out=a.output.resolve()
assert not out.exists() and source!=out and source not in out.parents,'Destination must be fresh and outside original source'
assert subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()==PIN,'Unqualified OpenAL Soft runtime revision'
assert not subprocess.check_output(['git','-C',str(source),'status','--porcelain']).strip(),'Original OpenAL checkout must be clean'
out.mkdir(parents=True)
# Copy only the pinned official tracked source; do not modify the original.
archive=subprocess.Popen(['git','-C',str(source),'archive','--format=tar',PIN],stdout=subprocess.PIPE)
assert archive.stdout
subprocess.run(['tar','-xf','-','-C',str(out)],stdin=archive.stdout,check=True);archive.stdout.close();assert archive.wait()==0
here=pathlib.Path(__file__).resolve().parent;headers=out/'core/hb-runtime';headers.mkdir()
for file in [here/'RuntimeOpenALFeed.hpp',here.parent/'authorized-native'/'SourceSnapshotPump.hpp',here.parent/'authorized-native'/'EffectPcm.hpp',here.parent/'authorized-native'/'Feed.hpp']:
 shutil.copyfile(file,headers/file.name)
changes=[]
def edit(path, pairs):
 f=out/path;s=f.read_text()
 for before,after in pairs:
  if s.count(before)!=1:raise SystemExit(f'{path}: pinned source pattern absent/ambiguous: {before[:100]}')
  s=s.replace(before,after,1)
 f.write_text(s);changes.append(path)
edit('core/voice.h',[
 ('    SampleVariant mSamples;','    SampleVariant mSamples;\n    std::uint64_t mHbFingerprint{}; // bounded content evidence; no authored label'),
 ('    /** Current target parameters used for mixing. */','    // Optional private HapticBridge source observation fields.\n    std::uint64_t mHbInstance{}, mHbFingerprint{};\n    float mHbDryGain{}, mHbX{}, mHbY{}, mHbZ{}; bool mHbPanKnown{};\n\n    /** Current target parameters used for mixing. */')])
edit('al/source.cpp',[
 ('#include "core/buffer_storage.h"','#include "core/buffer_storage.h"\n#include "core/hb-runtime/RuntimeOpenALFeed.hpp"'),
 ('                item.mSamples = buffer->mData;','                item.mSamples = buffer->mData;\n                if(hb::runtime_openal::active.load(std::memory_order_relaxed) && !buffer->mCallback && !buffer->mMappedAccess)\n                    item.mHbFingerprint = hb::runtime_openal::fingerprint(buffer->mData,buffer->mSampleRate,buffer->channelsFromFmt(),buffer->mSampleLen);'),
 ('            BufferList->mSamples = buffer->mData;','            BufferList->mSamples = buffer->mData;\n            if(hb::runtime_openal::active.load(std::memory_order_relaxed) && !buffer->mCallback && !buffer->mMappedAccess)\n                BufferList->mHbFingerprint = hb::runtime_openal::fingerprint(buffer->mData,buffer->mSampleRate,buffer->channelsFromFmt(),buffer->mSampleLen);'),
 ('    voice->mSourceID.store(source->mId, std::memory_order_release);','    voice->mHbInstance = hb::runtime_openal::active.load(std::memory_order_relaxed) ? hb::runtime_openal::allocateInstance() : 0;\n    voice->mHbFingerprint = BufferList->mHbFingerprint;\n    voice->mHbDryGain = 0; voice->mHbPanKnown = false; voice->mHbX = voice->mHbY = voice->mHbZ = 0;\n    voice->mSourceID.store(source->mId, std::memory_order_release);')])
edit('alc/alu.cpp',[
 ('#include "core/voice.h"','#include "core/voice.h"\n#include "core/hb-runtime/RuntimeOpenALFeed.hpp"'),
 ('    CalcPanningAndFilters(voice, 0.0f, 0.0f, -1.0f, 0.0f, 0.0f, drygain, wetgain, sendslots,','    voice->mHbDryGain = drygain.Base; voice->mHbPanKnown = false; voice->mHbX = voice->mHbY = voice->mHbZ = 0;\n    CalcPanningAndFilters(voice, 0.0f, 0.0f, -1.0f, 0.0f, 0.0f, drygain, wetgain, sendslots,'),
 ('    CalcPanningAndFilters(voice, tosource[0]*XScale, tosource[1]*YScale, tosource[2]*ZScale,','    voice->mHbDryGain = drygain.Base;\n    voice->mHbPanKnown = voice->mFmtChannels == FmtMono; voice->mHbX = position[0]*XScale; voice->mHbY = position[1]*YScale; voice->mHbZ = position[2]*ZScale;\n    CalcPanningAndFilters(voice, tosource[0]*XScale, tosource[1]*YScale, tosource[2]*ZScale,'),
 ('    auto const curtime = device->getClockTime();\n\n    auto const contexts','    hb::runtime_openal::Block hbBlock(device);\n    auto const curtime = device->getClockTime();\n\n    auto const contexts')])
edit('core/voice.cpp',[
 ('#include "mixer.h"','#include "mixer.h"\n#include "hb-runtime/RuntimeOpenALFeed.hpp"'),
 ('    if(mFlags.test(VoiceFlag::IsAmbisonic))\n    {\n        auto chandata = mChans.begin();','''    // Copy isolated resampled source samples before they enter the shared mix.
    // No alteration of the mixer buffers, no disk/network/FFT on this thread.
    if(auto *hbCapture = hb::runtime_openal::current; hbCapture && vstate == Playing && realChannels <= 2 && !mDecoder && !mFlags.test(VoiceFlag::IsAmbisonic))
    {
        auto left = std::span<const float>{mixingSamples[0]}.first(samplesToMix);
        auto right = realChannels == 2 ? std::span<const float>{mixingSamples[1]}.first(samplesToMix) : std::span<const float>{};
        hbCapture->sample(mHbInstance,mHbFingerprint,mFlags.test(VoiceFlag::IsStatic),mHbDryGain,mHbPanKnown,mHbX,mHbY,mHbZ,device->mSampleRate,left,right);
    }

    if(mFlags.test(VoiceFlag::IsAmbisonic))
    {
        auto chandata = mChans.begin();''')])
edit('alc/alc.cpp',[
 ('#include "core/voice.h"','#include "core/voice.h"\n#include "core/hb-runtime/RuntimeOpenALFeed.hpp"'),
 ('ALC_API auto ALC_APIENTRY alcOpenDevice(const ALCchar *deviceName) noexcept -> ALCdevice*\ntry {\n    InitConfig();','ALC_API auto ALC_APIENTRY alcOpenDevice(const ALCchar *deviceName) noexcept -> ALCdevice*\ntry {\n    InitConfig();\n    hb::runtime_openal::initialize();'),
 ('    -> ALCdevice*\ntry {\n    InitConfig();\n\n    /* Make sure the device name, if specified, is us. */','    -> ALCdevice*\ntry {\n    InitConfig();\n    hb::runtime_openal::initialize();\n\n    /* Make sure the device name, if specified, is us. */'),
 ('    return ALC_TRUE;\n}\nDefineAlcAlias(alcCloseDevice)','    hb::runtime_openal::deviceClosed(dev.get());\n    return ALC_TRUE;\n}\nDefineAlcAlias(alcCloseDevice)')])
receipt={'upstreamRevision':PIN,'adapter':'OpenAL Soft source-level runtime adapter, exact version 1.25.2','modifiedUpstreamFiles':changes,'adapterHeaders':{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in headers.iterdir()},'ownership':'partial-only; no complete-feed heartbeat','gameFilesModified':False}
(out/'HapticBridgeRuntimeReceipt.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt,indent=2))
