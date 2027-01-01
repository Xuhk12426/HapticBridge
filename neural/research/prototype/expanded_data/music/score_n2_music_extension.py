"""Single preselected evaluated N2 checkpoint; independent supplemental music score.

No training or checkpoint selection here. Reuse existing first-panel metrics and
actual baseline; score only the 25 frozen second/third ordinary isolated draws.
"""
from pathlib import Path
import argparse, collections, hashlib, json, math, os, subprocess, sys
BASE=Path(__file__).resolve().parent;PROTO=BASE.parents[1]
sys.path.insert(0,str(PROTO))
SCHEMA='HB-N2-MUSIC-EXTENSION-CANDIDATE-1'
PANEL_SHA='0cf21e7ae90e36cebea455d90b9f97ba612ddbd38317e2718fa007446ca1790b'
SUPPORT_SHA='390c15c04d207a6e35697b014505da89847299d40fc559477f016988d1e3bce0'
SUPPLEMENTAL_HASHES=['a7c26575ecb7821aadd2f039b662df4827e89e260f1b29ebe4333fd77cf1fc7b','db10c26158cf616070f93c329b9e409344aae240207e60e753870e1c878ca868']
BASE_HASHES=['8c52f2c02ffc2ae02ab10c93d0e76d0eed05e9b9cb656158b437d2061eafa921','5ea504bfb4d9b313ead529e52005b7ee96d8a9d8f1120c44bfe92c74e0e1551d','4e834feb799a0a77b43609820c694ed065ccfa9de537618fdbf89cf4be844265','1d636f53f06612a820333600178b50cd20295370e1a73ef897cd4d63c9984','019ac5e8dafea611f7f4973025f127c2d1afe7171cabe282bb4fbd444fd6cc17']
RENDERER={'core':'693085299679c42a4d13da2ee3f4f38b30f2354cc08c0100128e5078c93e22fb','dll':'200f29dc6532f6ff967a8882abdbe275d1c468dd02c396329626d8700101fd5a','profile':'dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672'}
FILES={'causal_separator.py':'c106447688f3442eb81f9b506aa4d8460f8a2495f9909e0f0f1380680a2980a7','on_demand_curriculum.py':'ee618aaa4c01fba4e3b1a8aea10d28bafffbf23639189085d1e2ad40c2c0546e','subband.py':'ee5d9831cf5405faff2e496ce646840f212aa30c3f5da55c529c3bdd91456002','train_expanded_curriculum.py':'eff080216b5d18b58a13d0b05cca6a5e7ff924cdc78ea5ff127f612254240da3'}
PARENT_N2='5d5a113d643f207fc07573d7f4332dc8d29c78b31f7685fc36810db99e91ae0e'
CONTINUATION='HB-EXPANDED-PHASE1-CONTINUATION-1'
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def pinned_json(p,h):
 if sha(p)!=h:raise ValueError('Pinned JSON changed')
 return json.loads(Path(p).read_text())
def validate_selection(s,checkpoint,global_step,base_hashes,additive_hashes):
 expected={'schema':SCHEMA,'stage':'n2','checkpoint_sha256':checkpoint,'selected_global_step':global_step,'base_index_sha256':base_hashes,'additive_train_index_sha256':additive_hashes,'supplemental_panel_sha256':PANEL_SHA,'supplemental_candidate_scores_accessed_before_selection':False}
 if any(s.get(k)!=v for k,v in expected.items()) or not isinstance(s.get('selection_basis'),str) or not s['selection_basis'].strip():raise ValueError('Candidate selection receipt does not bind exact lineage and pre-score decision')
def check_origin_config(c):
 if (c.get('stage')!='n2' or c.get('phase')!=1 or c.get('parent_checkpoint_sha256')!=PARENT_N2 or c.get('parent_step')!=200 or c.get('index_sha256')!=BASE_HASHES or c.get('source_files')!=FILES or c.get('renderer')!=RENDERER):raise ValueError('Not the approved original N2 Phase-1 lineage')
