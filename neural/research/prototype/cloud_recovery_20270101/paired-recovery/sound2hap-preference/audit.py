"""Post-hoc sensitivity only, no renderer reruns/learning. Pair order uncertainty and spectral coverage."""
import pathlib,json,csv,hashlib,collections,itertools,numpy as np,sys
W=pathlib.Path.cwd();BASE=W/'paired-recovery/sound2hap-preference';O=BASE/'route-aware' if '--route' in sys.argv else BASE;D=W/'n3-sound2hap-nc';plan=json.loads((O/'plan.private.json').read_bytes());assert len(plan['selected'])==17
rows=[];cases=[]
for x in plan['selected']:
 h=hashlib.sha256(x['family'].encode()).hexdigest();p=O/'receipts'/(h+'.json')
 if not p.exists():raise RuntimeError('Wait for exact panel')
 r=json.loads(p.read_bytes())['row'];assert r['category']==x['category'];cases.append(r)
 if O!=BASE:
  old=json.loads((BASE/'receipts'/(h+'.json')).read_bytes())['row'];assert all(r.get(k)==old.get(k) for k in ('category','status','pcm_sha256','evidence_sha256','reference_sha256','candidate_descriptors','source_sha256'))
 rel='train' if x['split']=='train' else 'expansion-train/batch-%02d'%x['acquisition_batch']
 with (D/'private-labels'/rel/'ratings.csv').open() as f:ratings={a['algorithm']:[float(a['rating_1']),float(a['rating_2'])] for a in csv.DictReader(f) if a['audio_id']==x['id']}
 for v in r['pairs']:
  a,b=v['preferred'],v['other'];perm=min(ratings[a])-max(ratings[b]);coverage=min(r['candidate_descriptors'][k]['coverage'] for k in (a,b));rows.append(dict(consistent=v['consistent'],permutation_invariant=perm>0,permutation_margin10=perm>=10,both_majority_inband=coverage>=.5,coverage=coverage,eligible='identity_margin'in v,identity_correct=v.get('identity_correct',False),safe=v.get('n_safe_improving_policies',0)>0))
summary={'scope':'Post hoc sensitivity, not new acceptance or selection: anonymous index robustness and majority band-coverage.'}
for name,filter in [('same_sign',lambda x:x['consistent']),('permutation_invariant',lambda x:x['permutation_invariant']),('perm_margin10',lambda x:x['permutation_margin10']),('same_sign_majority_inband',lambda x:x['consistent'] and x['both_majority_inband']),('perm_invariant_majority_inband',lambda x:x['permutation_invariant'] and x['both_majority_inband'])]:
 a=[v for v in rows if filter(v)];b=[v for v in a if v['eligible']];summary[name]=dict(pairs=len(a),eligible=len(b),identity_correct=sum(v['identity_correct'] for v in b),safe=sum(v['safe'] for v in b))
summary['baseline_reproduced_exact']=O!=BASE
for pol in plan['policies']:
 if pol=='identity':continue
 v=[r['policies'][pol] for r in cases if r.get('identity_equal')];non=[z for z in v if not z['pcm_equal']];bad=collections.Counter();shape_delta=[]
 for r in cases:
  if not r.get('identity_equal'):continue
  z=r['policies'][pol];g=z['guard'];a=r['policies']['identity']['descriptor'];b=z['descriptor']
  if a and b:shape_delta.append(float(np.abs(np.array(a['shape'])-b['shape']).sum()))
  if g['active'] and g['strict_retained']/g['active']<.9:bad['strict_retention']+=1
  if g['quiet'] and g['quiet_strict_retained']/g['quiet']<.9:bad['quiet_retention']+=1
  if g['missed_nonzero'] or g['new_nonzero']:bad['any_nonzero_support_change']+=1
  if g['energy_ratio'] is None or not .9<=g['energy_ratio']<=1.1:bad['energy_ratio']+=1
  if g['onsets']!=g['onset_within_5ms']:bad['onset']+=1
 summary.setdefault('policy_failure_modes',{})[pol]={'nonidentity':len(non),'failure_sources':dict(bad),'shape_L1_shift_quantiles':np.quantile(shape_delta,[0,.5,1]).tolist() if shape_delta else None}
(O/'audit.sanitized.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2))
