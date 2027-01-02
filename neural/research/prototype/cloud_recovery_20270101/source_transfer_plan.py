"""Freeze broad train-only source-transfer learning roster independent of diagnostic outcomes."""
from pathlib import Path
import sys,json,hashlib
from collections import Counter
W=Path.cwd()
sys.path.insert(0,str(W/'HapticBridge/neural/research/prototype'))
from on_demand_curriculum import SourceBank, canonical, digest
from recording_deck_curriculum import recording_identity
roster=json.loads((W/'paired-recovery/roster400.private.json').read_bytes())
base=[W/'handoff-input/expanded-first'/f'{n}.json' for n in ('legacy','libri','dnr-speech','effects','music')]
base_by={digest(p.read_bytes()):p for p in base}
base=[base_by[h] for h in roster['binding']['base_index_sha256']]
adds=[W/'speech-expansion/dnr_speech_index.train-delta-ordered.json',W/'effects-work/hb-effects-train-addon-500plus-20270101.json',W/'music-expansion-2/ragtime-bank-train-only-restored.json']
cand=W/'fsd-dx290-candidate-index.json'
assert digest(cand.read_bytes())=='8176942983d2bec0a44c66137402bf58cda919f0d89d8aa143cf2c79f3304c8b'
bank=SourceBank.from_indexes([*base,*adds,cand],cache_bytes=0)
# All old IDs from exact original roster400 are already recovered/hash-verified.
pool={r:[] for r in ('old-dx','new-dx','effects','music')}
for role in ('speech','effects','music'):
 ids={x['id'] for x in roster['slots'] if x['role']==role}
 pool['old-dx' if role=='speech' else role]=[bank.by_id[i] for i in ids]
pool['new-dx']=[bank.by_id[x['id']] for x in json.loads(cand.read_bytes())['records']]
assert all(x.split=='train' and x.path.is_file() for rs in pool.values() for x in rs)
seed=2027010131
def key(*x):return digest(canonical([seed,*x]))
# This is a distinct learning population, not the just-exposed diagnostic.
prior_plan=json.loads((W/'paired-recovery/conditional-plan.private.json').read_bytes())
forbidden={z[k] for z in prior_plan['rows'] for k in ('dx_id','retained_id')}
for role in pool:
 pool[role]=[x for x in pool[role] if x.id not in forbidden]
used_dx=set();dx_count=Counter();used_ret=set();ret_count=Counter();rows=[]
for i in range(240):
 role='music' if i%5==4 else 'effects'
 domain='old-dx' if i%2==0 else 'new-dx'
 avail=[x for x in pool[role] if recording_identity(x) not in used_ret]
 if not avail:raise ValueError('insufficient distinct retained originals')
 ret=min(avail,key=lambda x:(ret_count[bank.leakage_component[x.id]],key('retained',role,i,x.id)))
 choices=[x for x in pool[domain] if recording_identity(x) not in used_dx and bank.leakage_component[x.id]!=bank.leakage_component[ret.id]]
 if not choices:raise ValueError('insufficient distinct speech originals')
 dx=min(choices,key=lambda x:(dx_count[bank.leakage_component[x.id]],key('dx',role,i,x.id)))
 used_ret.add(recording_identity(ret));ret_count[bank.leakage_component[ret.id]]+=1;used_dx.add(recording_identity(dx));dx_count[bank.leakage_component[dx.id]]+=1
 rows.append(dict(index=i,stage=role,domain=domain,dx_id=dx.id,dx_sha=dx.sha256,dx_group=bank.leakage_component[dx.id],
 retained_id=ret.id,retained_sha=ret.sha256,retained_group=bank.leakage_component[ret.id]))
assert len(rows)==240 and not forbidden.intersection({z[k] for z in rows for k in ('dx_id','retained_id')})
plan=dict(scope='bounded corrective source-transfer mechanism learning; Phase1 gate remains failed; no curriculum advancement',
 seed=seed,index_sha256=[x['sha256'] for x in bank.indexes],candidate_index_sha256=digest(cand.read_bytes()),
 roster_sha256=digest((W/'paired-recovery/roster400.private.json').read_bytes()),diagnostic_plan_sha256=digest((W/'paired-recovery/conditional-plan.private.json').read_bytes()),
 parent_sha256='d24c0d78005c8f817bc58df237bc7fedc08f1ab67c998d107b3f7d5a9cd180b9',
 rows=rows,attempt_horizon=240,first_evaluation_successful_updates=200,calibration_indices=[*range(10),14,19],
 design='two-source natural additive diagnostic, exact shared stems d,p,d+p, identical isolated replay and mixture reconstruction per arm, only selected source-transfer auxiliary differs. Fixed source pairing, 4:1 FX:MX, alternate old/new speech; never replace from model result. No geometry remaster/amplification, preserve current stage gates. Ordinary geometry failures shared across arms, integrity fatal.')
p=W/'paired-recovery/source-transfer-learning-plan.private.json';p.write_bytes(canonical(plan));p.chmod(0o600)
print('frozen',len(rows),'DX groups',len(dx_count),'FX/MX groups',len(ret_count),'hash',digest(p.read_bytes()))
