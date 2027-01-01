"""New second/third dev nuisance support only, no candidate model inference."""
import argparse,pathlib,sys,json,hashlib,dataclasses,subprocess,collections,os,time
import numpy as np
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--index',type=pathlib.Path,action='append',required=True)
ap.add_argument('--output',type=pathlib.Path,required=True)
ap.add_argument('--renderer-dll',type=pathlib.Path,required=True)
ap.add_argument('--renderer-profile',type=pathlib.Path,required=True)
ap.add_argument('--dotnet',required=True)
ap.add_argument('--prior-checkpoint',type=pathlib.Path,required=True)
ap.add_argument('--prior-dev-plan',type=pathlib.Path,required=True)
args=ap.parse_args();B=args.output.resolve();B.mkdir(parents=True,exist_ok=True,mode=0o700);P=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(P));os.umask(0o077)
from on_demand_curriculum import SourceBank,OnDemandGenerator,GeneratorConfig
from train_expanded_curriculum import SEED,digital,metric,canonical,digest
from train_preliminary import renderer_identity
from digital_replay import Renderer
import torch
H=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
EXPECTED_FILES={'causal_separator.py':'c106447688f3442eb81f9b506aa4d8460f8a2495f9909e0f0f1380680a2980a7','on_demand_curriculum.py':'ee618aaa4c01fba4e3b1a8aea10d28bafffbf23639189085d1e2ad40c2c0546e','subband.py':'ee5d9831cf5405faff2e496ce646840f212aa30c3f5da55c529c3bdd91456002','train_expanded_curriculum.py':'eff080216b5d18b58a13d0b05cca6a5e7ff924cdc78ea5ff127f612254240da3'}
RENDERER={'core':'693085299679c42a4d13da2ee3f4f38b30f2354cc08c0100128e5078c93e22fb','dll':'200f29dc6532f6ff967a8882abdbe275d1c468dd02c396329626d8700101fd5a','profile':'dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672'}
IDX=args.index;INDEX_SHA=['a7c26575ecb7821aadd2f039b662df4827e89e260f1b29ebe4333fd77cf1fc7b','db10c26158cf616070f93c329b9e409344aae240207e60e753870e1c878ca868']
for n,h in EXPECTED_FILES.items():assert H(P/n)==h
assert [H(p) for p in IDX]==INDEX_SHA
renderer=(args.renderer_dll.resolve(strict=True),args.renderer_profile.resolve(strict=True),args.dotnet)
assert renderer_identity(renderer)==RENDERER
torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
def save_once(p,obj):
 raw=canonical(obj)
 if p.exists():assert p.read_bytes()==raw
 else:
  with p.open('xb') as f:f.write(raw)
 return H(p)
bank=SourceBank.from_indexes(IDX,cache_bytes=256*1024*1024);assert len(bank.rows)==25 and len(bank.groups['dev','music'])==25
second_ids={r['id'] for r in json.loads(IDX[0].read_text())['records']};gen=OnDemandGenerator(bank,seed=SEED+79,config=GeneratorConfig());plan=[]
for i,(family,rows) in enumerate(bank.groups['dev','music']):
 assert len(rows)==1 and rows[0].split=='dev';r=rows[0];brief={'id':r.id,'family':family,'leakage_family':bank.leakage_component[r.id],'index':i,'role':'music','cohort':'second' if r.id in second_ids else 'third'}
 try:s=gen.sample(1,'dev',i,roles=('music',),family=family)
 except ValueError as e:plan.append(brief|{'unavailable':str(e)});continue
 assert s.metadata['sources'][0]['id']==r.id and np.array_equal(s.targets[1],s.mixture) and not s.targets[0].any() and not s.targets[2].any()
 plan.append(brief|{'score_start':s.score_start,'score_stop':s.score_stop,'mixture_sha256':digest(s.mixture.tobytes()),'target_sha256':digest(s.targets.tobytes()),'metadata':s.metadata})
