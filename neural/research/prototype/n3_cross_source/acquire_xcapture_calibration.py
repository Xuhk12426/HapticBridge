import argparse
"""Bounded official X-Capture ZIP64 member calibration, no model or role assumptions."""
from pathlib import Path
import urllib.request,struct,zlib,hashlib,json,os
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import soundfile as sf
import io
parser=argparse.ArgumentParser(description="X-Capture selective external data acquisition")
parser.add_argument("--output",type=Path,required=True)
args=parser.parse_args()
ROOT=args.output.resolve()
repository=Path(__file__).resolve().parents[4]
if ROOT==repository or repository in ROOT.parents:raise SystemExit("Raw data must remain outside Git")
ROOT.mkdir(mode=0o700,parents=True,exist_ok=False)

SIZE=17924194875
URL='https://huggingface.co/datasets/swistreich/XCapture/resolve/3c4310b02f2919d85e1f2a37c4eaad8bc3382be6/XCapture_data.zip'
END_CENTRAL=17924194776
def sha(x):return hashlib.sha256(x).hexdigest()
def get(a,b):
    req=urllib.request.Request(URL,headers={'Range':f'bytes={a}-{b}'})
    with urllib.request.urlopen(req,timeout=45) as r:
        if r.status!=206 or r.headers.get('Content-Range')!=f'bytes {a}-{b}/{SIZE}':
            raise ValueError('Exact publisher range not confirmed')
        d=r.read(b-a+1)
    if len(d)!=b-a+1:raise ValueError('Truncated range')
    print('range',a,b,len(d),flush=True)
    return d,[a,b,sha(d)]
# Bounded central metadata tail; select using member names before audio.
central,receipt=get(END_CENTRAL-1048576+1,END_CENTRAL)
i=central.find(b'PK\x01\x02');rows={}
while i>=0 and i+46<=len(central):
    f=struct.unpack_from('<4s6H3I5H2I',central,i)
    if f[0]!=b'PK\x01\x02':raise ValueError('Malformed central directory')
    n,e,c=f[10:13];name=central[i+46:i+46+n].decode('utf8')
    crc,cs,us=f[7:10];off=f[-1];extra=central[i+46+n:i+46+n+e]
    j=0
    while j+4<=len(extra):
        tag,l=struct.unpack_from('<HH',extra,j);body=extra[j+4:j+4+l];j+=4+l
        if tag==1:
            ix=0
            if us==0xffffffff:us=struct.unpack_from('<Q',body,ix)[0];ix+=8
            if cs==0xffffffff:cs=struct.unpack_from('<Q',body,ix)[0];ix+=8
            if off==0xffffffff:off=struct.unpack_from('<Q',body,ix)[0];ix+=8
    if any(name.endswith('/audio/'+x) for x in ('audio.wav','audio_normalized.wav','gains.npy')):
        rows[name]=dict(name=name,offset=off,compressed=cs,size=us,crc32=crc,method=f[4])
    i+=46+n+e+c
groups=defaultdict(dict)
for name,r in rows.items():
    root,name2=name.rsplit('/',1);groups[root][name2]=r
wanted={'audio.wav','audio_normalized.wav','gains.npy'}
complete=[k for k,v in groups.items() if set(v)==wanted]
chosen=[];objects=set()
for key in sorted(complete):
    obj=key.split('/')[1]
    if obj not in objects:
        chosen.append(key);objects.add(obj)
    if len(chosen)==3:break
