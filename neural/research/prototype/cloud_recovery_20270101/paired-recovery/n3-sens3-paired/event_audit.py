"""Extend the previous fixed top-three high-force audit to every authorized train material; no training or target relabeling."""
import pathlib,json,hashlib,collections,numpy as np
from scipy.signal import find_peaks
W=pathlib.Path.cwd();D=pathlib.Path(__file__).resolve().parent;H=lambda b:hashlib.sha256(b).hexdigest();P=D/'plan.private.json';p=json.loads(P.read_bytes());assert H(P.read_bytes())=='ab7bb05bbfad20cc2b31f629bc69c96498f8e626a0868d6cfb80f7ce27ebc21b'
# Prior registered physical peak selection and corroboration from clock_check.py; no threshold adapted to model outcomes.
def peaks(x):
 idx,_=find_peaks(x,distance=40,prominence=max(x)*.02);ii=np.array(sorted(sorted(idx,key=lambda k:x[k],reverse=True)[:3]),dtype=int);return (ii+.5)*.005,x[ii]
rows=[]
for q in p['rows']:
 m,s=q['material'],q['participant'];d=W/'n3-sens3-nc/source'/f'Material{m}'/'Tapping_Hardness'/s;key=f'Material{m}-{s}';r=json.loads((D/'evidence'/f'{key}.json').read_bytes());f=D/'evidence'/f'{key}.npz';assert H(f.read_bytes())==r['npz_sha'];v=np.load(f,allow_pickle=False)
 for n in ('accelerations.csv','forces.csv'):assert H((d/n).read_bytes())==r['raw_sha'][n]
 force=np.loadtxt(d/'forces.csv',delimiter=',');acc=np.loadtxt(d/'accelerations.csv',delimiter=',');fo=np.linalg.norm(force[:,:3],axis=1).reshape(-1,50).max(1);ac=np.sqrt(np.mean(np.diff(acc,axis=0,prepend=acc[:1]).reshape(-1,50,3)**2,axis=(1,2)))
 at,av=peaks(v['native']);ft,fv=peaks(fo);ct,cv=peaks(ac)
 valid=len(at)==len(ft)==len(ct)==3 and np.min(fv)>=1.5 and np.max(abs(ct-ft))<=.025
 row=dict(material=m,participant=s,split=q['split'],sensor_top3_agree=bool(valid),events=[])
 if valid:
  for k,(a,ar,ftk,fpk,ctk,cpk) in enumerate(zip(at,av,ft,fv,ct,cv)):
   t=p['clock_ratio']*ftk+p['clock_offset'];match=abs(a-t)<=.1;lo=max(0,int(np.floor((t-.1)*200)));hi=min(len(v['digital']),int(np.ceil((t+.1)*200)));assert hi>lo
   row['events'].append(dict(sensor_force_time=float(ftk),sensor_accel_time=float(ctk),force_peak=float(fpk),accel_diff_peak=float(cpk),audio_matched_peak_time=float(a),alignment_residual_s=float(a-t),acoustically_supported=bool(match),native_audio_peak_rms=float(ar),quiet=bool(10**(-70/20)<=ar<=10**(-35/20)),actual_renderer_nonzero=bool(np.any(v['digital'][lo:hi]>0)),digital_peak_rms=float(np.max(v['digital'][lo:hi]))))
 rows.append(row)
 print(key,len(row['events']),flush=True)
def counts(rs):
 ev=[x for r in rs for x in r['events']];co=[x for x in ev if x['acoustically_supported']];g={r['material'] for r in rs if any(x['acoustically_supported'] for x in r['events'])}
 return dict(materials=len({r['material'] for r in rs}),sessions=len(rs),sensor_corroborated_sessions=sum(r['sensor_top3_agree'] for r in rs),sensor_corroborated_events=len(ev),clock_supported_events=len(co),clock_supported_materials=len(g),clock_supported_quiet=sum(x['quiet'] for x in co),clock_supported_renderer_silent=sum(not x['actual_renderer_nonzero'] for x in co),clock_supported_quiet_silent=sum(x['quiet'] and not x['actual_renderer_nonzero'] for x in co))
result=dict(scope='Prior fixed high-force top-three (>=1.5N, force-accel peaks <=25ms) repeated over 80 actual train sessions; audio peak chronological agreement within shared clock ±100ms; no target relabeling, no gain. Sensor event not calibrated percept.',prior_clock_receipt_sha=H((W/'n3-nc-recovery-archives/clock-check-train.json').read_bytes()),result={k:counts([r for r in rows if r['split']==k]) for k in ('fit','dev')},rows=rows);(D/'event-audit.private.json').write_text(json.dumps(result,indent=2)+'\n');print('COMPLETE',result['result'],flush=True)
