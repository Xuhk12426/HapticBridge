"""Numeric original-rate saturation audit on previously selected publisher speech windows only."""
import argparse,ast,csv,hashlib,json,subprocess
from pathlib import Path
import numpy as np

p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
a=p.parse_args();root=a.root
if a.output.exists():raise ValueError('Fresh private numeric output required')
receipt=json.loads((root/'RECEIPT.json').read_text())
listed={v['name']:v for v in receipt['files']}
metadata=(root/'binaural_recordings_ground_truth.csv').read_bytes()
if hashlib.md5(metadata).hexdigest()!=listed['binaural_recordings_ground_truth.csv']['publisher_md5']:raise ValueError('Metadata mismatch')
rows={r[0]:r for r in csv.reader(metadata.decode().splitlines()) if r and r[0].isdigit()}
out={'scope':'native rail and resampler overrange counts only; no normalization or clipping; not clean speech proof','files':{}}
for i in ('1','3','21'):
 name=f'trial_{i}.wav';path=root/name;data=path.read_bytes()
 if hashlib.md5(data).hexdigest()!=listed[name]['publisher_md5']:raise ValueError('File mismatch')
 row=rows[i]
 if row[2:4]!=['speech','idle']:raise ValueError('Unexpected author annotation')
 intervals=ast.literal_eval(row[5]);rec={}
 for rate in (44100,48000):
  raw=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-threads','1','-i',str(path),'-map','0:a:0','-ar',str(rate),'-c:a','pcm_f32le','-f','f32le','pipe:1'])
  y=np.frombuffer(raw,'<f4').reshape(-1,2)
  cuts=[y[round(s*rate):round(e*rate)] for s,e in intervals];v=np.concatenate(cuts,axis=0)
  rec[str(rate)]={'full_peak':float(np.abs(y).max()),'speech_peak':float(np.abs(v).max()),
   'full_over_unity_samples':int((np.abs(y)>1).sum()),'speech_over_unity_samples':int((np.abs(v)>1).sum()),
   'full_near_rail_samples':int((np.abs(y)>=.99999).sum()),'speech_near_rail_samples':int((np.abs(v)>=.99999).sum()),
   'speech_exact_unity_samples':int((np.abs(v)==1).sum()),
   'speech_total_channel_samples':v.size,'speech_peak_common_cap_to_0p95':min(1,.95/float(np.abs(v).max())),
   'intervals':[{'seconds':pair,'peak':float(np.abs(q).max()),'near_rail':int((np.abs(q)>=.99999).sum()),
                 'over_unity':int((np.abs(q)>1).sum())} for pair,q in zip(intervals,cuts)]}
 out['files'][name]=rec
with a.output.open('x') as f:json.dump(out,f,indent=2,allow_nan=False);f.write('\n')
