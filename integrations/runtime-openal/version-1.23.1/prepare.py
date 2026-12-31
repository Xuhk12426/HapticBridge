#!/usr/bin/env python3
"""Isolated OpenAL Soft 1.23.1 Linux observation-only source preparation."""
import argparse, hashlib, json, pathlib, shutil, subprocess

PIN = "d3875f333fb6abe2f39d82caca329414871ae53b"
p=argparse.ArgumentParser()
p.add_argument("--source",type=pathlib.Path,required=True)
p.add_argument("--output",type=pathlib.Path,required=True)
a=p.parse_args()
source=a.source.resolve(); out=a.output.resolve()
if out.exists() or source==out or source in out.parents:
    raise SystemExit("Destination must be fresh and separate from original source")
if subprocess.check_output(["git","-C",str(source),"rev-parse","HEAD"],text=True).strip()!=PIN or subprocess.check_output(["git","-C",str(source),"status","--porcelain"],text=True).strip():
    raise SystemExit("Exact clean upstream 1.23.1 source required")
out.mkdir(parents=True)
archive=subprocess.Popen(["git","-C",str(source),"archive","--format=tar",PIN],stdout=subprocess.PIPE)
assert archive.stdout
subprocess.run(["tar","-xf","-","-C",str(out)],stdin=archive.stdout,check=True)
archive.stdout.close()
if archive.wait()!=0: raise SystemExit("Upstream archive failed")
here=pathlib.Path(__file__).resolve().parent
headers=out/"core/hb-runtime123"; headers.mkdir()
for f in [here/"Bridge.hpp",here/"Bridge.cpp",here.parent/"RuntimeOpenALFeed.hpp",
          *[here.parent.parent/"authorized-native"/name for name in ("SourceSnapshotPump.hpp","EffectPcm.hpp","Feed.hpp")]]:
    shutil.copyfile(f,headers/f.name)
changes={}
def edit(path,pairs):
    f=out/path;s=f.read_text()
    before_hash=hashlib.sha256(f.read_bytes()).hexdigest()
    for before,after in pairs:
        if s.count(before)!=1:raise SystemExit(f"{path}: pinned source pattern absent/ambiguous: {before[:100]}")
        s=s.replace(before,after,1)
    f.write_text(s)
    changes[path]={"originalSha256":before_hash,"editedSha256":hashlib.sha256(f.read_bytes()).hexdigest()}

