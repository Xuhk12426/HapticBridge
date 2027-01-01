"""Recover exact smallest lab-only LARCO audio/acc calibration, no model."""
from pathlib import Path
import argparse,urllib.request,struct,hashlib,zlib,json,csv,subprocess
import numpy as np
import pyarrow.parquet as pq
import openpyxl
from concurrent.futures import ThreadPoolExecutor
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);args=p.parse_args()
ROOT=args.output.resolve()
repo=Path(__file__).resolve().parents[4]
if ROOT==repo or repo in ROOT.parents:raise SystemExit("Raw data must remain outside Git")
ROOT.mkdir(parents=True,exist_ok=True,mode=0o700)
archives={'audio.zip':(24451777246,24451719460,57688,'400bb0785bb49aba0f51bef9f38dd45d'),'vibrations.zip':(13523446744,13523243568,203078,'96effe8ea6e8a04e52f7b7935c052e08')}
central_pins={'audio.zip':'553b873bcb23a6e108973a9cc8a39d00eb786119084d196696b1e6d89d9d726d','vibrations.zip':'942bd74faeeaf6c08f83cbd0879af1d5229b41b6bceb4bf77aeca38a44a9aac7'}
cycle='wm_KUBO-1_KBWM8321_warm_fast-15_5'
def sha(x):return hashlib.sha256(x).hexdigest()
def get(key,a,b):
 size=archives[key][0];u='https://zenodo.org/api/records/18657997/files/'+key+'/content'
 with urllib.request.urlopen(urllib.request.Request(u,headers={'Range':f'bytes={a}-{b}'}),timeout=60) as r:
  if r.status!=206 or r.headers.get('Content-Range')!=f'bytes {a}-{b}/{size}':raise ValueError('Publisher range not confirmed')
  d=r.read(b-a+1)
 if len(d)!=b-a+1:raise ValueError('Truncated range')
 return d
allrows={}
for key,(size,a,n,md5) in archives.items():
 path=ROOT/(key+'.central')
 if path.exists():d=path.read_bytes()
 else:d=get(key,a,a+n-1);path.write_bytes(d);path.chmod(0o600)
 assert sha(d)==central_pins[key]
 i=0;rows=[]
 while i<len(d):
  f=struct.unpack_from('<4s6H3I5H2I',d,i);assert f[0]==b'PK\x01\x02';l,e,c=f[10:13];name=d[i+46:i+46+l].decode();crc,cs,us=f[7:10];off=f[-1];extra=d[i+46+l:i+46+l+e];j=0
  while j+4<=len(extra):
   tag,z=struct.unpack_from('<HH',extra,j);body=extra[j+4:j+4+z];j+=4+z
   if tag==1:
    k=0
    if us==0xffffffff:us=struct.unpack_from('<Q',body,k)[0];k+=8
    if cs==0xffffffff:cs=struct.unpack_from('<Q',body,k)[0];k+=8
    if off==0xffffffff:off=struct.unpack_from('<Q',body,k)[0];k+=8
  rows.append(dict(name=name,compressed=cs,size=us,offset=off,crc32=crc,method=f[4]));i+=46+l+e+c
 allrows[key]=rows
audio={p['name'].rsplit('/',1)[-1][:-5]:p for p in allrows['audio.zip'] if p['name'].endswith('.flac')}
acc={p['name'].rsplit('/',1)[-1][:-12]:p for p in allrows['vibrations.zip'] if p['name'].startswith('acc/laboratory/') and p['name'].endswith('_acc.parquet')}
pairs=[(audio[k]['compressed']+acc[k]['compressed'],k) for k in audio.keys()&acc.keys()]
assert len(pairs)==323 and min(pairs)[1]==cycle
print('metadata join',len(audio),len(acc),len(pairs),'smallest',min(pairs),flush=True)
def pick(key,name):return next(p for p in allrows[key] if p['name']==name)
targets=[('audio.zip',audio[cycle]),('vibrations.zip',acc[cycle]),('audio.zip',pick('audio.zip','aggregated_data_audio.csv')),
 ('audio.zip',pick('audio.zip','metadata.xlsx')),('audio.zip',pick('audio.zip','audio/washing_machine/KUBO-1_KBWM8321/WashingMachine_KUBO_KBWM8321_metadata.csv'))]
