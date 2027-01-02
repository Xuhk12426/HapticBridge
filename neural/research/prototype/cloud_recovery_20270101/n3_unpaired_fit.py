"""Actual acoustic-only TRAIN/internal-monitor descriptor study. No tactile labels."""
from pathlib import Path
import sys,json,hashlib,random,os,argparse,time
from collections import defaultdict,Counter
from copy import deepcopy
import numpy as np,torch
W=Path.cwd();sys.path.insert(0,str(W/'HapticBridge/neural/research/prototype'))
from n3_unpaired_descriptor import DescriptorProbe,CurrentLinear,targets,objective,verify_trunk_and_identity,D,WARMUP
from on_demand_curriculum import canonical,digest
import continue_expanded_curriculum as cont
import train_expanded_curriculum as old
p=argparse.ArgumentParser();p.add_argument('--validate-only',action='store_true');p.add_argument('--resume-sha256');a=p.parse_args()
P=W/'paired-recovery/n3-unpaired-plan.private.json';plan=json.loads(P.read_bytes());assert digest(P.read_bytes())=='7588ecbc96cb57682b1b0dff9e8c08328675557b6ccd9b17149f828b5e033ba8'
obs=W/'paired-recovery/n3-unpaired-observer';records=[]
for row in plan['rows']:
 slot=digest(canonical(row));f=obs/(slot+'.json')
 rec=json.loads(f.read_bytes());assert rec['row']==row and rec['slot']==slot
 assert rec['binding']['plan_sha256']==digest(P.read_bytes())
 assert rec['binding']['runner_sha256']==digest((W/'paired-recovery/n3_unpaired_observer.py').read_bytes())
 if rec['status']=='verified':
  assert rec['identity_equal'] and digest((obs/(slot+'.npy')).read_bytes())==rec['npy_sha256']
 else:assert rec['status']=='invalid_native_pcm'
 assert rec['binding']['renderer']['n3_dll']==plan['bridge_sha256'] and rec['binding']['renderer']['reference_dll']==plan['renderer_sha256']
 assert rec['binding']['renderer']['core']=='693085299679c42a4d13da2ee3f4f38b30f2354cc08c0100128e5078c93e22fb'
 assert rec['binding']['renderer']['profile']=='dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672'
 if records:assert rec['binding']['renderer']==records[0]['binding']['renderer']
 records.append(rec)
fit=[r for r in records if r['status']=='verified' and r['row']['split']=='fit'];monitor=[r for r in records if r['status']=='verified' and r['row']['split']=='internal-monitor']
assert fit and monitor and not ({r['row']['group'] for r in fit}&{r['row']['group'] for r in monitor})
def load(rec):
 e=np.load(obs/(rec['slot']+'.npy'),allow_pickle=False)
 assert e.dtype==np.dtype('<f8') and e.shape==(rec['frames'],128) and digest(e.tobytes())==rec['evidence_sha256']
 return torch.from_numpy(e.copy()[None]).float()
seed=2027010141;torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True);torch.manual_seed(seed)
probe=DescriptorProbe();untrained=deepcopy(probe);linear=CurrentLinear()
params=[x for x in probe.parameters() if x.requires_grad];opt=torch.optim.Adam(params,lr=.001);linopt=torch.optim.Adam(linear.parameters(),lr=.001)
fam=defaultdict(list)
for r in fit:fam[r['row']['group']].append(r)
for g in fam:fam[g].sort(key=lambda r:r['slot'])
def deck(epoch):
 keys=sorted(fam,key=lambda g:digest(canonical([seed,epoch,g])))
 return [fam[g][(j+epoch)%len(fam[g])] for j in range(max(map(len,fam.values()))) for g in keys if j<len(fam[g])]
schedule=deck(0)+deck(1);assert len(schedule)==2*len(fit)
conf={'scope':'commercial-compatible acoustic-only N3 representation; not tactile labels, not deployable model',
 'plan_sha256':digest(P.read_bytes()),'observer_records_sha256':digest(canonical(records)),
 'source_files':{x:old.sha(Path(x)) for x in (str(Path(__file__)),str(W/'HapticBridge/neural/research/prototype/n3_unpaired_descriptor.py'),str(W/'HapticBridge/neural/research/prototype/n3_causal_tcn.py'))},
 'seed':seed,'lr':.001,'updates':len(schedule),'fit_originals':len(fit),'fit_groups':len(fam),'monitor_originals':len(monitor),'monitor_groups':len({r['row']['group'] for r in monitor}),
 'schedule_sha256':digest(canonical([r['slot'] for r in schedule])),'epochs':2,'loss':'equal present/history per-field legal-range L1, no audio normalization','runtime_gain_zero':True}
def score(model,rr):
 out=[];group=defaultdict(list)
 with torch.inference_mode():
  for rec in rr:
   x=load(rec);y=targets(x);pred=model(x)
   err=(pred-y).abs().reshape(1,-1,2,18,5);sq=(pred-y).square().reshape(1,-1,2,18,5)
   row={'slot':rec['slot'],'group':rec['row']['group'],'corpus':rec['row']['corpus'],
    'mae':err.mean((0,1,3,4)).tolist(),'rmse':sq.mean((0,1,3,4)).sqrt().tolist(),
    'side_level_mae':torch.stack((err[...,0].mean((0,1,3)),err[...,1].mean((0,1,3))),-1).tolist()}
   q=torch.tensor(rec['quiet_mask'],dtype=torch.bool);assert q.shape==(err.shape[1],)
   if bool(q.any()):row['quiet_mae']=err[:,q].mean((0,1,3,4)).tolist()
   group[row['group']].append(row);out.append(row)
 def agg(k):
  z=[np.mean([r[k] for r in rs if k in r],axis=0) for rs in group.values() if any(k in r for r in rs)]
  return {'groups':len(z),'macro':np.mean(z,axis=0).tolist() if z else None}
 return {'summary':{k:agg(k) for k in ('mae','rmse','quiet_mae','side_level_mae')},'rows':out}
