"""Training-only QA and nominal exposure audit; no audio decode/model inference."""
from pathlib import Path
import json,collections,math,io,hashlib
import numpy as np
import argparse
from on_demand_curriculum import SourceBank, _records, _split
from recording_deck_curriculum import RecordingDeckSourceBank,recording_identity
from continue_expanded_curriculum import corpus_identity,exposure_keys,conservative_components,validate_expansions,history_check
import torch

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--base-index",type=Path,action="append",required=True)
parser.add_argument("--train-index",type=Path,action="append",default=[])
parser.add_argument("--checkpoint",type=Path,required=True)
parser.add_argument("--checkpoint-sha256",required=True)
parser.add_argument("--out",type=Path,required=True)
parser.add_argument("--budget",type=int,action="append",default=None)
a=parser.parse_args()
budgets=a.budget or [800,1440]
if not all(n>0 for n in budgets):raise ValueError("Positive nominal budgets required")
ps=[*a.base_index,*a.train_index]
extension_hashes=validate_expansions(a.train_index)
b=a.checkpoint.read_bytes()
if hashlib.sha256(b).hexdigest()!=a.checkpoint_sha256:raise ValueError("Exact checkpoint SHA required")
z=torch.load(io.BytesIO(b),map_location="cpu",weights_only=True)
cfg=z["config"]
if cfg.get("phase")!=1 or cfg.get("stage") not in ("n1","n2") or z["step"]<=0 or z["evaluations"][-1]["step"]!=z["step"]:
    raise ValueError("Require an original evaluated Phase-1 checkpoint")
bank=SourceBank.from_indexes(ps)
expected=cfg["index_sha256"]+extension_hashes
if [i["sha256"] for i in bank.indexes]!=expected:raise ValueError("Exact ordered index hashes required")
raw={}
for p,want in zip(ps,expected):
 content,r=_records(p)
 if hashlib.sha256(content).hexdigest()!=want:raise ValueError("Index byte drift")
 for x in r:
  if _split(x['split'])=='train':
   if x["id"] in raw:raise ValueError("Duplicate source ID")
   raw[x['id']]=x
rows=[r for r in bank.rows if r.split=='train']
if len(raw)!=len(rows):raise ValueError("Training metadata row mismatch")
def db(x):return 20*math.log10(x) if isinstance(x,(int,float)) and math.isfinite(x) and x>0 else None
def bin_(val):
 if val is None:return 'unknown'
 return '<-45' if val<-45 else '-45..-35' if val<-35 else '-35..-25' if val<-25 else '-25..-15' if val<-15 else '>=-15'
def qstat(vals):
 a=np.asarray([v for v in vals if v is not None])
 return {'known':len(a),'min':float(a.min()),'p10':float(np.percentile(a,10)),'median':float(np.median(a)),'p90':float(np.percentile(a,90)),'max':float(a.max())} if len(a) else {'known':0}
def qa(r,field='rms'):
 return db(raw[r.id].get('qa',{}).get(field))
def summarize(rr):
 rr=list(rr); vals=[qa(r) for r in rr]
 return {'records_or_draws':len(rr),'unique_source_ids':len({r.id for r in rr}),'unique_recording_keys':len({recording_identity(r) for r in rr}),'sampling_family_components':len({bank.component[r.id] for r in rr}),'conservative_components':len({cons[r.id] for r in rr}),
         'original_index_interval_seconds':sum(r.seconds for r in {r.id:r for r in rr}.values()),'rms_dbfs':qstat(vals),'peak_dbfs':qstat([qa(r,'peak') for r in rr]),'rms_strata':dict(collections.Counter(bin_(v) for v in vals)),
         'corpus_counts':dict(collections.Counter(corpus_identity(r) for r in rr))}
cons=conservative_components(bank)
population={}
for role in ('speech','music','effects'):
 rr=[r for r in rows if r.role==role];population[role]=summarize(rr)
 population[role]['by_corpus']={c:summarize(r for r in rr if corpus_identity(r)==c) for c in sorted({corpus_identity(r) for r in rr})}