edit("al/buffer.h",[
    ('#include <atomic>','#include <atomic>\n#include <cstdint>'),
    ('    ALbitfieldSOFT Access{0u};','    ALbitfieldSOFT Access{0u};\n    std::atomic<std::uint64_t> mHbRevision{1}; // optional observation provenance')
])
edit("al/buffer.cpp",[
    ('    memcpy(albuf->mData.data()+offset, data, static_cast<ALuint>(length));',
     '''    // Existing referenced storage can be changed through this API.
    // Invalidate the observer's captured fingerprint before the original write.
    albuf->mHbRevision.fetch_add(1,std::memory_order_release);
    memcpy(albuf->mData.data()+offset, data, static_cast<ALuint>(length));''')
])
edit("core/voice.h",[
    ('#include <atomic>','#include <atomic>\n#include <cstdint>'),
    ('    al::byte *mSamples{nullptr};','''    al::byte *mSamples{nullptr};
    // Queue owns the source buffer reference for the lifetime of these fields.
    std::uint64_t mHbFingerprint{}, mHbRevision{};
    const std::atomic<std::uint64_t>* mHbRevisionSource{};'''),
    ('    /** Current target parameters used for mixing. */','''    // Observation only; written at original voice initialization and mixer parameter update.
    std::uint64_t mHbInstance{};
    float mHbDryGain{}, mHbX{}, mHbY{}, mHbZ{};
    bool mHbPanKnown{};

    /** Current target parameters used for mixing. */''')
])
edit("al/source.cpp",[
    ('#include "core/voice_change.h"','#include "core/voice_change.h"\n#include "core/hb-runtime123/Bridge.hpp"'),
    ('            newlist.back().mSamples = buffer->mData.data();','''            newlist.back().mSamples = buffer->mData.data();
            // This path holds the original BufferLock. Reject aliased,
            // persistent-mappable, callback, compressed or multichannel data.
            if(hb123::enabled() && !buffer->mCallback && !buffer->MappedAccess &&
                !(buffer->Access & AL_MAP_PERSISTENT_BIT_SOFT) &&
                buffer->mData.data()==buffer->mDataStorage.data() &&
                buffer->mData.size()==buffer->mDataStorage.size() &&
                (buffer->mChannels==FmtMono || buffer->mChannels==FmtStereo) &&
                (buffer->mType==FmtUByte || buffer->mType==FmtShort || buffer->mType==FmtFloat))
            {
                auto &item=newlist.back();
                const unsigned format=buffer->mType==FmtUByte?0u:buffer->mType==FmtShort?1u:2u;
                item.mHbFingerprint=hb123::fingerprint(buffer->mData.data(),buffer->mData.size(),
                    buffer->mSampleRate,buffer->channelsFromFmt(),buffer->mSampleLen,format,buffer->bytesFromFmt());
                item.mHbRevision=buffer->mHbRevision.load(std::memory_order_acquire);
                item.mHbRevisionSource=&buffer->mHbRevision;
            }'''),
    ('    voice->mSourceID.store(source->id, std::memory_order_release);','''    voice->mHbInstance=hb123::instance();
    voice->mHbDryGain=0; voice->mHbPanKnown=false; voice->mHbX=voice->mHbY=voice->mHbZ=0;
    voice->mSourceID.store(source->id, std::memory_order_release);''')
])
edit("alc/alu.cpp",[
    ('#include "core/voice.h"','#include "core/voice.h"\n#include "core/hb-runtime123/Bridge.hpp"'),
    ('    CalcPanningAndFilters(voice, 0.0f, 0.0f, -1.0f, 0.0f, 0.0f, DryGain, WetGain, SendSlots, props,',
     '''    voice->mHbDryGain=DryGain.Base; voice->mHbPanKnown=false;
    voice->mHbX=voice->mHbY=voice->mHbZ=0;
    CalcPanningAndFilters(voice, 0.0f, 0.0f, -1.0f, 0.0f, 0.0f, DryGain, WetGain, SendSlots, props,'''),
    ('    CalcPanningAndFilters(voice, ToSource[0]*XScale, ToSource[1]*YScale, ToSource[2]*ZScale,',
     '''    voice->mHbDryGain=DryGain.Base;
    voice->mHbPanKnown=voice->mFmtChannels==FmtMono;
    voice->mHbX=Position[0]*XScale; voice->mHbY=Position[1]*YScale; voice->mHbZ=Position[2]*ZScale;
    CalcPanningAndFilters(voice, ToSource[0]*XScale, ToSource[1]*YScale, ToSource[2]*ZScale,'''),
    ('    const nanoseconds curtime{device->ClockBase +','    hb123::Block hbBlock{device};\n    const nanoseconds curtime{device->ClockBase +')
])
edit("core/voice.cpp",[
    ('#include "mixer.h"','#include "mixer.h"\n#include "hb-runtime123/Bridge.hpp"'),
    ('    if(mDecoder)\n        mDecoder->decode(MixingSamples, samplesToMix, (vstate==Playing));','''    // Isolated device-rate resampled source copy, before decoder/panning/mix.
    // Known static *owned PCM only*. Streams/callbacks and mutable buffers
    // are intentionally unsupported; this adapter never claims full ownership.
    if(vstate==Playing && hb123::enabled())
    {
        if(mFlags.test(VoiceIsStatic) && !mFlags.test(VoiceIsCallback) &&
            !mFlags.test(VoiceIsAmbisonic) && !mDecoder &&
            (mFmtChannels==FmtMono || mFmtChannels==FmtStereo) &&
            (realChannels==1 || realChannels==2) && BufferListItem &&
            BufferListItem->mHbFingerprint && BufferListItem->mHbRevisionSource &&
            BufferListItem->mHbRevisionSource->load(std::memory_order_acquire)==BufferListItem->mHbRevision &&
            DataPosInt>=0 && static_cast<unsigned>(DataPosInt)<BufferListItem->mSampleLen)
        {
            std::uint64_t count=samplesToMix;
            if(!BufferLoopItem)
            {
                const std::uint64_t pos=(std::uint64_t{static_cast<unsigned>(DataPosInt)}<<MixerFracBits)+DataPosFrac;
                const std::uint64_t end=std::uint64_t{BufferListItem->mSampleLen}<<MixerFracBits;
                count=pos<end?std::min(count,(end-pos+increment-1)/increment):0;
            }
            if(count>=16)
                hb123::observe(mHbInstance,BufferListItem->mHbFingerprint,mHbDryGain,
                    mHbPanKnown,mHbX,mHbY,mHbZ,Device->Frequency, MixingSamples[0],
                    realChannels==2?MixingSamples[1]:nullptr,static_cast<std::size_t>(count));
            else hb123::reject();
        }
        else hb123::reject();
    }
    if(mDecoder)
        mDecoder->decode(MixingSamples, samplesToMix, (vstate==Playing));''')
])
edit("alc/alc.cpp",[
    ('#include "core/voice.h"','#include "core/voice.h"\n#include "core/hb-runtime123/Bridge.hpp"'),
    ('ALC_API ALCdevice* ALC_APIENTRY alcOpenDevice(const ALCchar *deviceName)\nSTART_API_FUNC\n{\n    InitConfig();',
     'ALC_API ALCdevice* ALC_APIENTRY alcOpenDevice(const ALCchar *deviceName)\nSTART_API_FUNC\n{\n    InitConfig();\n    hb123::initialize();'),
    ('ALC_API ALCdevice* ALC_APIENTRY alcLoopbackOpenDeviceSOFT(const ALCchar *deviceName)\nSTART_API_FUNC\n{\n    InitConfig();',
     'ALC_API ALCdevice* ALC_APIENTRY alcLoopbackOpenDeviceSOFT(const ALCchar *deviceName)\nSTART_API_FUNC\n{\n    InitConfig();\n    hb123::initialize();'),
    ('    dev->Flags.reset(DeviceRunning);\n\n    return ALC_TRUE;\n}\nEND_API_FUNC\n\n\n/************************************************\n * ALC capture functions\n ************************************************/',
     '    dev->Flags.reset(DeviceRunning);\n    // Match the actual ProcessContexts(DeviceBase*) subobject identity.\n    hb123::closeDevice(static_cast<DeviceBase*>(dev.get()));\n\n    return ALC_TRUE;\n}\nEND_API_FUNC\n\n\n/************************************************\n * ALC capture functions\n ************************************************/')
])
edit("CMakeLists.txt",[
    ('# An alias for sub-project builds\nadd_library(OpenAL::OpenAL ALIAS OpenAL)', '''# Separate C++20 observer object: all upstream files retain C++14 and original flags.
if(NOT CMAKE_SYSTEM_NAME STREQUAL "Linux" OR NOT LIBTYPE STREQUAL "SHARED")
    message(FATAL_ERROR "HapticBridge 1.23.1 candidate supports Linux shared builds only")
endif()
add_library(hb_openal123 OBJECT core/hb-runtime123/Bridge.cpp)
set_target_properties(hb_openal123 PROPERTIES CXX_STANDARD 20 CXX_STANDARD_REQUIRED TRUE
    POSITION_INDEPENDENT_CODE TRUE CXX_VISIBILITY_PRESET hidden VISIBILITY_INLINES_HIDDEN TRUE)
target_sources(${IMPL_TARGET} PRIVATE $<TARGET_OBJECTS:hb_openal123>)
# An alias for sub-project builds
add_library(OpenAL::OpenAL ALIAS OpenAL)''')
])
receipt={"upstreamRevision":PIN,"adapter":"OpenAL Soft 1.23.1 observation-only candidate","scope":"Linux shared; partial static owned PCM; no raw recording; no product activation",
         "upstreamChanges":changes,"headers":{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in headers.iterdir()},
         "gameFilesModified":False}
(out/"HapticBridgeRuntimeReceipt.json").write_text(json.dumps(receipt,indent=2)+"\n")
print(json.dumps(receipt,indent=2))