first=next(r for r in schedule if r['scored_active_renderer_blocks']>0)
e=load(first);parity=verify_trunk_and_identity(probe,e);assert parity['stream_max_abs']<2e-6 and parity['prefix_max_abs']<2e-6
loss,_=objective(probe(e),targets(e));grad=torch.autograd.grad(loss,params)
assert all(torch.isfinite(g).all() for g in grad) and sum(float(g.abs().sum()) for g in grad)>0
assert all(p.grad is None and not bool((p!=0).any()) for p in probe.backbone.output.parameters())
DOUT=W/'paired-recovery/n3-unpaired-representation'
if a.validate_only:
 print('VALIDATED',json.dumps(conf),'parity',parity,flush=True);sys.exit(0)
if a.resume_sha256:
 s=cont.load_exact_checkpoint(DOUT/'current.pt',a.resume_sha256);assert s['config']==conf
 probe.load_state_dict(s['probe'],strict=True);linear.load_state_dict(s['linear'],strict=True);opt.load_state_dict(s['optimizer']);linopt.load_state_dict(s['linear_optimizer'])
 torch.set_rng_state(s['torch_rng']);step=s['step'];history=s['history'];evals=s['evaluations']
 assert [h['slot'] for h in history]==[r['slot'] for r in schedule[:step]]
 assert {int(v['step']) for v in opt.state.values()}==({step} if step else set()) and {int(v['step']) for v in linopt.state.values()}==({step} if step else set())
else:
 DOUT.mkdir(mode=0o700,exist_ok=False);step=0;history=[];evals=[{'step':0,'probe':score(untrained,monitor),'linear':score(linear,monitor)}]
def checkpoint():
 return cont.atomic_checkpoint(DOUT/'current.pt',{'config':conf,'step':step,'history':history,'evaluations':evals,'probe':probe.state_dict(),'linear':linear.state_dict(),
   'optimizer':opt.state_dict(),'linear_optimizer':linopt.state_dict(),'torch_rng':torch.get_rng_state()})
if not a.resume_sha256:checkpoint()
elif step>0 and step%len(fit)==0 and not any(z['step']==step for z in evals):
 evals.append({'step':step,'probe':score(probe,monitor),'linear':score(linear,monitor)});checkpoint()
start=time.monotonic()
while step<len(schedule):
 rec=schedule[step];x=load(rec);y=targets(x);opt.zero_grad(set_to_none=True);linopt.zero_grad(set_to_none=True)
 loss,parts=objective(probe(x),y);bl,bparts=objective(linear(x),y)
 loss.backward();bl.backward()
 assert all(q.grad is not None and torch.isfinite(q.grad).all() for q in params)
 assert all(q.grad is None and not bool((q!=0).any()) for q in probe.backbone.output.parameters())
 norm=float(torch.nn.utils.clip_grad_norm_(params,5.,error_if_nonfinite=True));lnorm=float(torch.nn.utils.clip_grad_norm_(linear.parameters(),5.,error_if_nonfinite=True))
 opt.step();linopt.step();step+=1
 history.append({'slot':rec['slot'],'step':step,'probe_loss':float(loss.detach()),'linear_loss':float(bl.detach()),'probe_parts':parts.detach().tolist(),'linear_parts':bparts.detach().tolist(),'gradient_norm':norm,'linear_gradient_norm':lnorm})
 if step%25==0:checkpoint();print('step',step,'elapsed',round(time.monotonic()-start,2),flush=True)
 if step%len(fit)==0:
  evals.append({'step':step,'probe':score(probe,monitor),'linear':score(linear,monitor)});checkpoint()
  print('monitor',step,json.dumps({'probe':evals[-1]['probe']['summary'],'linear':evals[-1]['linear']['summary']}),flush=True)
assert all(not bool((x!=0).any()) for x in probe.backbone.output.parameters())
exact=deepcopy(probe).double();e64=torch.from_numpy(np.load(obs/(first['slot']+'.npy'),allow_pickle=False).copy()[None]);post=verify_trunk_and_identity(exact,e64)
assert post['identity'] and post['stream_max_abs']<2e-6 and post['prefix_max_abs']<2e-6
h=checkpoint();out=DOUT/'clean-upstream-transfer.pt';torch.save({'scope':'acoustic-only commercial-compatible pretrain; no tactile targets or model activation','plan_sha256':conf['plan_sha256'],'pretrain_checkpoint_sha256':h,'trunk_only':probe.transfer_state()},out);out.chmod(0o600)
summary={'config':conf,'step':step,'evaluations':[{'step':z['step'],'probe':z['probe']['summary'],'linear':z['linear']['summary']} for z in evals],'preflight':parity,'post':post,'current_checkpoint_sha256':h,'trunk_only_sha256':old.sha(out)}
(DOUT/'summary.json').write_bytes(canonical(summary));print('finished',json.dumps(summary),flush=True)
