"""Lab-only nominal coarse audio-vibration correspondence; no renderer/model."""
import argparse,json,subprocess
from pathlib import Path
import numpy as np
import pyarrow.parquet as pq
import openpyxl
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);a=p.parse_args();R=a.root
d=json.loads((R/'calibration-analysis.json').read_text())
cycle=d['selected_cycle'];aa=next(r for r in d['members'] if r['name'].endswith('.flac'));av=next(r for r in d['members'] if r['name'].endswith('.parquet'))
audiopath=R/'calibration'/aa['name'];accpath=R/'calibration'/av['name']
import hashlib
for path,m in ((audiopath,aa),(accpath,av)):assert hashlib.sha256(path.read_bytes()).hexdigest()==m['sha256']
# Fixed one-second non-overlap windows on nominal audio aggregate start.
rate=d['audio']['sample_rate_hz'];n=d['audio']['frames']//rate
samples=[]
with subprocess.Popen(['ffmpeg','-v','error','-threads','1','-i',str(audiopath),'-map','0:a:0','-f','f32le','pipe:1'],stdout=subprocess.PIPE) as proc:
 for i in range(n):
  b=proc.stdout.read(rate*4);assert len(b)==rate*4
  q=np.frombuffer(b,'<f4').astype(np.float64);samples.append(float(np.sqrt(np.mean((q-q.mean())**2))))
 # consume trailing incomplete window to avoid SIGPIPE; no scoring
 proc.stdout.read();assert proc.wait()==0
audio=np.array(samples)
t=pq.read_table(accpath);ts=t['timestamp'].cast('int64').to_numpy()
epoch=np.datetime64(d['lab_audio_summary_timing']['timestamp'].replace('Z',''),'ns').astype(np.int64)
secs=(ts-int(epoch))/1e9
x=np.column_stack([t[k].to_numpy() for k in t.column_names[1:]])
# Timestamp resolution of audio summary is one second, no FLAC absolute timestamp
# and no independently established sensor clocks. Fixed nominal alignment and
# +/-1 second sensitivity, not optimizing lag or shifting targets.
def describe(shift):
 values=[];ids=[]
 for i in range(n):
  lo=np.searchsorted(secs,i+shift);hi=np.searchsorted(secs,i+1+shift)
  if lo==hi or secs[lo]-(i+shift)>.010 or (i+1+shift)-secs[hi-1]>.010 or np.diff(secs[lo:hi]).max(initial=0)>.010:
   continue
  v=x[lo:hi];v=v-v.mean(0);values.append(np.sqrt(np.mean(v.reshape(len(v),3,3)**2,axis=(0,2))));ids.append(i)
 acc=np.array(values);sound=audio[ids]
 return dict(usable_windows=len(ids),total_complete_audio_windows=n,nominal_shift_seconds=shift,correlation_by_back_side_top=[float(np.corrcoef(sound,acc[:,j])[0,1]) for j in range(3)],audio_rms_range=[float(sound.min()),float(sound.max())],accel_rms_ranges=[[float(acc[:,j].min()),float(acc[:,j].max())] for j in range(3)])
meta=openpyxl.load_workbook(R/'calibration/metadata.xlsx',read_only=True,data_only=True)
rows=[]
for sheet in meta:
 allr=list(sheet.iter_rows(values_only=True))
 for i,r in enumerate(allr):
  if any(v and 'Accelerometer data' in str(v) for v in r):rows.extend(allr[i:i+9])
  if any(v and 'Audio data' in str(v) for v in r):rows.append(r)
out=dict(scope='Nominal whole-second audio aggregate start, acceleration UTC timestamps. FLAC has no absolute timestamp tag; full-cycle durations differ .180747s, accelerometer begins +.104461s relative to rounded audio summary. No independently calibrated sensor clock or propagation lag. One-second AC RMS only, exclude >10ms sensor gaps, fixed nominal/±1s sensitivity, not a learned lag or exact 5ms target. Contact pickup is structurally coupled rather than airborne.',
         audio_sensor_and_accelerometer_metadata=rows,modalities={'audio':'AKG C411 contact pickup side appliance, induced voltage, 11025 Hz mono PCM16 FLAC','accel':'back/side/top three axes in g, nominal 200Hz, actual irregular sampling'},
         audio_summary_timestamp=d['lab_audio_summary_timing']['timestamp'],audio_first_frame_absolute_timestamp_verified=False,
         accel_first_relative_to_summary=float(secs[0]),accel_last_relative_to_summary=float(secs[-1]),audio_duration_seconds=d['audio']['seconds'],
         results=[describe(0),describe(-1),describe(1)])
(R/'alignment.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n');print(json.dumps(out,indent=2))