# Actual previously successful train history only, no development labels read.
history_check(z['history'],z['attempts'],z['step'])
prior=exposure_keys(z['history'],bank)
actual={}
for h in z['history']:
 if 'step' not in h or 'failed' in h:continue
 for ex in h['exposure']:
  m=ex['metadata'];assert m['phase']==1 and m['split']=='train'
  s=m['sources'][0];r=bank.by_id[s['id']]
  assert r.split=='train' and r.sha256==s['source_sha256']
  native=s['native_scored_rms'];gain=s['source_gain']*m['common_mastering_gain']
  actual.setdefault(r.role,[]).append((r,db(native),db(native*gain),db(gain)))
actual_stats={}
for role,draws in actual.items():
 def act(rr):
  return {'draws':len(rr),'native_crop_rms':qstat([x[1] for x in rr]),'post_gain_scored_rms':qstat([x[2] for x in rr]),'gain_db':qstat([x[3] for x in rr]),'post_gain_strata':dict(collections.Counter(bin_(x[2]) for x in rr)),'full_record_qa_rms':qstat([qa(x[0]) for x in rr])}
 actual_stats[role]=act(draws)|{'by_corpus':{c:act([x for x in draws if corpus_identity(x[0])==c]) for c in sorted({corpus_identity(x[0]) for x in draws})}}
# Prospective metadata schedule, no random waveform/gain generation.
deck=RecordingDeckSourceBank(bank,prior_exposed_ids=prior['ids'],prior_exposed_families=prior['families'])
schedule={}
for budget in budgets:
 stage=cfg["stage"];roles=tuple(cfg["roles"])
 rs={}
 for role in roles:
  n=(budget+3)//4 if stage=='n1' and role=='music' else budget
  mixed=[deck.sample_family('train',role,i,z['config']['seed'])[0] for i in range(n)]
  ordinary=[bank.sample_family('train',role,i,z['config']['seed'])[0] for i in range(n)]
  rs[role]={'ordinary':summarize(ordinary),'mixed':summarize(mixed),'mixed_family_arm':summarize(mixed[::2]),'mixed_recording_arm':summarize(mixed[1::2]),
            'new_vs_actual_parent_recording_keys':len({recording_identity(r) for r in mixed}-deck.prior_recordings)}
 schedule[f'{stage}/{budget}']=rs
out={'scope':'metadata only; train QA/crop history/nominal draws; no dev outcomes or waveforms used; full-record QA RMS not scored crop RMS','index_sha256':[i['sha256'] for i in bank.indexes],
     'bank_census':bank.census(),'parent_checkpoint_sha256':hashlib.sha256(b).hexdigest(),'parent_step':z['step'],'actual_training_only_history':actual_stats,'population':population,'nominal_schedule':schedule}
q=a.out;q.write_text(json.dumps(out,indent=2));q.chmod(0o600)
for role in population:
 v=population[role];print(role,v['records_or_draws'],v['rms_dbfs'],v['rms_strata'],'corpora',v['corpus_counts'])
for c,v in population['speech']['by_corpus'].items():print(c,v['records_or_draws'],v['rms_dbfs'],v['rms_strata'])
for role,v in actual_stats.items():print('actual',role,v['native_crop_rms'],v['post_gain_scored_rms'],v['gain_db'],v['post_gain_strata'])
for c,v in actual_stats.get('speech',{}).get('by_corpus',{}).items():print('actual speech',c,v['draws'],v['post_gain_scored_rms'])
for bud,rr in schedule.items():
 for role,d in rr.items():
  v=d['mixed'];print('schedule',bud,role,v['records_or_draws'],v['unique_recording_keys'],v['sampling_family_components'],v['rms_strata'],'LibriSpeech',v['corpus_counts'].get('LibriSpeech',0),'new',d['new_vs_actual_parent_recording_keys'])
print('Aggregate report written.')
