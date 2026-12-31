#!/usr/bin/env python3
"""Verify pinned exact recordings; no training and no personal media output."""
import os
os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
import pathlib,json,hashlib,subprocess,numpy as np,pyarrow.parquet as pq
root=pathlib.Path(__file__).resolve().parent
manifest=json.loads((root/'manifest.json').read_text()); meta={r['path']:r for r in manifest['files']}
def read_audio(path,channels):
 p=subprocess.check_output(['ffprobe','-v','error','-select_streams','a:0','-show_entries','stream=sample_rate,channels,duration_ts,time_base','-of','json',str(path)])
 m=json.loads(p)['streams'][0]; assert int(m['channels'])==channels and int(m['sample_rate'])==44100 and m['time_base']=='1/44100'
 pcm=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-threads','1','-i',str(path),'-f','s16le','-acodec','pcm_s16le','-']),dtype='<i2').reshape(-1,channels)
 assert len(pcm)==int(m['duration_ts'])
 return {'channels':channels,'sample_rate_hz':44100,'samples':len(pcm),'duration_s':len(pcm)/44100,'nonzero_samples':int(np.count_nonzero(pcm)),'max_abs_pcm16':int(np.max(np.abs(pcm.astype(np.int32))))},pcm

def read_sensor(path,columns):
 table=pq.read_table(path,use_threads=False);assert table.schema.names==columns
 t=table['time_ns'].to_numpy();assert t.dtype==np.int64 and len(t)>1 and np.all(np.diff(t)>0)
 vals=np.column_stack([table[c].to_numpy() for c in columns[1:]])
 assert np.isfinite(vals).all()
 dt=np.diff(t)*1e-6
 r=dict(columns=columns,rows=len(t),first_ns=int(t[0]),last_ns=int(t[-1]),effective_row_rate_hz=(len(t)-1)/(t[-1]-t[0])*1e9,dt_ms_percentiles=[float(x) for x in np.percentile(dt,[0,1,50,99,100])],changed_value_counts=[int(x) for x in np.count_nonzero(np.diff(vals,axis=0),axis=0)])
 return r,t,vals
rows=[]; incomplete=[]
for s in manifest['scenes']:
 fs={k:root/'data'/v for k,v in s['files'].items()}
 if not all(p.exists() for p in fs.values()):
  incomplete.append(s['key']);continue
 for k,p in fs.items():
  b=p.read_bytes();m=meta[s['files'][k]];assert len(b)==m['size'] and hashlib.sha256(b).hexdigest()==m['lfs']['oid']
 audio,a=read_audio(fs['audio'],1);raw,r=read_audio(fs['raw_audio'],2);assert len(a)==len(r)
 accel,ta,va=read_sensor(fs['accel'],['time_ns','X','Y','Z']);force,tf,vf=read_sensor(fs['force'],['time_ns','force']);position,tp,vp=read_sensor(fs['position'],['time_ns','X','Y'])
 assert np.array_equal(ta,tf)
 # 20ms time-binned energy correlation is a diagnostic, NOT offset ground truth. Avoid DC/gravity dominance by local differencing.
 dt=.02; bins=int(min(audio['duration_s'],ta[-1]*1e-9)/dt); n=882
 ea=np.sqrt(np.mean((a[:bins*n,0].astype(float).reshape(bins,n)/32768)**2,axis=1))
 bi=np.floor(ta[1:]*1e-9/dt).astype(int); de=np.sum(np.diff(va.astype(float),axis=0)**2,axis=1)
 ev=np.sqrt(np.bincount(bi,weights=de,minlength=bins)[:bins]/np.maximum(1,np.bincount(bi,minlength=bins)[:bins]))
 def corr(k):
  ii=ea[max(0,-k):min(bins,bins-k)];jj=ev[max(0,k):min(bins,bins+k)]
  return float(np.corrcoef(ii,jj)[0,1]) if ii.std()>0 and jj.std()>0 else 0.
 lag=max(range(-5,6),key=lambda k:corr(k));
 rows.append(dict(**s, audio=audio,raw_audio=raw,accel=accel,force=force,position=position, accel_force_timestamps_identical=True,accel_last_minus_audio_end_ms=ta[-1]*1e-6-audio['duration_s']*1000,position_last_minus_audio_end_ms=tp[-1]*1e-6-audio['duration_s']*1000,energy_corr_20ms_diagnostic={'zero_lag':corr(0),'best_lag_ms':lag*20,'best_corr':corr(lag)}))
 print('decoded',s['key'], 'a/force row Hz',round(accel['effective_row_rate_hz']), 'position Hz',round(position['effective_row_rate_hz']), 'accel/audio tail ms',round(rows[-1]['accel_last_minus_audio_end_ms'],2),flush=True)
summary={'repo':manifest['repo'],'revision':manifest['revision'],'license':manifest['license'],'complete_scenes':len(rows),'incomplete':incomplete,'rows':rows,'limits':['Raw L/R channels are contact+machine reference and machine noise, not spatial stereo.','Force converter nominal 80 Hz; output rows duplicate force values.','Accel timestamps represent received serial records, not necessarily hardware conversions; report empirical row clock, not asserted uniform sampling.','Clock synchronization described by authors is a shared timestamp reference, not a measured guarantee of audio/mechanical sample alignment. Tail differences and envelope correlation are diagnostics, not alignment proof.','No controller, grip, authored tactile waveform or perceived fidelity labels.']}
(root/'verification_receipt.json').write_text(json.dumps(summary,indent=2,allow_nan=False))
print('verified complete scenes',len(rows),'remaining',len(incomplete))
