"""Object-ID disjoint official X-Capture raw/gains acquisition; dev sealed."""
import argparse,collections,concurrent.futures,hashlib,json,os,struct,time,urllib.request,zlib
from pathlib import Path
import numpy as np
import soundfile as sf
parser=argparse.ArgumentParser(description="X-Capture selective external data acquisition")
parser.add_argument("--output",type=Path,required=True)
args=parser.parse_args()
ROOT=args.output.resolve()
repository=Path(__file__).resolve().parents[4]
if ROOT==repository or repository in ROOT.parents:raise SystemExit("Raw data must remain outside Git")
ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)

A=17912667130;B=17924194776;SIZE=17924194875
URL='https://huggingface.co/datasets/swistreich/XCapture/resolve/3c4310b02f2919d85e1f2a37c4eaad8bc3382be6/XCapture_data.zip'
HASH='3d8e546f1ca55e52a2b8e6c72aab99d14815e9da631589cb4d144f1179790f17'
EXPECTED_PLAN='277dc2406979d4d1e9eddf680f3c9c79cdce227c6a741f85a6107d56c5a83556'
SALT='HB-XCapture-object-only-inference-pilot-v1-2027-01-01'
EXCLUDE={'00007','00014','00035','00071','00360','00420','00454','00482'}
def sha(x):return hashlib.sha256(x).hexdigest()
def canonical(d):return json.dumps(d,sort_keys=True,separators=(',',':')).encode()
def get(a,b):
    for attempt in range(2):
        try:
            req=urllib.request.Request(URL,headers={'Range':f'bytes={a}-{b}'})
            with urllib.request.urlopen(req,timeout=45) as r:
                if r.status!=206 or r.headers.get('Content-Range')!=f'bytes {a}-{b}/{SIZE}':
                    raise ValueError('Exact publisher range not confirmed')
                d=r.read(b-a+1)
            if len(d)!=b-a+1:raise ValueError('Truncated range')
            return d,[a,b,sha(d)]
        except (TimeoutError,OSError) as e:
            if attempt:raise
            print('transient range retry',a,b,type(e).__name__,flush=True);time.sleep(1)
def compute_plan(d):
    if sha(d)!=HASH:raise ValueError('Unexpected publisher central directory')
    i=0;g=collections.defaultdict(dict)
    while i<len(d):
        f=struct.unpack_from('<4s6H3I5H2I',d,i);assert f[0]==b'PK\x01\x02'
        n,e,c=f[10:13];name=d[i+46:i+46+n].decode();crc,cs,us=f[7:10];off=f[-1];extra=d[i+46+n:i+46+n+e];j=0
        while j+4<=len(extra):
            tag,l=struct.unpack_from('<HH',extra,j);body=extra[j+4:j+4+l];j+=4+l
            if tag==1:
                a=0
                if us==0xffffffff:us=struct.unpack_from('<Q',body,a)[0];a+=8
                if cs==0xffffffff:cs=struct.unpack_from('<Q',body,a)[0];a+=8
                if off==0xffffffff:off=struct.unpack_from('<Q',body,a)[0];a+=8
        if name.endswith('/audio/audio.wav') or name.endswith('/audio/gains.npy'):
            root,fn=name.rsplit('/',1);g[root][fn]=dict(name=name,offset=off,compressed=cs,size=us,crc32=crc,method=f[4])
        i+=46+n+e+c
    obj=collections.defaultdict(list)
    for k,v in g.items():
        if set(v)=={'audio.wav','gains.npy'}:obj[k.split('/')[1]].append(k)
    def h(x):return sha((SALT+'|'+x).encode())
    objects=sorted((o for o in obj if o not in EXCLUDE),key=h);sel=[];total=0;groups=0
    for i,o in enumerate(objects[:32]):
        point=min(obj[o],key=h);sp='sealed-dev' if i<8 else 'train'
        rs=list(g[point].values());total+=sum(x['compressed']+286 for x in rs);rs.sort(key=lambda x:x['offset'])
        adj=rs[1]['offset']-(rs[0]['offset']+rs[0]['compressed']+286)
        groups+=1 if adj<=0 else 2
        sel.append(dict(object=o,point=point,split=sp,selection_hash=h(o),entries=rs,adjacency_bytes=adj))
    plan=dict(scope='predeclared metadata hash order, object disjoint single instrumented hammer mechanism; all points of object grouped, one point hash-selected per object; no distinct material or environment claim; prior 3 calibration and 5 publicly named demo objects excluded',salt=SALT,archive_central_sha256=sha(d),archive_central_bytes=len(d),object_count=len(obj),complete_point_count=sum(map(len,obj.values())),excluded=sorted(EXCLUDE),total_max_range_bytes=total,estimated_requests=groups,selected=sel)
    if sha(canonical(plan))!=EXPECTED_PLAN:raise ValueError('Frozen plan changed')
    return plan
