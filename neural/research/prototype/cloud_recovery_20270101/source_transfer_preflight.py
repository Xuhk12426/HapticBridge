"""Actual paired source transfer support/gradient calibration; zero optimizer steps."""
from pathlib import Path
import sys,json,hashlib,subprocess
from types import SimpleNamespace
import numpy as np,torch
W=Path.cwd();sys.path.insert(0,str(W/'HapticBridge/neural/research/prototype'))
from on_demand_curriculum import SourceBank,OnDemandGenerator,GeneratorConfig,canonical,digest
import preflight_n1_tactile_envelope as pre
import train_expanded_curriculum as old
import continue_expanded_curriculum as cont
import n1_conditional_transfer as tr
from digital_replay import Renderer
P=W/'paired-recovery/source-transfer-learning-plan.private.json'
plan=json.loads(P.read_bytes());assert digest(P.read_bytes())=='94e88f822fef1c77bddd042720498f700bbeadded15b40744320420333410839'
rr=json.loads((W/'paired-recovery/roster400.private.json').read_bytes())
base=[W/'handoff-input/expanded-first'/f'{n}.json' for n in ('legacy','libri','dnr-speech','effects','music')]
by={digest(p.read_bytes()):p for p in base};base=[by[h] for h in rr['binding']['base_index_sha256']]
adds=[W/'speech-expansion/dnr_speech_index.train-delta-ordered.json',W/'effects-work/hb-effects-train-addon-500plus-20270101.json',W/'music-expansion-2/ragtime-bank-train-only-restored.json']
cand=W/'fsd-dx290-candidate-index.json';assert digest(cand.read_bytes())==plan['candidate_index_sha256']
parent=W/'handoff-input/phase1-evaluated200/n1/evaluated-000200.pt'
args=SimpleNamespace(parent=parent,parent_sha256=pre.PARENT,parent_dev_plan=parent.with_name('dev-plan.json'),base_index=base,train_index=adds,
 renderer_dll=W/'renderer-recovery-exact/HapticBridge/tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll',
 renderer_profile=W/'renderer-recovery-exact/HapticBridge/tests/NeuralLab/static.json',dotnet=str(W/'hb-dotnet-10.0.405/dotnet'))
state,cfg,train,original,renderer,binding,prior,panel_bytes,panel,parent_eval=pre.load_context(args)
bank=SourceBank.from_indexes([*base,*adds,cand],cache_bytes=256*1024*1024)
assert plan['index_sha256']==[x['sha256'] for x in bank.indexes]
class FixedRoles:
 def __init__(self,bank,rows):self.bank,self.rows=bank,rows
 def __getattr__(self,n):return getattr(self.bank,n)
 def sample_family(self,split,role,draw,seed,*,excluded=(),excluded_leakage=(),family=None):
  r=self.rows[role];c=self.bank.component[r.id]
  if split!='train' or r.split!='train' or r.role!=role or c in excluded or self.bank.leakage_component[r.id] in excluded_leakage or family is not None:raise RuntimeError('Fixed role identity or leakage')
  return r,c
def sample_row(row):
 dx=bank.by_id[row['dx_id']];ret=bank.by_id[row['retained_id']]
 assert dx.sha256==row['dx_sha'] and ret.sha256==row['retained_sha'] and dx.split==ret.split=='train'
 assert bank.leakage_component[dx.id]==row['dx_group'] and bank.leakage_component[ret.id]==row['retained_group'] and row['dx_group']!=row['retained_group']
 gen=OnDemandGenerator(FixedRoles(bank,{'speech':dx,row['stage']:ret}),seed=plan['seed'],config=GeneratorConfig())
 return gen.sample(5,'train',row['index'],roles=('speech',row['stage']),diagnostic=True)
def freeze_receipt(s,row):
 d,p,i=tr.split_replay(s)
 return {'row':row,'pair_sha':digest(s.mixture.tobytes()),'target_sha':digest(s.targets.tobytes()),'metadata_sha':digest(canonical(s.metadata)),
         'dx_sha':digest(d.mixture.tobytes()),'retained_sha':digest(p.mixture.tobytes()),'score':[s.score_start,s.score_stop]}
