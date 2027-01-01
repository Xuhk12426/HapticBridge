"""Predeclared native train-only continuous renderer baseline; no model or gain."""
from pathlib import Path
import argparse,json,tempfile,subprocess,hashlib
import numpy as np
import soundfile as sf

HOP=240
QUIET_LO=10**(-70/20)
QUIET_HI=10**(-35/20)
NOISE_HOPS=100 # 500ms train-only baseline, not an acceptance threshold
MAD_LEVELS=(3.,6.,9.) # fixed sensitivity; never select a target lag
def sha(b):return hashlib.sha256(b).hexdigest()
def hop_rms(x):return np.sqrt(np.mean(np.asarray(x,dtype=np.float64).reshape(-1,HOP)**2,axis=1))
def contact_support(v):
    h=hop_rms(v);med=float(np.median(h[:NOISE_HOPS]));mad=float(np.median(abs(h[:NOISE_HOPS]-med)))
    result={}
    for z in MAD_LEVELS:
        threshold=max(1/32768,med+z*1.4826*mad)
        support=h>threshold;support[:NOISE_HOPS]=False
        starts=np.flatnonzero(support&~np.r_[False,support[:-1]])
        result[str(z)]=dict(threshold=threshold,support=support,starts=starts)
    return med,mad,result
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--dotnet',default='dotnet');p.add_argument('--renderer-dll',type=Path,required=True);p.add_argument('--renderer-profile',type=Path,required=True);a=p.parse_args()
    base=Path(__file__).resolve().parent
    dll=a.renderer_dll.resolve(strict=True);profile=a.renderer_profile.resolve(strict=True)
    core=dll.with_name('HapticBridge.Core.dll')
    pins=((dll,'200f29dc6532f6ff967a8882abdbe275d1c468dd02c396329626d8700101fd5a'),
          (core,'693085299679c42a4d13da2ee3f4f38b30f2354cc08c0100128e5078c93e22fb'),
          (profile,'dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672'))
    if any(sha(path.read_bytes())!=digest for path,digest in pins):raise RuntimeError('Exact reference renderer identity mismatch')
    receipt=(base/'xcapture-pilot-acquisition.json').read_bytes()
    if sha(receipt)!='d1e3d42dff0f1b9fea200d4350565e07c566e89cc1bf1bed61ed8a1f1bc68fa4':raise RuntimeError('Frozen public train-only receipt changed')
    pinned=json.loads(receipt)
    train=[r for r in pinned['results'] if r['plan']['split']=='train']
    if len(train)!=24 or len({r['plan']['object'] for r in train})!=24:raise ValueError('Unexpected plan')
    if sha(json.dumps(train,sort_keys=True,separators=(',',':')).encode())!='a0c05e8aaa2daaa84e8e8c543bfc386c63439b892d0ffaad53f6aa4d9145d661':raise ValueError('Train identities no longer match the frozen private plan')
    if (a.source/'pilot'/'sealed-dev').exists():raise ValueError('Use isolated train-only recovery directory; do not materialize sealed dev')
    rows=[]
    for r in train:
        obj=r['plan']['object'];d=a.source/'pilot'/'train'/obj
        for m in r['members']:
            if sha((d/Path(m['name']).name).read_bytes())!=m['sha256']:raise ValueError('Source bytes changed')
        raw,fs=sf.read(d/'audio.wav',dtype='int16',always_2d=True)
        if raw.shape!=(240000,2) or fs!=48000:raise ValueError('Source geometry changed')
        # Raw mic ch0 at exact PCM16 scale. Hammer ch1 only offline reference.
        # Do not apply recording gain, event peak normalization, time shift,
        # or pretend sensor channels are left/right.
        mic=raw[:,0].astype(np.float64)/32768;hammer=raw[:,1].astype(np.float64)/32768
        pcm=np.repeat(raw[:,0,None],2,axis=1).astype('<i2')
        with tempfile.TemporaryDirectory(dir=a.source) as folder:
            ip=Path(folder)/'in';op=Path(folder)/'out';ip.write_bytes(pcm.tobytes())
            subprocess.run([a.dotnet,str(dll),'reference',str(ip),str(op),str(profile)],check=True,stdout=subprocess.DEVNULL,timeout=120)
            out=op.read_bytes()
        y=np.frombuffer(out,'<i2').reshape(-1,2)
        if y.shape!=pcm.shape:raise RuntimeError('Frame count changed')
        active=(y.reshape(-1,HOP,2)!=0).any((1,2));mr=hop_rms(mic);q=(mr>=QUIET_LO)&(mr<=QUIET_HI)
        med,mad,th=contact_support(hammer)
        row=dict(object=obj,input_sha256=sha(pcm.tobytes()),output_sha256=sha(out),digital_active_hops=int(active.sum()),total_hops=len(active),
                 mic_quiet_hops=int(q.sum()),mic_quiet_with_digital=int((q&active).sum()),hammer_noise_median=med,hammer_noise_mad=mad,thresholds={})
        for k,t in th.items():
            support=t['support'];starts=t['starts'];first=int(starts[0]) if len(starts) else None
            after=np.flatnonzero(active&(np.arange(len(active))>=first)) if first is not None else np.empty(0,dtype=int)
            row['thresholds'][k]=dict(threshold=t['threshold'],contact_hops=int(support.sum()),contact_regions=len(starts),first_contact_hop=first,
                first_contact_then_digital_hop=int(after[0]) if len(after) else None,contact_hops_with_output=int((support&active).sum()),
                quiet_mic_contact_hops=int((q&support).sum()),quiet_mic_contact_with_output=int((q&support&active).sum()),
                digital_hops_before_first_contact=int(active[:first].sum()) if first is not None else None)
        rows.append(row)
    out=dict(scope='24 object-ID-only single hammer rig, raw native mic mono duplicated, force excitation relative support not resulting vibration/physical/controller ground truth. Fixed noise median/MAD sensitivity, no gain or target shifts, no model. Early activity and post-contact acoustic tails not asserted false effects. No sealed dev access. Per-object continuous 5s reset reference, Universal strength/device profile. Digital reference renderer only, no physical controller or provider hardware output.',
             renderer_sha256=sha(dll.read_bytes()),core_sha256=sha(core.read_bytes()),profile_sha256=sha(profile.read_bytes()),
             receipt_sha256=sha((base/'xcapture-pilot-acquisition.json').read_bytes()),rows=rows)
    with a.output.open('x') as f:json.dump(out,f,indent=2,allow_nan=False);f.write('\n')
if __name__=='__main__':main()