def extract_from_range(r,d,a):
    start0=r['offset']-a;f=struct.unpack_from('<4s5H3I2H',d,start0)
    assert f[0]==b'PK\x03\x04' and f[3]==r['method']
    n,e=f[-2:];start=start0+30+n+e
    assert start-start0<=286 and d[start0+30:start0+30+n].decode()==r['name']
    c=d[start:start+r['compressed']];assert len(c)==r['compressed']
    q=zlib.decompress(c,-15) if r['method']==8 else c
    if len(q)!=r['size'] or zlib.crc32(q)!=r['crc32']:raise ValueError('Member CRC failed')
    return q
def acquire(s):
    dest=ROOT/'pilot'/s['split']/s['object'];dest.mkdir(parents=True,mode=0o700,exist_ok=True)
    receipt=dest/'receipt.json'
    if receipt.exists():
        old=json.loads(receipt.read_text())
        if old['plan']==s and all(sha((dest/Path(m['name']).name).read_bytes())==m['sha256'] for m in old['members']):return old
        raise ValueError('Existing object receipt mismatch')
    ranges=[];members=[]
    rs=s['entries']
    groups=[rs] if s['adjacency_bytes']<=0 else [[r] for r in rs]
    for group in groups:
        a=group[0]['offset'];b=max(r['offset']+286+r['compressed']-1 for r in group)
        d,rhash=get(a,b);ranges.append(rhash)
        for r in group:
            q=extract_from_range(r,d,a);p=dest/Path(r['name']).name;p.write_bytes(q);p.chmod(0o600)
            members.append(dict(r,sha256=sha(q)))
    optional={}
    # Never decode sealed development raw waveforms or gain values.
    if s['split']=='train':
        x,fs=sf.read(dest/'audio.wav',always_2d=True,dtype='float64')
        gains=np.load(dest/'gains.npy',allow_pickle=False)
        if x.shape!=(240000,2) or fs!=48000 or gains.shape!=(2,) or not np.isfinite(x).all():raise ValueError('Unexpected train geometry')
        mic,hammer=x.T
        def desc(v):
            peak=int(np.argmax(abs(v)))
            w=v[:len(v)//240*240].reshape(-1,240)
            rms=np.sqrt(np.mean(w*w,axis=1))
            return dict(peak=float(np.abs(v).max()),rms=float(np.sqrt(np.mean(v*v))),peak_frame=peak,
                        hop_rms_median=float(np.median(rms)),hop_rms_max=float(rms.max()),
                        hops_rms_ge_35dbfs=int((rms>=10**(-35/20)).sum()),
                        nonzero_samples=int(np.count_nonzero(v)),full_scale_clips=int((abs(v)>=32767/32768).sum()))
        m,h=desc(mic),desc(hammer)
        optional=dict(train_geometry=dict(frames=len(x),channels=2,sample_rate=fs,gains=gains.tolist()),
                      mic_native=m,hammer_native=h,hammer_minus_mic_peak_frames=h['peak_frame']-m['peak_frame'],
                      note='Native point descriptors only, not renderer route reachability. Hammer excitation relative target, unknown absolute sensor calibration, no normalized audio as model input; incidental content not yet screened by independent observation.')
    result=dict(plan=s,members=members,ranges=ranges,**optional)
    receipt.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n');receipt.chmod(0o600)
    print('verified',s['split'],s['object'],sum(r[1]-r[0]+1 for r in ranges),flush=True)
    return result
def main():
    p=ROOT/'central-directory.bin'
    if not p.exists():
        d,_=get(A,B);p.write_bytes(d);p.chmod(0o600)
    plan=compute_plan(p.read_bytes())
    (ROOT/'pilot-plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(acquire,plan['selected']))
    bytes_=sum(r[1]-r[0]+1 for x in results for r in x['ranges'])
    if bytes_>plan['total_max_range_bytes']:raise ValueError('Unexpected acquisition size')
    result=dict(plan_sha256=EXPECTED_PLAN,scope=plan['scope'],train_objects=24,sealed_dev_objects=8,train_seconds=120.0,
                all_source_objects=600,complete_recorded_points=3599,range_bytes=bytes_,metadata_bytes=len(p.read_bytes()),
                train_actual_waveform_decoded=True,sealed_dev_waveforms_decoded=False,normalized_recordings_acquired=False,
                note='Neither material/environment/duplicate physical instance independence nor tactile controller calibration established. No actual renderer or model; train recordings require further independent source/content checks prior to training.',
                results=results)
    (ROOT/'pilot-receipt.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print('all complete',bytes_,flush=True)
if __name__=='__main__':main()
