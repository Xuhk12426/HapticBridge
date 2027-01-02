import json,collections,hashlib,numpy as np,pathlib
D=pathlib.Path(__file__).resolve().parent/'output-transfer';r=json.load(open(D/'results.private.json'));rows=r['receipts'];by=collections.defaultdict(dict)
for x in rows:by[x['activity'],x['participant'],x['trial'],x['sensor']][x['kind']]=x
assert len(by)==60 and all(set(x)=={'identity','analytic_ratio','learned_tcn'} for x in by.values())
out={}
for k in ('analytic_ratio','learned_tcn'):
 parts=[]
 for i in range(5):
  tr=collections.defaultdict(list);lost=added=0
  for (a,p,t,s),x in by.items():
   u=x['identity']['correlations'][i];v=x[k]['correlations'][i]
   if u is not None and v is not None:tr[p,a,t].append(v-u)
   elif u is not None:lost+=1
   elif v is not None:added+=1
  pp=collections.defaultdict(list)
  for (p,a,t),v in tr.items():pp[p].append(float(np.mean(v)))
  z={str(p):float(np.mean(v)) for p,v in pp.items()};parts.append(dict(offset=(-.1,-.05,0,.05,.1)[i],paired_trial_groups=len(tr),paired_participant_macro=float(np.mean(list(z.values()))) if z else None,participant_deltas=z,positive_trials=int(sum(np.mean(v)>0 for v in tr.values())),negative_trials=int(sum(np.mean(v)<0 for v in tr.values())),lost_defined_sensor_views=lost,added_defined_sensor_views=added))
 out[k]=parts
p={'scope':'Paired actual renderer correlation differences only where both outputs defined, by physical trial and participant. Missing/constant output coverage separately counted. No precise temporal calibration or actuator claim. Positive-window activation and retention failed in main receipt.', 'comparisons':out}
(D/'paired-audit.sanitized.json').write_text(json.dumps(p,indent=2,sort_keys=True)+'\n');print(json.dumps(out,indent=2));print('sha',hashlib.sha256((D/'paired-audit.sanitized.json').read_bytes()).hexdigest())
