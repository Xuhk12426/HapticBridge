"""Independent numeric audit of completed native receipts; no waveform decoding or rerender. Scope counts and alignment caveats."""
from pathlib import Path
import json,collections,hashlib,numpy as np
D=Path(__file__).resolve().parent;p=json.loads((D/'plan.private.json').read_bytes());assert len(p['chosen'])==6
rows=[]
for f in sorted((D/'receipts').glob('*.json')):
 r=json.loads(f.read_bytes());assert r['plan_sha256']==hashlib.sha256((D/'plan.private.json').read_bytes()).hexdigest();rows.append(r['record'])
assert len(rows)==30 and len({r['trial_hash'] for r in rows})==6 and len({r['subject_hash'] for r in rows})==3
valid=[r for r in rows if r.get('identity_equal')];active=[r for r in valid if r['reference_threshold_active_hops']>0]
def quant(x):return np.quantile(x,[0,.5,1]).tolist() if x else None
summary=dict(scope='Post hoc sensitivity/diagnostic. Same trials grouped, not 30 independent trials; same room/mechanism. Threshold-active subset reported separate from all rows; no waveform target.',per_sensor={})
for i in range(1,6):
 z=[r for r in valid if r['sensor']==i];summary['per_sensor'][str(i)]=dict(valid_rows=len(z),active_rows=sum(r['reference_threshold_active_hops']>0 for r in z),threshold_active_hops=sum(r['reference_threshold_active_hops'] for r in z),quiet_active_hops=sum(r['quiet_reference_active_hops'] for r in z),duration_difference_quantiles=quant([r['duration_difference_s'] for r in z]),native_audioRMS_quantiles=quant([r['native_audio_rms'] for r in z]),sensor20_240Hz_coverage_quantiles=quant([r['sensor_spectrum']['coverage'] for r in z if r['sensor_spectrum']]))
for name,records in [('all_valid',valid),('threshold_active_only',active)]:
 summary[name]={}
 for width in ('0.1','0.25'):
  width_result={}
  for off in ('-0.1','0','0.1'):
   by=collections.defaultdict(list);diff=collections.defaultdict(list)
   for r in records:
    z=r['coarse'][width]['offsets'][off];a=z['audio_acceleration_spearman'];b=z['renderer_acceleration_spearman'];
    if a is not None and b is not None:by[r['trial_hash']].append((a,b,b-a));
    if off=='0' and z['sensor_peak_window_time'] is not None and r['coarse'][width]['audio_peak_window_time'] is not None:diff[r['trial_hash']].append(abs(z['sensor_peak_window_time']-r['coarse'][width]['audio_peak_window_time']))
   means=[np.mean(v,axis=0).tolist() for v in by.values()];width_result[off]={'paired_trial_groups':len(by),'paired_sensor_rows':sum(map(len,by.values())),'trial_macro_median_audio_renderer_delta':np.median(means,axis=0).tolist() if means else None,'positive_renderer_delta_trial_groups':sum(z[2]>0 for z in means),'absolute_coarse_peak_time_difference_trial_macro_quantiles':quant([float(np.mean(v)) for v in diff.values()])}
  summary[name][width]=width_result
summary['all_mono_output_LR_equal']=all(r['native_mono_output_LR_equal'] for r in valid)
summary['all_member_hashes_reverified']=all(hashlib.sha256((D/f'13_place-plate_multisensor-{i}.hdf5').read_bytes()).hexdigest()==h for i,h in p['member_sha256'].items())
(D/'audit.sanitized.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2))
