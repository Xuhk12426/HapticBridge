#!/usr/bin/env python3
"""Separate research-only 1.23.1 capture tree. Ordinary adapter remains untouched."""
import argparse, ast, hashlib, json, pathlib, shutil, subprocess, sys
p=argparse.ArgumentParser()
p.add_argument('--source', type=pathlib.Path, required=True)
p.add_argument('--output', type=pathlib.Path, required=True)
p.add_argument('--verified-research', type=pathlib.Path, required=True,
    help='exact verified 1.25.2 research-pcm directory; no audio or grant')
a=p.parse_args()
here=pathlib.Path(__file__).resolve().parent
out=a.output.resolve()
verified=a.verified_research.resolve()
pins={
    'IsolatedPcm.hpp':'5c51688bd27c02126ef07c2e6514e6f0250c1880eecf98c4897f29cb51b0e656',
    'prepare.py':'4c5642f530956fbfd2e00f88191713b9d2d279423bc11a38e07c6b315b62f566',
    'scope.py':'f501f9b33997be81aea7a819e54db8b07f42485c28edef44e16bdf980256830b'}
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
for name,wanted in pins.items():
    if sha(verified/name)!=wanted:raise SystemExit('Verified research dependency mismatch: '+name)
# Do not import/execute the other version's generator. Extract only the exact
# literal edits to its two version-neutral shared observation headers.
common={}
for statement in ast.parse((verified/'prepare.py').read_text()).body:
    if not isinstance(statement,ast.Expr) or not isinstance(statement.value,ast.Call):continue
    call=statement.value
    if not isinstance(call.func,ast.Name) or call.func.id!='edit':continue
    path=ast.literal_eval(call.args[0])
    if path in ('core/hb-runtime/SourceSnapshotPump.hpp','core/hb-runtime/RuntimeOpenALFeed.hpp'):
        common[path.rsplit('/',1)[1]]=ast.literal_eval(call.args[1])
if len(common)!=2:raise SystemExit('Missing common verified hook edits')
subprocess.run([sys.executable,str(here.parent/'prepare.py'),'--source',str(a.source),'--output',str(out)],check=True)
headers=out/'core/hb-runtime123'
shutil.copyfile(verified/'IsolatedPcm.hpp',headers/'IsolatedPcm.hpp')
changes={}
def edit(path,pairs):
    f=out/path;s=f.read_text();before_hash=sha(f)
    for before,after in pairs:
        if s.count(before)!=1:raise SystemExit(f'Exact research hook missing/ambiguous: {path}: {before[:90]}')
        s=s.replace(before,after,1)
    f.write_text(s)
    if path in changes:before_hash=changes[path]['ordinarySha256']
    changes[path]={'ordinarySha256':before_hash,'researchSha256':sha(f)}
for file,edits in common.items():edit('core/hb-runtime123/'+file,edits)
# Legacy buffer is an actual owned byte span, not a typed SampleVariant.
# Keep the existing worker/grant/checks, and adapt only its digest input.
edit('core/hb-runtime123/IsolatedPcm.hpp',[
    ('template<class Samples> bool authorizeSource(std::uint64_t id,const Samples& samples,unsigned rate,unsigned channels,unsigned frames) noexcept {',
     '''template<class Samples> bool authorizeSource(std::uint64_t id,const Samples& samples,unsigned rate,unsigned channels,unsigned frames) noexcept {
        return std::visit([&](auto const& data){return authorizeSourceBytes(id,std::as_bytes(data),rate,channels,frames,static_cast<unsigned>(samples.index()));},samples);
    }
    // For 1.23.1 only. Format 0=u8, 1=s16, 2=f32, version/shape bound to exact runtime SHA.
    bool authorizeSourceBytes(std::uint64_t id,std::span<const std::byte> bytes,unsigned rate,unsigned channels,unsigned frames,unsigned format) noexcept {'''),
    ('sel.format!=samples.index()', 'sel.format!=format'),
    ('''            return std::visit([&](auto const& data){
                auto bytes=std::as_bytes(data);if(!bytes.size()||bytes.size()>16*1024*1024||(!scope_->hashOnly&&bytes.size()!=sel.bytes))return false;''',
     '''            if(!bytes.size()||bytes.size()>16*1024*1024||(!scope_->hashOnly&&bytes.size()!=sel.bytes))return false;'''),
    ('frames&&samples.index()<=32)', 'frames&&format<=32)'),
    ('static_cast<unsigned>(samples.index()),bytes.size()','format,bytes.size()'),
    ('            },samples);\n        }return false;', '        }return false;')])
