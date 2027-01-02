"""Matched corrective source-transfer learning; isolated stage remains NO-GO."""
from pathlib import Path
import sys,argparse,json,random,time,os,math
from collections import Counter
import numpy as np,torch
import source_transfer_preflight as setup
from source_transfer_preflight import W,plan,P,bank,args,state,cfg,prior,panel_bytes,panel,parent_eval,renderer,binding,freeze_receipt,sample_row,cont,old,tr,canonical,digest
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--arm',choices=('control','candidate'),required=True)
ap.add_argument('--calibration-sha256',required=True)
ap.add_argument('--resume-sha256');ap.add_argument('--validate-only',action='store_true')
ap.add_argument('--updates',type=int,choices=(200,),default=200)
a=ap.parse_args()
calpath=W/'paired-recovery/source-transfer-calibration.private.json';raw=calpath.read_bytes();assert digest(raw)==a.calibration_sha256
cal=json.loads(raw);assert cal['plan_sha256']==digest(P.read_bytes()) and cal['helper_sha256']==old.sha(Path(tr.__file__)) and cal['script_sha256']==old.sha(Path(setup.__file__))
assert cal['binding']==binding and cal['optimizer_updates']==0 and not cal['failures'] and len(cal['rows'])==12
assert cal['exact_base_forward_gradient_parity']==[{'equal':True,'max_abs':0.}]*3
coef=float(cal['coefficient']);assert 0<coef<=1 and max(cal['scaled_median_ratios'].values())<=.2500001
assert Counter((r['role'],r['speech_cohort']) for r in cal['rows'])==Counter({('effects','old-dx'):4,('effects','new-dx'):4,('music','old-dx'):2,('music','new-dx'):2})
torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
head,opt=cont.model_and_optimizer(state,cfg)
dev=old.OnDemandGenerator(setup.SourceBank.from_indexes(setup.base,cache_bytes=128*1024*1024),seed=cfg['dev_seed'],config=old.GeneratorConfig())
output=W/f'paired-recovery/source-transfer-{a.arm}';pin_dir=W/'paired-recovery/source-transfer-attempts'
config={'schema':tr.SCHEMA,'scope':'corrective bounded source transfer; Phase1 gates remain failed; no promotion','arm':a.arm,
'stage':'n1','phase':1,'parent_checkpoint_sha256':setup.pre.PARENT,'parent_global_step':920,'original_parent_config':cfg,
'parent_panel_sha256':binding['panel_sha256'],'base_index_sha256':binding['base_index_sha256'],'additive_train_index_sha256':binding['additive_train_index_sha256'],
'candidate_index_sha256':plan['candidate_index_sha256'],'combined_index_sha256':plan['index_sha256'],'prior_exposure_sha256':binding['prior_exposure_sha256'],
'plan_sha256':digest(P.read_bytes()),'calibration_sha256':a.calibration_sha256,'coefficient':coef,
'helper_sha256':old.sha(Path(tr.__file__)),'preflight_sha256':old.sha(Path(setup.__file__)),'runner_sha256':old.sha(Path(__file__)),
'original_source_files':binding['source_files'],'renderer':binding['renderer'],'seed':plan['seed'],'parent_seed':cfg['seed'],'dev_seed':cfg['dev_seed'],
'additional_update_budget':a.updates,'attempt_budget':plan['attempt_horizon'],'check_every':200,
'loss':'same original spectral+WOLA+PCM20 per scene; equal base d,p,d+p; candidate fixed signed residual transfer only','lr':cfg['lr'],'threads':cfg['threads'],'checkpoint_every':25}
cal_receipts={x['row']['index']:x for x in cal['receipts']}
def atomic_json(path,obj):
 temp=path.with_suffix('.partial');temp.write_bytes(canonical(obj));temp.chmod(0o600);os.replace(temp,path)
def summarize(history):
 succ=[h for h in history if 'step' in h];by=Counter((h['pair']['stage'],h['pair']['domain']) for h in succ)
 dx={h['pair']['dx_id'] for h in succ};p={h['pair']['retained_id'] for h in succ}
 dxg={h['pair']['dx_group'] for h in succ};pg={h['pair']['retained_group'] for h in succ}
 result={'updates':len(succ),'attempts':len(history),'retained_groups':len(pg),'dx_groups':len(dxg),'distinct_dx':len(dx),'distinct_retained':len(p),
    'role_domain':{f'{k[0]}/{k[1]}':n for k,n in by.items()},'floor_active':sum(h['support']['floor_active'] for h in succ)}
 for key in ('active_dx','active_p','active_overlap','quiet_p','quiet_overlap'):result[key]=sum(h['support'][key] for h in succ)
 result['p_energy_overlap_fraction_mean']=float(np.mean([h['support']['p_energy_overlap_fraction'] for h in succ])) if succ else None
 result['p_over_dx_db_median']=float(np.median([h['support']['p_over_dx_db'] for h in succ])) if succ else None
 result['scored_scene_seconds']=sum((h['receipt']['score'][1]-h['receipt']['score'][0])/48000 for h in succ)
 return result
def receipt_file(i):return pin_dir/f'attempt-{i:04}.json'
def validate_history(hist):
 cont.history_check(hist,len(hist),sum('step' in h for h in hist))
 for i,h in enumerate(hist):
  assert h['pair']==plan['rows'][i]
  actual=json.loads(receipt_file(i).read_bytes());assert actual['row']==h['pair']
  if 'failed' in h:assert actual['error']==h['failed']
  else:assert actual==h['receipt'] and h['exposure']==[actual]