assert len(chosen)==3
pinned=json.loads(Path(__file__).with_name("xcapture-calibration.json").read_text())
assert chosen==pinned["plan"]["objects"] and receipt==pinned["plan"]["central_range"]
print('fixed metadata-selected distinct objects',chosen,flush=True)
plan=dict(selection='lexicographic first three distinct object ids with complete raw/normalized/gain sets from bounded central tail, no waveform selection',objects=chosen,central_range=receipt,entries=[groups[k][n] for k in chosen for n in sorted(wanted)])
(ROOT/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
def extract(r):
    # One bounded range covers the exact member and <=256B local header/
    # adjacent publisher bytes; no unbounded requests or whole archive.
    a=r['offset'];b=a+30+256+r['compressed']-1
    d,rhash=get(a,b)
    f=struct.unpack_from('<4s5H3I2H',d)
    assert f[0]==b'PK\x03\x04'
    n,e=f[-2:];start=30+n+e;assert start<=286
    assert d[30:30+n].decode('utf8')==r['name']
    if f[3]!=r['method']:raise ValueError('Method mismatch')
    c=d[start:start+r['compressed']]
    if r['method']==8:v=zlib.decompress(c,-15)
    elif r['method']==0:v=c
    else:raise ValueError('Unsupported member compression')
    assert len(v)==r['size'] and zlib.crc32(v)==r['crc32']
    p=ROOT/'pairs'/r['name'];p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(v);os.chmod(p,0o600)
    return dict(r,sha256=sha(v),range=rhash)
entries=plan['entries']
assert sum(x['compressed']+286 for x in entries)<8*1024*1024
with ThreadPoolExecutor(max_workers=2) as pool:recs=list(pool.map(extract,entries))
assert recs==pinned["members"]
res=[]
for key in chosen:
    p=ROOT/'pairs'/key
    raw,sr=sf.read(p/'audio.wav',dtype='float64',always_2d=True)
    norm,nr=sf.read(p/'audio_normalized.wav',dtype='float64',always_2d=True)
    gain=np.load(p/'gains.npy',allow_pickle=False)
    assert np.isfinite(raw).all() and np.isfinite(norm).all()
    record=dict(object=key,raw_shape=raw.shape,normalized_shape=norm.shape,raw_rate=sr,normalized_rate=nr,
                raw_subtype=sf.info(p/'audio.wav').subtype,normalized_subtype=sf.info(p/'audio_normalized.wav').subtype,
                gain_shape=gain.shape,gain_dtype=str(gain.dtype),gain_values=gain.tolist(),raw_seconds=len(raw)/sr,
                raw_peak=np.max(abs(raw),axis=0).tolist(),raw_rms=np.sqrt(np.mean(raw*raw,axis=0)).tolist(),
                raw_clip_count=np.sum(abs(raw)>=32767/32768,axis=0).tolist(),
                normalized_peak=np.max(abs(norm),axis=0).tolist(),
                normalized_rms=np.sqrt(np.mean(norm*norm,axis=0)).tolist())
    # Test exact same-frame gain-only alignment across every possible channel
    # permutation; no labels assumed and no time shift selected for fit.
    relations=[]
    if sr==nr and len(raw)==len(norm):
        for i in range(raw.shape[1]):
            for j in range(norm.shape[1]):
                x=raw[:,i];y=norm[:,j];scale=float(np.dot(x,y)/max(np.dot(x,x),1e-30))
                error=float(np.linalg.norm(y-scale*x)/max(np.linalg.norm(y),1e-30))
                relations.append(dict(raw_channel=i,normalized_channel=j,least_squares_scale=scale,relative_l2_error=error,
                                      same_frame_correlation=float(np.corrcoef(x,y)[0,1]) if np.std(x)>0 and np.std(y)>0 else None))
    record['same_frame_relations']=relations
    # Independent signal morphology: no channel assignment. Compare relative
    # impact concentration and peak time, spectrum/decay, not absolute force.
    descriptors=[]
    for c in range(raw.shape[1]):
        x=raw[:,c];x=x-np.median(x);energy=x*x;peak=int(np.argmax(abs(x)))
        total=energy.sum()
        ord=np.argsort(energy)[::-1]
        n=max(1,int(.001*sr));a=max(0,peak-n);b=min(len(x),peak+n+1)
        # Temporal concentration, 1ms- and 50ms-around-peak support.
        m=max(1,int(.05*sr));lo=max(0,peak-m);hi=min(len(x),peak+m+1)
        descriptors.append(dict(channel=c,peak_frame=peak,peak_time_s=peak/sr,
                                fraction_energy_within_1ms_peak=float(energy[a:b].sum()/max(total,1e-30)),
                                fraction_energy_within_50ms_peak=float(energy[lo:hi].sum()/max(total,1e-30)),
                                samples_for_90pct_energy=int(np.searchsorted(np.cumsum(energy[ord]),.9*total)+1),
                                dc_median=float(np.median(raw[:,c])),
                                one_percent_peak_frames=np.flatnonzero(abs(x)>.01*np.max(abs(x)))[[0,-1]].tolist()))
    record['raw_unlabeled_descriptors']=descriptors
    record['gain_ratio_if_dB']=float(10**((float(gain[1])-float(gain[0]))/20)) if gain.shape==(2,) else None
    if raw.shape[1]==2 and norm.shape[1]==1 and gain.shape==(2,) and len(relations)==2:
        scalar=relations[0]["least_squares_scale"];h=record["raw_peak"][1]
        record["normalization_hypotheses_ch0_mic_ch1_hammer"]={str(mult):scalar*h*10**((int(gain[0])-int(gain[1]))*mult/20) for mult in (0,.5,1,2,-1)}
        record["ch1_minus_ch0_peak_frames"]=descriptors[1]["peak_frame"]-descriptors[0]["peak_frame"]
    res.append(record)
report=dict(doi='10.48550/arXiv.2504.02318',license='MIT (explicit dataset card)',publisher_archive_sha256='71855c2d9cdfb6d54ed379ff4059b6c370e6f7ef040830b0ac19063159c477c2',publisher_archive_size=SIZE,whole_archive_sha_verified=False,
            official_url=URL,total_range_bytes=1048576+sum(r['range'][1]-r['range'][0]+1 for r in recs),plan=plan,members=recs,observations=res,scope='Raw two-channel audio/force ordered channels unlabeled, per-event gain values measured; no model, no actual renderer, no protected external music; exact waveform channel-role semantics are not inferred merely from concentration.')
(ROOT/'receipt.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
print(json.dumps(report,indent=2,allow_nan=False))