def evaluated(z):
 if not isinstance(z.get('step'),int) or z['step']<=0:raise ValueError('No actual new optimizer updates')
 ev=[r for r in z.get('evaluations',[]) if r.get('step')==z['step']]
 if len(ev)!=1 or z['evaluations'][-1]['step']!=z['step']:raise ValueError('Exact evaluated snapshot required')
 return ev[0]['evaluation']
def lineage(z,base,additive,panel_path,parent_path,parent_sha):
 c=z['config'];base_hashes=list(map(sha,base));delta_hashes=list(map(sha,additive))
 if base_hashes!=BASE_HASHES or c.get('renderer')!=RENDERER or c.get('stage')!='n2' or c.get('phase')!=1:raise ValueError('Candidate index/stage/renderer mismatch')
 if sha(panel_path)!=z.get('panel_sha256'):raise ValueError('Candidate first dev panel changed')
 if c.get('schema')==CONTINUATION:
  origin=c['original_parent_config'];check_origin_config(origin)
  if c.get('base_index_sha256')!=base_hashes or c.get('additive_train_index_sha256')!=delta_hashes or c.get('parent_panel_sha256')!=sha(panel_path):raise ValueError('Continuation index/panel drift')
  if not parent_path or not parent_sha or parent_sha!=c['parent_checkpoint_sha256'] or sha(parent_path)!=parent_sha:raise ValueError('Exact continuation parent checkpoint required')
  import torch
  parent=torch.load(parent_path,map_location='cpu',weights_only=True)
  if parent['config']!=origin or parent['panel_sha256']!=sha(panel_path) or c['parent_global_step']!=origin['parent_step']+parent['step']:raise ValueError('Continuation ancestry drift')
  evaluated(parent)
  from continue_expanded_curriculum import contract_parent, history_check
  contract_parent(parent,'n2',Path(panel_path).read_bytes(),base_hashes,dict(FILES),RENDERER)
  history_check(z['history'],z['attempts'],z['step'])
  for n,h in c['source_files'].items():
   if sha(PROTO/n)!=h:raise ValueError('Continuation dependency changed')
  if any(c['source_files'].get(k)!=v for k,v in FILES.items()):raise ValueError('Original shared source drift')
  return c['parent_global_step']+z['step'],origin,parent
 if additive or parent_path or parent_sha:raise ValueError('Original trainer cannot consume continuation deltas')
 check_origin_config(c)
 return c['parent_step']+z['step'],c,None

def key(r):return (r['role'],r['family'],r['index'])
def exact_original_music(z,first_panel,prior_n1_panel,support):
 if sha(prior_n1_panel)!=support['original_first_panel']['prior_frozen_plan_sha256']:raise ValueError('Exact original N1 baseline draw evidence required')
 source=json.loads(Path(first_panel).read_text());old=json.loads(Path(prior_n1_panel).read_text());a={key(r):r for r in source if r['role']=='music' and 'unavailable' not in r};b={key(r):r for r in old if r['role']=='music' and 'unavailable' not in r}
 if a!=b or len(a)!=22:raise ValueError('Original N2 music draws differ from verified first-panel baseline')
 ev=evaluated(z);rr=[r for r in ev['rows'] if r['role']=='music'];keys=[key(r) for r in rr]
 if len(keys)!=len(set(keys)) or set(keys)!=set(a):raise ValueError('Missing exact original music score coverage')
 energies=collections.defaultdict(float)
 for r in rr:energies[r['leakage_family']]+=r['digital']['baseline_energy']
 expected=support['original_first_panel']['per_component_baseline_energy']
 if set(energies)!=set(expected) or any(not math.isclose(energies[k],expected[k],rel_tol=1e-12,abs_tol=1e-12) for k in expected):raise ValueError('Existing candidate first-panel baseline energy changed')
 return rr

def checks(s,count,expected_count):
 return {'positive_support_30':s['positive_baseline_components']>=30,'nuisance_attenuation':(s['zero_candidate_with_positive_baseline'] or (s['digital_attenuation_db'] is not None and s['digital_attenuation_db']>=15)) and s['positive_baseline_family_median_attenuation_db'] is not None and s['positive_baseline_family_median_attenuation_db']>=15,'silent_baseline_no_false_activation':s['silent_baseline_false_active_blocks']==0,'no_invalid_or_missing':count==expected_count and s['invalid']==0}