edit('core/hb-runtime123/RuntimeOpenALFeed.hpp',[
    ('    void researchSample(hb::research_pcm::BlockMeta meta,',
     '''    bool researchAuthorizeLegacy(std::uint64_t id,std::span<const std::byte> bytes,unsigned rate,unsigned channels,unsigned frames,unsigned format) noexcept {
        return research_&&research_->authorizeSourceBytes(id,bytes,rate,channels,frames,format);
    }
    void researchSample(hb::research_pcm::BlockMeta meta,''')])
edit('core/hb-runtime123/Bridge.hpp',[
    ('void observe(std::uint64_t instance,','bool observe(std::uint64_t instance,'),
    ('void reject() noexcept;', '''void reject() noexcept;
// Controls called only with the existing immutable owned-buffer binding.
bool researchAuthorize(std::uint64_t,const void*,std::size_t,unsigned,unsigned,unsigned,unsigned,unsigned) noexcept;
void researchMutation() noexcept;
void researchSample(std::uint64_t,std::uint64_t,unsigned,unsigned,unsigned,unsigned,unsigned,unsigned,
    std::int64_t,std::int64_t,unsigned,const float*,const float*,std::size_t) noexcept;''')])
edit('core/hb-runtime123/Bridge.cpp',[
    ('void observe(std::uint64_t id,','bool observe(std::uint64_t id,'),
    ('''        capture->sample(id,fp,true,gain,spatial,x,y,z,rate,{left,frames},
            right?std::span<const float>{right,frames}:std::span<const float>{});
}
}''', '''        return capture->sample(id,fp,true,gain,spatial,x,y,z,rate,{left,frames},
            right?std::span<const float>{right,frames}:std::span<const float>{});
    return false;
}
bool researchAuthorize(std::uint64_t id,const void* data,std::size_t bytes,unsigned rate,unsigned channels,
    unsigned frames,unsigned format,unsigned bytesPerSample) noexcept {
    // Exact old-version owned span shape. Never reinterpret byte storage as a typed array.
    if(!id||!data||!frames||rate<8000||rate>192000||channels<1||channels>2||format>2||
        bytesPerSample!=(1u<<format)||frames>std::numeric_limits<std::size_t>::max()/channels/bytesPerSample||
        bytes!=std::size_t{frames}*channels*bytesPerSample||bytes>16*1024*1024)return false;
    current_runtime::acquiring.fetch_add(1);
    bool approved=false;
    if(auto* capture=current_runtime::active.load())approved=capture->researchAuthorizeLegacy(id,
        {static_cast<const std::byte*>(data),bytes},rate,channels,frames,format);
    current_runtime::acquiring.fetch_sub(1);
    return approved;
}
void researchMutation() noexcept {
    current_runtime::acquiring.fetch_add(1);
    if(auto* capture=current_runtime::active.load())capture->researchMutation();
    current_runtime::acquiring.fetch_sub(1);
}
void researchSample(std::uint64_t instance,std::uint64_t identity,unsigned sourceRate,unsigned captureRate,
    unsigned channels,unsigned fractionBits,unsigned step,unsigned sourceLength,std::int64_t sourcePosition,
    std::int64_t deviceNs,unsigned fraction,const float* left,const float* right,std::size_t frames) noexcept {
    if(auto* capture=current_runtime::current)capture->researchSample({instance,identity,sourceRate,captureRate,
        channels,fractionBits,step,sourceLength,sourcePosition,deviceNs,0,fraction,true},{left,frames},
        right?std::span<const float>{right,frames}:std::span<const float>{});
}
}''')])
edit('core/voice.h',[
    ('    std::uint64_t mHbFingerprint{}, mHbRevision{};', '    std::uint64_t mHbFingerprint{}, mHbRevision{};\n    bool mHbResearchApproved{};')])