def main():
 torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
 head,opt=cont.model_and_optimizer(state,cfg)
 q=[];fails=[];receipts=[]
 for i in plan['calibration_indices']:
  row=plan['rows'][i]
  try:s=sample_row(row)
  except ValueError as e:
   if not str(e).startswith('Frozen source selection failed'):raise
   fails.append({'index':i,'error':str(e)});continue
  q.append((i,s,row['domain']));receipts.append(freeze_receipt(s,row))
 assert len(q)>=8 and len({plan['rows'][i]['stage'] for i,_,_ in q})==2 and len({k for _,_,k in q})==2
 s=q[0][1];d,p,_=tr.split_replay(s);params=tuple(head.parameters());parity=[]
 for item in (s,d,p):
  x,r=tr.terms_and_residual(head,item);y=old.terms(head,item,'n1')
  assert all(torch.equal(a,b) for a,b in zip(x,y))
  gx=torch.autograd.grad(tr.base_terms(x),params);gy=torch.autograd.grad(tr.base_terms(y),params)
  assert all(torch.equal(a,b) for a,b in zip(gx,gy));parity.append({'equal':True,'max_abs':0.})
 # Analytical loss counterexamples with actual clean p, exact no artificial input gain.
 lo,hi=s.score_start,s.score_stop
 pt=torch.from_numpy(p.mixture[None,:,lo:hi]);dt=torch.from_numpy(d.mixture[None,:,lo:hi]);z=torch.zeros_like(pt)
 clean=tr.bounded_transfer(pt,z,pt,dt)[0];zero=tr.bounded_transfer(z,z,pt,dt)[0]
 shifted=torch.zeros_like(pt);shifted[:,:,240:]=pt[:,:,:-240]
 temporal=tr.bounded_transfer(shifted,z,pt,dt)[0]
 assert float(clean)==0 and float(zero)>0 and float(temporal)>0
 result=tr.gradient_calibration(head,q)
 assert {int(v['step']) for v in opt.state.values()}=={920}
 renderer_rows=[];dll,profile,dotnet=renderer
 with subprocess.Popen([dotnet,str(dll),'reference-pipe',str(profile)],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
  pipe=Renderer(proc)
  for i,s,k in q:
   d,p,t=tr.split_replay(s);lo,hi=s.score_start,s.score_stop
   ref=old.digital(pipe,p.mixture,lo,hi);base=old.digital(pipe,s.mixture,lo,hi)
   metric=old.metric(ref,base,ref,p.mixture,lo,hi,'retained')
   renderer_rows.append({'index':i,'role':plan['rows'][i]['stage'],'active':metric['active'],'quiet':metric['quiet'],'onsets':metric['onsets'],'directional_blocks':metric['directional_blocks']})
  proc.stdin.close();assert proc.wait(timeout=30)==0
 result.update({'scope':'TRAIN-only calibration; no optimizer step, no dev','plan_sha256':digest(P.read_bytes()),'helper_sha256':old.sha(Path(tr.__file__)),'script_sha256':old.sha(Path(__file__)),'binding':binding,'failures':fails,'receipts':receipts,
   'exact_base_forward_gradient_parity':parity,'actual_algebra_controls':{'identity':float(clean),'suppress_all':float(zero),'delay5ms':float(temporal)},'actual_clean_renderer_support':renderer_rows,
   'floor_policy':'max(p energy,.01*(d+p clean separate energy),-70dBFS absolute energy); one fixed coefficient max role/domain median .25; no dev tuning'})
 path=W/'paired-recovery/source-transfer-calibration.private.json';path.write_bytes(canonical(result));path.chmod(0o600)
 print('CALIBRATION',digest(path.read_bytes()),'lambda',result['coefficient'],'ratios',result['scaled_median_ratios'],'max',max(result['scaled_per_draw_ratios']),'actual',len(q),'failures',fails,flush=True)
if __name__=='__main__':main()