def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--base-index',type=Path,action='append',required=True);ap.add_argument('--train-index',type=Path,action='append',default=[]);ap.add_argument('--supplemental-index',type=Path,action='append',required=True)
 for n in ('checkpoint','selection','first-dev-plan','prior-n1-dev-plan','renderer-dll','renderer-profile','output'):ap.add_argument('--'+n,type=Path,required=True)
 ap.add_argument('--checkpoint-sha256',required=True);ap.add_argument('--selection-sha256',required=True);ap.add_argument('--parent-checkpoint',type=Path);ap.add_argument('--parent-checkpoint-sha256');ap.add_argument('--dotnet',required=True);ap.add_argument('--validate-only',action='store_true');a=ap.parse_args()
 if a.output.exists():raise ValueError('Fresh candidate output required; do not overwrite scored result')
 if sha(a.checkpoint)!=a.checkpoint_sha256:raise ValueError('Candidate checkpoint changed')
 for n,h in FILES.items():
  if sha(PROTO/n)!=h:raise ValueError('Original metric/generator/model source changed')
 panel=pinned_json(BASE/'MUSIC_SECOND_THIRD_DEV_FROZEN_DRAWS.json',PANEL_SHA);support=pinned_json(BASE/'MUSIC_DEV_BASELINE_SUPPORT_RECEIPT.json',SUPPORT_SHA)
 if support['plan_sha256']!=PANEL_SHA or panel['renderer']!=RENDERER or support['renderer']!=RENDERER or panel['index_sha256']!=SUPPLEMENTAL_HASHES or panel['source_files']!=FILES or list(map(sha,a.supplemental_index))!=SUPPLEMENTAL_HASHES:raise ValueError('Supplemental frozen evidence changed')
 import torch,numpy as np
 torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
 from on_demand_curriculum import SourceBank,OnDemandGenerator,GeneratorConfig,_records,_split
 from recording_deck_curriculum import RecordingDeckSourceBank
 from train_expanded_curriculum import Head,predict,digital,valid_pcm,metric,summarize,canonical,digest,verify_opt
 from train_preliminary import renderer_identity
 from digital_replay import Renderer
 z=torch.load(a.checkpoint,map_location='cpu',weights_only=True);g,origin,parent=lineage(z,a.base_index,a.train_index,a.first_dev_plan,a.parent_checkpoint,a.parent_checkpoint_sha256)
 selection=pinned_json(a.selection,a.selection_sha256);validate_selection(selection,a.checkpoint_sha256,g,list(map(sha,a.base_index)),list(map(sha,a.train_index)))
 # Cross-partition and original identity closure across actual training inputs.
 for path in a.train_index:
  if any(_split(r['split'])!='train' for r in _records(path)[1]):raise ValueError('Training addition includes nontraining rows')
 train=SourceBank.from_indexes([*a.base_index,*a.train_index],cache_bytes=0);full=SourceBank.from_indexes([*a.base_index,*a.train_index,*a.supplemental_index],cache_bytes=0);RecordingDeckSourceBank(full)
 new=SourceBank.from_indexes(a.supplemental_index,cache_bytes=256*1024*1024)
 if len(new.rows)!=25 or any(r.role!='music' or r.split!='dev' for r in new.rows) or len(new.groups['dev','music'])!=25:raise ValueError('Expected exact supplemental music case bank')
 if any(full.component[r.id]!=train.component[r.id] or full.leakage_component[r.id]!=train.leakage_component[r.id] for r in train.rows):raise ValueError('Supplemental corpus overlaps prior family closure')
 if z['config'].get('schema')==CONTINUATION:
  from continue_expanded_curriculum import iter_exposures
  list(iter_exposures(parent['history'],train));list(iter_exposures(z['history'],train))
 else:
  from continue_expanded_curriculum import iter_exposures,history_check
  history_check(z['history'],z['attempts'],z['step']);list(iter_exposures(z['history'],train))
 original=exact_original_music(z,a.first_dev_plan,a.prior_n1_dev_plan,support)
 renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
 if renderer_identity(renderer)!=RENDERER:raise ValueError('Unchanged renderer required')
 head=Head(48,1,phase=True,signed=True,frequency_layout='ordered');head.load_state_dict(z['model'],strict=True);opt=torch.optim.Adam(head.parameters(),lr=origin['lr']);opt.load_state_dict(z['optimizer']);verify_opt(head,opt,g);head.eval()
 if a.validate_only:print('Candidate metadata, lineage, exact original baseline, independent split and optimizer state verified; no inference');return
 os.umask(0o077);a.output.mkdir(parents=True,exist_ok=False,mode=0o700);(a.output/'candidate-selection.json').write_bytes(a.selection.read_bytes())
 expected={(r['cohort'],r['id']):r for r in support['rows']};gen=OnDemandGenerator(new,seed=panel['seed'],config=GeneratorConfig());rows=[]
 with subprocess.Popen([renderer[2],str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
  pipe=Renderer(proc)
  with torch.inference_mode():
   for r in panel['rows']:
    if 'unavailable' in r:raise ValueError('Frozen case unavailable; no replacement selection')
    s=gen.sample(1,'dev',r['index'],roles=('music',),family=r['family']);lo,hi=s.score_start,s.score_stop
    if (digest(s.mixture.tobytes()),digest(s.targets.tobytes()),lo,hi)!=(r['mixture_sha256'],r['target_sha256'],r['score_start'],r['score_stop']) or s.metadata['sources'][0]['id']!=r['id']:raise ValueError('Frozen musical source draw changed')
    target=s.targets[2];ref=digital(pipe,target,lo,hi);base=digital(pipe,s.mixture,lo,hi);b=expected[(r['cohort'],r['id'])]
    if np.any(ref) or digest(base.tobytes())!=b['baseline_reference_sha256'] or float(np.sum(base**2))!=b['baseline_energy'] or int(np.sum(base.max(1)>0))!=b['baseline_active_blocks']:raise ValueError('Frozen baseline renderer drift')
    _,_,w=predict(head,torch.from_numpy(s.mixture[None]));out=w[0,1].numpy();cand=digital(pipe,out,lo,hi) if valid_pcm(out) and valid_pcm(w[0,0].numpy()) else None
    err=float(np.sum((out[:,lo:hi].astype(np.float64)-target[:,lo:hi])**2)/max(np.sum(s.mixture[:,lo:hi].astype(np.float64)**2),1e-30))
    rows.append({k:r[k] for k in ('id','family','leakage_family','index','role','cohort')}|{'digital':metric(ref,base,cand,target,lo,hi,'nuisance'),'waveform_error':err})
  proc.stdin.close();assert proc.wait(timeout=30)==0
 if len(rows)!=25:raise ValueError('Incomplete supplemental scoring')
 summaries={k:summarize(v,'n2')['music'] for k,v in [('original',original),('second',[r for r in rows if r['cohort']=='second']),('third',[r for r in rows if r['cohort']=='third']),('supplemental',rows),('combined',original+rows)]}
 if summaries['combined']['positive_baseline_components']!=support['combined_positive_components']:raise ValueError('Combined positive reference support drift')
 outcome={'scope':'single preselected N2 isolated music nuisance score; not complete Phase1, DnR or production qualification','candidate_checkpoint_sha256':a.checkpoint_sha256,'candidate_global_step':g,'selection_sha256':a.selection_sha256,'frozen_panel_sha256':PANEL_SHA,'baseline_receipt_sha256':SUPPORT_SHA,'renderer':RENDERER,'actual_training_index_sha256':[sha(p) for p in [*a.base_index,*a.train_index]],'summaries':summaries,'combined_music_nuisance_checks':checks(summaries['combined'],len(original)+len(rows),47),'original_existing_scores_reused':len(original),'supplemental_rows':rows,'full_phase1_pass':False}
 with (a.output/'candidate-score.json').open('xb') as f:f.write(canonical(outcome))
 print('candidate result',sha(a.output/'candidate-score.json'),json.dumps(outcome['combined_music_nuisance_checks']))
if __name__=='__main__':main()