edit('al/source.cpp',[
    ('                item.mHbRevision=buffer->mHbRevision.load(std::memory_order_acquire);',
     '''                // Exact full selected digest on the existing control-thread BufferLock only.
                item.mHbResearchApproved=hb123::researchAuthorize(item.mHbFingerprint,buffer->mData.data(),buffer->mData.size(),
                    buffer->mSampleRate,buffer->channelsFromFmt(),buffer->mSampleLen,format,buffer->bytesFromFmt());
                item.mHbRevision=buffer->mHbRevision.load(std::memory_order_acquire);''')])
edit('al/buffer.cpp',[
    ('#include "buffer.h"','#include "buffer.h"\n#include "core/hb-runtime123/Bridge.hpp"'),
    ('    albuf->mHbRevision.fetch_add(1,std::memory_order_release);',
     '    hb123::researchMutation();\n    albuf->mHbRevision.fetch_add(1,std::memory_order_release);'),
    ('            albuf->MappedAccess = access;',
     '            if(access&AL_MAP_WRITE_BIT_SOFT)hb123::researchMutation();\n            albuf->MappedAccess = access;')])
edit('core/voice.cpp',[
    ('''            if(count>=16)
                hb123::observe(mHbInstance,BufferListItem->mHbFingerprint,mHbDryGain,
                    mHbPanKnown,mHbX,mHbY,mHbZ,Device->Frequency, MixingSamples[0],
                    realChannels==2?MixingSamples[1]:nullptr,static_cast<std::size_t>(count));
            else hb123::reject();''', '''            if(count>=16)
            {
                bool accepted=hb123::observe(mHbInstance,BufferListItem->mHbFingerprint,mHbDryGain,
                    mHbPanKnown,mHbX,mHbY,mHbZ,Device->Frequency, MixingSamples[0],
                    realChannels==2?MixingSamples[1]:nullptr,static_cast<std::size_t>(count));
                // Never capture a locally disabled looping voice, a stale/mutable buffer, or
                // a sample not admitted by the original ordinary observation snapshot.
                if(accepted && !mLoopBuffer.load(std::memory_order_relaxed) && BufferListItem->mHbResearchApproved &&
                    BufferListItem->mHbRevisionSource->load(std::memory_order_acquire)==BufferListItem->mHbRevision)
                {
                    const auto stamp=deviceTime.count()+std::int64_t{OutPos}*1000000000ll/Device->Frequency;
                    hb123::researchSample(mHbInstance,BufferListItem->mHbFingerprint,mFrequency,Device->Frequency,
                        static_cast<unsigned>(realChannels),MixerFracBits,increment,BufferListItem->mSampleLen,
                        DataPosInt,stamp,DataPosFrac,MixingSamples[0],realChannels==2?MixingSamples[1]:nullptr,
                        static_cast<std::size_t>(count));
                }
            }
            else hb123::reject();''')])
edit('CMakeLists.txt',[
    ('target_sources(${IMPL_TARGET} PRIVATE $<TARGET_OBJECTS:hb_openal123>)',
     '''find_package(OpenSSL REQUIRED COMPONENTS Crypto)
target_link_libraries(hb_openal123 PRIVATE OpenSSL::Crypto)
target_link_libraries(${IMPL_TARGET} PRIVATE OpenSSL::Crypto)
target_sources(${IMPL_TARGET} PRIVATE $<TARGET_OBJECTS:hb_openal123>)''')])
receipt=json.loads((out/'HapticBridgeRuntimeReceipt.json').read_text())
receipt.update(adapter='RESEARCH ONLY: OpenAL Soft 1.23.1 selective static PCM/hash',researchOnly=True,
    scope='Private selected exact source digest, same authorized ordinary lifecycle; no product activation',
    legacyFormat='0=u8; 1=s16; 2=f32; bound to exact runtime digest, not SampleVariant index',
    reusedResearchHashes=pins,researchChanges=changes,
    researchHeaders={f.name:sha(f) for f in headers.iterdir()})
(out/'HapticBridgeRuntimeReceipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print('Prepared separate legacy research-only tree; no build, install or capture performed.')
