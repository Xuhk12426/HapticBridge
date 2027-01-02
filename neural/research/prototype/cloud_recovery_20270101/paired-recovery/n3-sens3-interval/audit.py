import json,pathlib,hashlib,numpy as np
W=pathlib.Path.cwd();D=pathlib.Path(__file__).resolve().parent;S=D.parent/'n3-sens3-paired';H=lambda b:hashlib.sha256(b).hexdigest();p=json.loads((D/'plan.private.json').read_bytes());rr=json.loads((D/'target-receipts.private.json').read_bytes());assert H((D/'plan.private.json').read_bytes())=='c520f6260c3b3f47e34d8c0bfb4a21897e2bec4f59f028683def25d96670c0be';source=json.loads((S/'event-audit.private.json').read_bytes());assert len(rr)==len(source['rows'])==80
# Verify all positive positions come from sensor-only peak times; every low proxy from actual fixed sensor measurement thresholds, no audio renderer used for selection.
for q,x in zip(rr,p['rows']):
 assert all(q[k]==x[k] for k in x);key=f'Material{x["material"]}-{x["participant"]}';v=np.load(S/'evidence'/f'{key}.npz',allow_pickle=False);positive=[b for b in q['target_bags'] if b['positive']];assert len(positive)==3
 for b,t in zip(positive,x['sensor_force_times']):assert b['sensor_time']==t and b['lo']==round((p['ratio']*t+p['offset'])*200)-20 and b['hi']==b['lo']+40
 f=p['floor'][x['participant']];log5=.5*np.log(np.maximum(v['bands'].sum(-1),1e-16));low=(v['force'].max(1)<f['force_low'])&(log5.max(1)<f['acc_low']);expect=[(int(e)-45,int(e)-5) for e in v['ends'][low] if not any(int(e)-45<b['hi'] and int(e)-5>b['lo'] for b in positive)];actual=[(b['lo'],b['hi']) for b in q['target_bags'] if not b['positive']];assert expect==actual
# Direct independent recomputation of every amplitude in four fixed sessions. No vectorization or extraction import.
chosen=[]
for split in ('fit','dev'):
 chosen+=sorted([q for q in rr if q['split']==split and q['participant']=='Participant1'],key=lambda q:H(f'interval-audit:{q["material"]}'.encode()))[:2]
checks=[]
for q in chosen:
 m,s=q['material'],q['participant'];key=f'Material{m}-{s}';meta=json.loads((S/'evidence'/f'{key}.json').read_bytes());a=W/'n3-sens3-nc/source'/f'Material{m}'/'Tapping_Hardness'/s/'accelerations.csv';assert H(a.read_bytes())==meta['raw_sha']['accelerations.csv'];acc=np.loadtxt(a,delimiter=',');errs=[]
 for b in q['target_bags']:
  if b['positive']:lo=b['sensor_time']-.1;hi=b['sensor_time']+.1
  else:lo=(b['lo']/200-.1-p['offset'])/p['ratio'];hi=(b['hi']/200+.1-p['offset'])/p['ratio']
  i=max(0,round(lo*10000));j=min(len(acc),round(hi*10000));win=np.hanning(500);vals=[]
  for k in range(i,j-499,100):
   x=acc[k:k+500].copy();x-=x.mean(0);spec=np.fft.rfft(x*win[:,None],axis=0);fr=np.fft.rfftfreq(500,1/10000);vals.append(float((abs(spec[(fr>=20)&(fr<240)])**2).sum()*2/(500*np.sum(win*win)*3)))
  got=.5*np.log(max(max(vals),1e-16));err=abs(got-b['source_target_log_rms']);assert err<1e-12;errs.append(err)
 checks.append(dict(material=m,participant=s,split=q['split'],bags=len(errs),max_abs_log_amplitude_error=max(errs)))
# Verify control labels shift and exactly same bag count. No dev row in control permutation.
w=json.loads((D/'wrong-time.private.json').read_bytes());assert len(w)==60
for x in w:
 q=next(q for q in rr if q['material']==x['material'] and q['participant']==x['participant']);assert q['split']=='fit';y=np.array([b['positive'] for b in q['target_bags']]);assert len(y)==x['bags'] and int(np.sum(y!=y[np.roll(np.arange(len(y)),x['rotation'])]))==x['labels_changed']
res=dict(all_pass=True,all_80_sensor_only_bag_positions_verified=True,amplitude_recomputed=checks,wrong_time_permutations_verified=60);(D/'audit.sanitized.json').write_text(json.dumps(res,indent=2)+'\n');print(res)