planpath=B/'music-dev-frozen-draws.json';plan_doc={'scope':'two supplemental cohorts, one role-independent ordinary isolated draw per each verified original, frozen before actual baseline renderer; no candidate inference','seed':SEED+79,'generator_config':dataclasses.asdict(GeneratorConfig()),'index_sha256':INDEX_SHA,'source_files':EXPECTED_FILES,'renderer':RENDERER,'rows':plan};ph=save_once(planpath,plan_doc);assert ph=='0cf21e7ae90e36cebea455d90b9f97ba612ddbd38317e2718fa007446ca1790b';print('FROZEN',ph,'rows',len(plan),flush=True)
# Existing original first-panel baseline is loaded from exact evaluated checkpoint
# receipt. Do not rerender or call its model. N1 music base is unmodified input,
# identical to N2 nuisance base; only target changes to silence.
ck=args.prior_checkpoint;pf=args.prior_dev_plan;assert H(ck)=='d24c0d78005c8f817bc58df237bc7fedc08f1ab67c998d107b3f7d5a9cd180b9' and H(pf)=='009f5358a16b1619119fbcffa9999787406620afa9fdd202279cb8d380c0b5f7';z=torch.load(ck,map_location='cpu',weights_only=True);cfg=z['config'];assert cfg['renderer']==RENDERER and cfg['source_files']==EXPECTED_FILES and z['panel_sha256']==H(pf);oldp=json.loads(pf.read_text());base=z['evaluations'][0];assert base['step']==0
oldrows=[r for r in base['evaluation']['rows'] if r['role']=='music'];assert {(r['family'],r['index']) for r in oldrows}=={(r['family'],r['index']) for r in oldp if r['role']=='music' and 'unavailable' not in r};oldE=collections.defaultdict(float)
for r in oldrows:oldE[r['leakage_family']]+=r['digital']['baseline_energy']
print('ORIGINAL BASELINE',len(oldrows),'rows',len(oldE),'positive',sum(v>0 for v in oldE.values()),flush=True)
rows=[];start=time.monotonic()
with subprocess.Popen([renderer[2],str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
 pipe=Renderer(proc)
 for r in plan:
  brief={k:r[k] for k in ('id','family','leakage_family','index','role','cohort')}
  if 'unavailable' in r:rows.append(brief|{'unavailable':r['unavailable']});continue
  s=gen.sample(1,'dev',r['index'],roles=('music',),family=r['family']);assert (digest(s.mixture.tobytes()),digest(s.targets.tobytes()),s.score_start,s.score_stop)==(r['mixture_sha256'],r['target_sha256'],r['score_start'],r['score_stop'])
  lo,hi=s.score_start,s.score_stop;target=s.targets[2];ref=digital(pipe,target,lo,hi);base=digital(pipe,s.mixture,lo,hi);assert not np.any(ref)
  # Same exact digital baseline energy used by current nuisance metric.
  rows.append(brief|{'baseline_energy':float(np.sum(base**2)),'baseline_active_blocks':int(np.sum(base.max(1)>0)),'baseline_reference_sha256':digest(base.tobytes()),'clean_target_silent':True})
  print('BASE',r['id'],rows[-1]['baseline_active_blocks'],flush=True)
 proc.stdin.close();assert proc.wait(timeout=30)==0
summary={}
for cohort in ('second','third'):
 rr=[r for r in rows if r['cohort']==cohort];summary[cohort]={'planned':len(rr),'measured':sum('baseline_energy' in r for r in rr),'positive_components':sum(r.get('baseline_energy',0)>0 for r in rr),'silent_cases':sum(r.get('baseline_energy')==0 for r in rr),'unavailable':sum('unavailable' in r for r in rr)}
old_summary={'prior_checkpoint_sha256':H(ck),'prior_frozen_plan_sha256':H(pf),'rows':len(oldrows),'components':len(oldE),'positive_components':sum(v>0 for v in oldE.values()),'per_component_baseline_energy':dict(oldE)}
assert not set(oldE)&{r['leakage_family'] for r in rows};out={'scope':'actual source-only renderer baseline support, no model inference or training; each added source one frozen ordinary draw, original baseline receipt reused','plan_sha256':ph,'renderer':RENDERER,'original_first_panel':old_summary,'new_cohort_summary':summary,'combined_known_components':len(oldE)+len(rows),'combined_positive_components':old_summary['positive_components']+sum(v['positive_components'] for v in summary.values()),'rows':rows,'seconds':time.monotonic()-start,'note':'support only; cannot qualify nuisance suppression without model scoring, no DnR representative qualification'}
# Exact output receipt elapsed time varies, but every deterministic result must match the recorded evidence.
expected=json.loads((pathlib.Path(__file__).resolve().parent/'MUSIC_DEV_BASELINE_SUPPORT_RECEIPT.json').read_text());assert all(out[k]==v for k,v in expected.items() if k!='seconds')
h=save_once(B/'music-dev-baseline-support.json',out);print('SUPPORT',h,json.dumps(summary),out['combined_positive_components'],flush=True)