assert sum(r['compressed']+542 for _,r in targets)<16*1024*1024
def retrieve(task):
 key,r=task;a=r['offset'];b=a+542+r['compressed']-1;d=get(key,a,b)
 f=struct.unpack_from('<4s5H3I2H',d);assert f[0]==b'PK\x03\x04' and f[3]==r['method']
 n,e=f[-2:];off=30+n+e;assert off<=542 and d[30:30+n].decode()==r['name']
 q=zlib.decompress(d[off:off+r['compressed']],-15) if r['method']==8 else d[off:off+r['compressed']]
 assert len(q)==r['size'] and zlib.crc32(q)==r['crc32']
 dest=ROOT/'calibration'/r['name'];dest.parent.mkdir(parents=True,exist_ok=True,mode=0o700);dest.write_bytes(q);dest.chmod(0o600)
 print('verified',r['name'],len(q),flush=True)
 return dict(r,archive=key,sha256=sha(q),range=[a,b,sha(d)])
with ThreadPoolExecutor(max_workers=2) as pool:members=list(pool.map(retrieve,targets))
result=dict(doi='10.5281/zenodo.18657997',license='CC BY4.0 specific audio/vibrations archives',whole_archive_md5_verified=False,
            publisher_archive_md5={k:v[3] for k,v in archives.items()},central_sha256=central_pins,lab_audio_count=len(audio),lab_vibration_count=len(acc),exact_cycle_pairs=len(pairs),selected_cycle=cycle,members=members,
            range_bytes=sum(m['range'][1]-m['range'][0]+1 for m in members),scope='Smallest metadata-matched lab-only cycle, no household files; no actual renderer or model')
# Persist source receipt before analysis.
(ROOT/'calibration-receipt.json').write_text(json.dumps(result,indent=2)+'\n')
# Actual lab-only timestamped acceleration.
t=pq.read_table(ROOT/'calibration'/acc[cycle]['name']); ts=t['timestamp'].cast('int64').to_numpy();dt=np.diff(ts)/1e6
x=np.column_stack([t[k].to_numpy() for k in t.column_names[1:]])
result['accel']=dict(columns=t.column_names,rows=len(ts),utc_start=str(t['timestamp'][0].as_py()),utc_end=str(t['timestamp'][-1].as_py()),
 duration=(int(ts[-1])-int(ts[0]))/1e9,mean_rate_hz=1000*len(dt)/float(dt.sum()),median_interval_ms=float(np.median(dt)),max_gap_ms=float(dt.max()),nonincreasing=int((dt<=0).sum()),gaps_gt10ms=int((dt>10).sum()),gaps_gt50ms=int((dt>50).sum()),
 finite=bool(np.isfinite(x).all()),mean=x.mean(0).tolist(),ac_rms=np.sqrt(np.mean((x-x.mean(0))**2,0)).tolist())
# Audio header + full streaming PCM decode bounded in RAM.
ap=ROOT/'calibration'/audio[cycle]['name']
info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(ap)]))['streams'][0]
fs=int(info['sample_rate']);channels=int(info['channels']);total=0;sq=0.;peak=0.;clipped=0;finite=True
with subprocess.Popen(['ffmpeg','-v','error','-threads','1','-i',str(ap),'-map','0:a:0','-f','f32le','pipe:1'],stdout=subprocess.PIPE) as proc:
 while True:
  b=proc.stdout.read(1024*1024)
  if not b:break
  v=np.frombuffer(b,'<f4');total+=len(v);sq+=float(np.dot(v.astype(np.float64),v.astype(np.float64)));peak=max(peak,float(np.max(abs(v))));clipped+=int((np.abs(v)>=32767/32768).sum());finite=finite and bool(np.isfinite(v).all())
 if proc.wait()!=0:raise ValueError('FLAC decode failed')
result['audio']=dict(sample_rate_hz=fs,channels=channels,frames=total//channels,seconds=total/channels/fs,native_peak=peak,native_rms=(sq/total)**.5,finite=finite,full_scale_count=clipped)
# Metadata row only from publisher's lab audio summary.
with (ROOT/'calibration/aggregated_data_audio.csv').open() as f:
 r=csv.DictReader(f); matches=[x for x in r if any(cycle in str(v) for v in x.values())]
 fields=r.fieldnames
result['lab_audio_summary_fields']=fields
result['lab_audio_summary_match_count']=len(matches)
if len(matches)==1:
 # Record only directly relevant timing/geometry fields; no unrelated personnel fields.
 result['lab_audio_summary_timing']={k:v for k,v in matches[0].items() if any(q in k.lower() for q in ('time','date','duration','sample','cycle','file','device','brand','model','environment')) and 'user' not in k.lower()}
w=openpyxl.load_workbook(ROOT/'calibration/metadata.xlsx',read_only=True,data_only=True)
result['audio_sensor_metadata_note']='Physical sensor metadata extracted by separate larco_alignment.py; avoid irrelevant workbook contents in source-only receipts.'
(ROOT/'calibration-analysis.json').write_text(json.dumps(result,indent=2,default=str,allow_nan=False)+'\n')
print(json.dumps(result,indent=2,default=str,allow_nan=False))
