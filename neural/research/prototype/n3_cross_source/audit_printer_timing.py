"""Verify decoded PCM lengths, acceleration timestamp cadence, and gap limits.
Only train recordings. Does not read sealed waveforms or adjust time alignment.
"""
import json, os, pathlib, subprocess
import numpy as np
r=pathlib.Path(os.environ['HB_N3_DATA_ROOT'])/'n3-printer/train'
rows=[]
for p in sorted(r.rglob('*.mp3')):
 c=next(p.parent.glob('*.csv'));a=np.loadtxt(c,delimiter=',',skiprows=1)
 data=subprocess.run(['ffmpeg','-v','error','-threads','1','-i',str(p),'-f','s16le','-'],check=True,capture_output=True).stdout
 n=len(data)//2;t=a[:,0]*.001;y=np.frombuffer(data,dtype='<i2').astype(np.float32)/32768
 rows.append({'file':p.name,'decoded_pcm_samples':n,'decoded_seconds_44100':n/44100,'acceleration_span_seconds':float(t[-1]-t[0]),'rate_hz':float((len(a)-1)/(t[-1]-t[0])),'first_timestamp_seconds':float(t[0]),'last_timestamp_seconds':float(t[-1]),'timestamp_gap_quantiles_seconds':np.percentile(np.diff(t),[0,1,50,99,100]).tolist(),'pcm_peak':float(np.max(np.abs(y))),'pcm_rms':float(np.sqrt(np.mean(y*y))),'acceleration_channel_rms':float(np.sqrt(np.mean(a[:,1:]**2)))})
print(json.dumps(rows,indent=2))