def save_checkpoint():
 old.verify_opt(head,opt,920+step)
 z={'config':config,'panel_sha256':binding['panel_sha256'],'step':step,'attempts':attempts,'model':head.state_dict(),'optimizer':opt.state_dict(),'history':history,'evaluations':evals,'torch_rng':torch.get_rng_state(),'python_rng':random.getstate()}
 sha=cont.atomic_checkpoint(output/'current.pt',z);atomic_json(output/'exposure-summary.json',summarize(history));return sha
if a.resume_sha256:
 s=cont.load_exact_checkpoint(output/'current.pt',a.resume_sha256)
 step,attempts=cont.contract_resume(s,config,(output/'dev-plan.json').read_bytes(),panel_bytes,(output/'prior-exposures.json').read_bytes(),old.canonical(prior),a.updates)
 history,evals=s['history'],s['evaluations'];validate_history(history)
 head.load_state_dict(s['model'],strict=True);opt.load_state_dict(s['optimizer']);old.verify_opt(head,opt,920+step)
 torch.set_rng_state(s['torch_rng']);random.setstate(s['python_rng'])
else:
 step=attempts=0;history=[];evals=[{'step':0,'global_step':920,'evaluation':parent_eval,'receipt':'exact evaluated retention parent'}]
 torch.set_rng_state(state['torch_rng']);random.setstate(state['python_rng'])
if a.validate_only:
 print(json.dumps({'validated':True,'arm':a.arm,'step':step,'attempts':attempts,'coefficient':coef,'config_sha256':digest(canonical(config))},indent=2));sys.exit(0)
if a.arm=='candidate':
 # ensure the full control match was already actually completed and its evaluated snapshot exists
 ctrl=W/'paired-recovery/source-transfer-control';m=json.loads((ctrl/'metrics.json').read_bytes())
 assert m['verified_updates']==a.updates and old.sha(ctrl/'current.pt')==m['checkpoint_sha256'] and old.sha(ctrl/'evaluated-000200.pt')==m['checkpoint_sha256']
 cc=dict(m['config']);cc.pop('arm');nc=dict(config);nc.pop('arm');assert cc==nc
if not a.resume_sha256:
 output.mkdir(mode=0o700,parents=True,exist_ok=False);pin_dir.mkdir(mode=0o700,exist_ok=True)
 (output/'dev-plan.json').write_bytes(panel_bytes);old.save_json(output/'prior-exposures.json',prior);old.save_json(output/'config.json',config);save_checkpoint()
else:atomic_json(output/'exposure-summary.json',summarize(history))
start=time.monotonic()
while attempts<len(plan['rows']) and step<a.updates:
 i=attempts;row=plan['rows'][i];pair=None
 try:pair=sample_row(row);receipt=freeze_receipt(pair,row)
 except ValueError as exc:
  if not str(exc).startswith('Frozen source selection failed'):raise
  receipt={'row':row,'error':str(exc)}
 rf=receipt_file(i)
 if rf.exists():assert canonical(json.loads(rf.read_bytes()))==canonical(receipt),'frozen attempt drift'
 else:assert a.arm=='control','candidate missing frozen control attempt';atomic_json(rf,receipt)
 if i in cal_receipts:assert receipt==cal_receipts[i],'actual calibration input drift'
 attempts+=1
 if pair is None:
  history.append({'attempt':attempts,'failed':receipt['error'],'pair':row});continue
 head.train();opt.zero_grad(set_to_none=True)
 base,aux,meta=tr.conditional_terms(head,pair)
 meta.pop('residual_calls')
 support={k:v for k,v in meta.items() if k not in ('pair','speech','retained')}
 vals={k:[float(x.detach()) for x in meta[k]] for k in ('pair','speech','retained')}
 loss=base if a.arm=='control' else base+coef*aux
 assert bool(torch.isfinite(loss))
 loss.backward();norm=float(torch.nn.utils.clip_grad_norm_(head.parameters(),5.,error_if_nonfinite=True));opt.step();step+=1
 history.append({'attempt':attempts,'step':step,'pair':row,'receipt':receipt,'exposure':[receipt],'support':support,'role_losses':vals,'base_loss':float(base.detach()),'aux_loss':float(aux.detach()),'raw_gradient_norm':norm})
 if step%20==0:print('step',a.arm,step,'global',920+step,'attempts',attempts,'base',float(base.detach()),'aux',float(aux.detach()),'seconds',round(time.monotonic()-start,2),flush=True)
 if step%25==0:save_checkpoint()
assert step==a.updates,'attempt horizon exhausted'
validate_history(history)
if not any(v['step']==step for v in evals):
 save_checkpoint();ev=old.evaluate(head,dev,panel,'n1',renderer)
 evals.append({'step':step,'global_step':920+step,'evaluation':ev});h=save_checkpoint()
else:assert a.resume_sha256;h=a.resume_sha256
cont.publish_evaluated_checkpoint(output,h)
atomic_json(output/'result.json',{'config':config,'step':step,'attempts':attempts,'checkpoint_sha256':h,'evaluations':evals,'exposure':summarize(history)})
print('evaluated',a.arm,step,h,json.dumps(evals[-1]['evaluation']['summary']),flush=True)
