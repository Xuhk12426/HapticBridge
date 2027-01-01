#!/usr/bin/env python3
"""Separate frozen independent VCTK N1 nuisance-only evaluation.
No training, no first-panel changes, no final DnR or physical qualification.
Use exact existing Trainer WOLA/Head, digital renderer and metric/summarize.
Freeze source draws before any baseline or candidate scoring.
"""
import argparse,dataclasses,hashlib,json,math,sys,subprocess,time
from collections import Counter,defaultdict
from pathlib import Path
import numpy as np
INDEX_SHA='ed572d76fba127dbc8c70d1d340801ac52f29774e3054459e0c7ac10f1e3ac6a'
PLAN_SHA='bf927037e66d4ea4d78897e97c87113110db32709511b6935876310d9570bd92'
BASELINE_SHA='3446f6b24d1dcf6250bce9b83e17c343a796f86f2f75bc287fa226c02a09d650'
EXPECTED_RENDERER={'core':'693085299679c42a4d13da2ee3f4f38b30f2354cc08c0100128e5078c93e22fb','dll':'200f29dc6532f6ff967a8882abdbe275d1c468dd02c396329626d8700101fd5a','profile':'dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672'}
FILES={'causal_separator.py':'c106447688f3442eb81f9b506aa4d8460f8a2495f9909e0f0f1380680a2980a7','on_demand_curriculum.py':'ee618aaa4c01fba4e3b1a8aea10d28bafffbf23639189085d1e2ad40c2c0546e','subband.py':'ee5d9831cf5405faff2e496ce646840f212aa30c3f5da55c529c3bdd91456002','train_expanded_curriculum.py':'eff080216b5d18b58a13d0b05cca6a5e7ff924cdc78ea5ff127f612254240da3'}
ORIGINAL_CONFIG_SHA='1839b41b5e0bdee44212a791f7b9c84e08e46abf10bad7752c78a1ac4b325760'
ORIGINAL_PANEL_SHA='009f5358a16b1619119fbcffa9999787406620afa9fdd202279cb8d380c0b5f7'
ORIGINAL_INDEX_SHAS=['8c52f2c02ffc2ae02ab10c93d0e76d0eed05e9b9cb656158b437d2061eafa921','5ea504bfb4d9b313ead529e52005b7ee96d8a9d8f1120c44bfe92c74e0e1551d','4e834feb799a0a77b43609820c694ed065ccfa9de537618fdbf89cf4be844265','1d636f53f06612a820333600178b50cd20295370e1a31e73cf897cd4d63c9984','019ac5e8dafea611f7f4973025f127c2d1afe7171cabe282bb4fbd444fd6cc17']
CONTINUATION_SCHEMA='HB-EXPANDED-PHASE1-CONTINUATION-1'
CONTINUATION_FILES=FILES|{'continue_expanded_curriculum.py':'162947645a1561fb29cb1ffe86f1e2940a89dd6a649a133f6f7e75b402e6929a','recording_deck_curriculum.py':'45ef2be18a6dc231bf72375ae1ae7888439848c8e82f581db2cc81e82b7ac270','n1_mixture_objective_audit.py':'9772118041a72bd1dcac3fe725790d4758bf25a09b324d6acafeccd8098ebbc6','n1_n2_poc.py':'23ac863543c5caca3f1478f35cbea32085d76ceae4a368e01ba638bb6b11e00c','digital_replay.py':'cc14a79d3451c7aeba0507794fa42ae93e0af9081980122d146d4396f8fedd03','train_preliminary.py':'4b380090eace27e9039d2fa0311c29d268b31e12de3602f91c910b03645ad91d'}
SEED=20270180
PRIMARY='ordinary_role_independent';DIAG='native_level_diagnostic'
def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def digest(x):return hashlib.sha256(x).hexdigest()
def write_once(path,obj):
    raw=(json.dumps(obj,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        if path.read_bytes()!=raw:raise ValueError(f'Frozen result differs: {path}')
    else:
        with path.open('xb') as f:f.write(raw)
    return digest(raw)
def make_gens(bank,GeneratorConfig,OnDemandGenerator):
    return {PRIMARY:OnDemandGenerator(bank,seed=SEED,config=GeneratorConfig()),
            DIAG:OnDemandGenerator(bank,seed=SEED,config=GeneratorConfig(source_gain_db=(0.,0.)))}
def receipt(s,idx,fam,stratum):
    return {'stratum':stratum,'role':'speech','family':fam,'index':idx,
            'id':s.metadata['sources'][0]['id'],'leakage_family':s.metadata['sources'][0]['leakage_component'],
            'mixture_sha256':digest(s.mixture.tobytes()),'target_sha256':digest(s.targets.tobytes()),
            'score_start':s.score_start,'score_stop':s.score_stop,'metadata':s.metadata}
def freeze(bank,gens):
    panel=[]
    for name,gen in gens.items():
        seen=set()
        for i,(family,rows) in enumerate(bank.groups['dev','speech']):
            # The exact generator's explicit recording deck is a permutation
            # over each component, including the six-row transcript cluster.
            # Use one complete epoch per component, not two random utterances.
            expected={r.id for r in rows};got=set()
            for draw in range(i*len(rows),(i+1)*len(rows)):
                s=gen.sample(1,'dev',draw,roles=('speech',),family=family)
                r=receipt(s,draw,family,name)
                if r['id'] not in expected or r['id'] in got:raise ValueError('Explicit deck does not cover unique family recording')
                if s.targets[1:].any():raise ValueError('Only isolated dialogue permitted')
                got.add(r['id']);panel.append(r)
            if got!=expected:raise ValueError('Missing planned source')
            seen.update(got)
        if seen!=set(bank.by_id):raise ValueError('Missing VCTK source')
    return panel
def draw(gen,r):
    s=gen.sample(1,'dev',r['index'],roles=('speech',),family=r['family'])
    if receipt(s,r['index'],r['family'],r['stratum'])!=r:
        # JSON round trip list/tuple representation is equivalent; compare
        # canonical JSON to enforce every metadata field as well as waveform.
        if json.dumps(receipt(s,r['index'],r['family'],r['stratum']),sort_keys=True)!=json.dumps(r,sort_keys=True):raise ValueError('Frozen draw or metadata drift')
    if s.targets[1:].any():raise ValueError('N1 speech target residual must be silence')
    return s
def gates(n,rows):
    # Copied from exact existing train_expanded_curriculum.evaluate for
    # nuisance-only subset. Never report full Phase 1 gate or physical metrics.
    return {'independent_support':n['positive_baseline_components']>=30,
       'nuisance_attenuation':(n['zero_candidate_with_positive_baseline'] or (n['digital_attenuation_db'] is not None and n['digital_attenuation_db']>=15)) and n['positive_baseline_family_median_attenuation_db'] is not None and n['positive_baseline_family_median_attenuation_db']>=15,
       'no_invented_output':n['silent_baseline_false_active_blocks']==0,
       'no_invalid_or_missing':len(rows)==108 and n['invalid']==0}
def canonical(j):return (json.dumps(j,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
def validate_original_config(cfg):
    if digest(canonical(cfg))!=ORIGINAL_CONFIG_SHA or cfg.get('index_sha256')!=ORIGINAL_INDEX_SHAS or cfg.get('source_files')!=FILES or cfg.get('renderer')!=EXPECTED_RENDERER or cfg.get('stage')!='n1':raise ValueError('Exact original N1 checkpoint config mismatch')

def verify_gate(z,panel,global_parent=None):
    step=z.get('step');evals=z.get('evaluations',[])
    if type(step) is not int or step<=0 or z.get('panel_sha256')!=ORIGINAL_PANEL_SHA or not evals or evals[-1].get('step')!=step or sum(e.get('step')==step for e in evals)!=1:raise ValueError('Require positive exact evaluated checkpoint on original frozen panel')
    entry=evals[-1]
    if global_parent is not None and entry.get('global_step')!=global_parent+step:raise ValueError('Continuation global step mismatch')
    ev=entry.get('evaluation',{});checks=ev.get('phase1_component_checks',{});su=ev.get('summary',{})
    if not {'speech','effects','music'}.issubset(su):raise ValueError('Incomplete original evaluation summary')
    fx=su['effects'];n=su['speech'];missing=[r for r in panel if 'unavailable' in r];actual=ev.get('rows',[])
    key=lambda r:(r['role'],r['family'],r['index'])
    if [key(r) for r in actual]!=[key(r) for r in panel if 'unavailable' not in r] or ev.get('unavailable')!=missing:raise ValueError('Original evaluation coverage differs from frozen panel')
    wanted={'independent_support':fx['supported_families']>=30 and fx['quiet_supported_families']>=20 and n['positive_baseline_components']>=30,
      'physical_retention':all(fx[k] is not None and fx[k]>=.9 for k in ('strict_recall','family_macro_strict')),
      'quiet_retention':all(fx[k] is not None and fx[k]>=.9 for k in ('quiet_recall','family_macro_quiet')),
      'nuisance_attenuation':(n['zero_candidate_with_positive_baseline'] or (n['digital_attenuation_db'] is not None and n['digital_attenuation_db']>=15)) and n['positive_baseline_family_median_attenuation_db'] is not None and n['positive_baseline_family_median_attenuation_db']>=15,
      'no_invented_output':n['silent_baseline_false_active_blocks']==0 and fx['unsupported_active_blocks']==0,
      'onsets':fx['onsets'][1]>0 and fx['onsets'][0]/fx['onsets'][1]>=.9,
      'direction_if_supported':fx['direction_reversed']==0 and (fx['directional_blocks']==0 or fx['direction_retained']/fx['directional_blocks']>=.9),
      'no_invalid_or_missing':not missing and all(v['invalid']==0 for v in su.values())}
    if checks!=wanted or any(type(v) is not bool for v in checks.values()) or ev.get('phase1_component_pass') is not all(wanted.values()):raise ValueError('Original evaluated Phase1 gate receipt mismatch')
    return wanted

def verify_history(z,bank):
    history=z.get('history',[]);step=z['step'];attempts=z.get('attempts')
    if type(attempts) is not int or len(history)!=attempts or [h.get('attempt') for h in history]!=list(range(1,attempts+1)) or [h['step'] for h in history if 'step' in h]!=list(range(1,step+1)):raise ValueError('Training history chronology mismatch')
    for h in history:
        if ('step' in h)==('failed' in h):raise ValueError('Training history ambiguity')
        if 'step' not in h:continue
        if not h.get('exposure'):raise ValueError('No successful training exposure receipt')
        for item in h['exposure']:
            meta=item['metadata']
            if meta.get('split')!='train' or meta.get('phase')!=1 or len(meta['sources'])!=1:raise ValueError('Unexpected exposure scope')
            src=meta['sources'][0];row=bank.by_id.get(src['id'])
            if row is None or row.split!='train' or row.role!=item['role'] or row.role!=src['role'] or row.sha256!=src['source_sha256']:raise ValueError('Candidate training exposure outside approved bank')

def validate_candidate(z,proto,base_paths,additive_paths,orig_panel_path,vctk_path,parent_state=None,parent_sha=None):
    from on_demand_curriculum import SourceBank,_records,_split
    if [sha(x) for x in base_paths]!=ORIGINAL_INDEX_SHAS:raise ValueError('Exact ordered original five input indices required')
    if sha(orig_panel_path)!=ORIGINAL_PANEL_SHA:raise ValueError('Exact original development plan required')
    panel=json.loads(orig_panel_path.read_bytes());cfg=z.get('config',{})
    base=SourceBank.from_indexes(base_paths)
    if cfg.get('schema')==CONTINUATION_SCHEMA:
        ocfg=cfg.get('original_parent_config',{});validate_original_config(ocfg)
        if base.census()!=ocfg['bank_census']:raise ValueError('Original training census drift')
        if cfg.get('scope')!='supplemental Phase-1 research continuation only' or cfg.get('stage')!='n1' or cfg.get('phase')!=1 or cfg.get('selection_schema')!='HB-PHASE1-ALTERNATING-RECORDING-DECK-1' or cfg.get('renderer')!=EXPECTED_RENDERER or cfg.get('source_files')!=CONTINUATION_FILES or cfg.get('parent_panel_sha256')!=ORIGINAL_PANEL_SHA or cfg.get('base_index_sha256')!=ORIGINAL_INDEX_SHAS:raise ValueError('Continuation schema/contract mismatch')
        for n,h in CONTINUATION_FILES.items():
            if sha(proto/n)!=h:raise ValueError('Exact continuation source differs: '+n)
        for k in ('roles','seed','dev_seed','loss','lr','threads','quiet_rms','music_replay_every'):
            if cfg.get(k)!=ocfg[k]:raise ValueError('Continuation changed original training contract: '+k)
        if parent_state is None or parent_sha!=cfg.get('parent_checkpoint_sha256'):raise ValueError('Exact evaluated continuation parent checkpoint required')
        validate_original_config(parent_state.get('config',{}));verify_gate(parent_state,panel);verify_history(parent_state,base)
        global_parent=ocfg['parent_step']+parent_state['step']
        if cfg.get('parent_global_step')!=global_parent or not 0<z.get('step',0)<=cfg.get('additional_update_budget',0):raise ValueError('Continuation optimizer step contract mismatch')
        if [sha(x) for x in additive_paths]!=cfg.get('additive_train_index_sha256'):raise ValueError('Exact ordered checkpoint additive index inputs required')
        for path in additive_paths:
            _,rr=_records(path)
            if not rr or any(_split(r['split'])!='train' for r in rr):raise ValueError('Additive input is not train-only')
        train=SourceBank.from_indexes(base_paths+additive_paths)
        if train.census()!=cfg.get('train_census'):raise ValueError('Continuation train census mismatch')
    else:
        validate_original_config(cfg)
        if additive_paths or parent_state is not None or base.census()!=cfg['bank_census']:raise ValueError('Unexpected original N1 checkpoint inputs')
        train=base;global_parent=None
    # Complete closure uses every original + additive index and the independent
    # VCTK dev index, not only the asserted checkpoint code hashes.
    full=SourceBank.from_indexes(base_paths+additive_paths+[vctk_path])
    vctk=SourceBank.from_indexes([vctk_path])
    for row in vctk.rows:
        if full.by_id[row.id].split!='dev':raise ValueError('VCTK has been exposed to training')
    verify_history(z,train);checks=verify_gate(z,panel,global_parent)
    return {'schema':cfg.get('schema','original'), 'evaluated_step':z['step'],'global_step':(cfg['parent_step'] if global_parent is None else global_parent)+z['step'],'original_phase1_checks':checks,'original_panel_sha256':ORIGINAL_PANEL_SHA,'training_index_sha256':[sha(x) for x in base_paths+additive_paths],'heldout_closure':'PASS'}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('freeze','baseline','score'));p.add_argument('--repo',type=Path,required=True);p.add_argument('--index',type=Path,required=True);p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path)
    p.add_argument('--checkpoint',type=Path);p.add_argument('--checkpoint-sha256');p.add_argument('--baseline-receipt',type=Path);p.add_argument('--base-index',type=Path,action='append',default=[]);p.add_argument('--additive-index',type=Path,action='append',default=[]);p.add_argument('--original-dev-plan',type=Path);p.add_argument('--parent-checkpoint',type=Path);p.add_argument('--selection-reason');p.add_argument('--renderer-dll',type=Path);p.add_argument('--renderer-profile',type=Path);p.add_argument('--dotnet');p.add_argument('--threads',type=int,default=1)
    a=p.parse_args();proto=a.repo.resolve()/'neural/research/prototype';sys.path.insert(0,str(proto))
    for n,h in FILES.items():
        if sha(proto/n)!=h:raise ValueError('Exact active metric/generator/model file changed: '+n)
    if sha(a.index)!=INDEX_SHA:raise ValueError('Exact frozen VCTK source index mismatch')
    from on_demand_curriculum import SourceBank,OnDemandGenerator,GeneratorConfig
    bank=SourceBank.from_indexes([a.index],cache_bytes=256*1024*1024)
    if len(bank.rows)!=108 or any(r.split!='dev' or r.role!='speech' for r in bank.rows) or len(bank.groups['dev','speech'])!=35:raise ValueError('VCTK independent source identity mismatch')
    gens=make_gens(bank,GeneratorConfig,OnDemandGenerator)
    if a.mode=='freeze':
        plan={'scope':'N1-only second independent corpus dev extension: ordinary primary, separate native-level diagnostic; no training or representative qualification','index_sha256':INDEX_SHA,'source_files':FILES,'renderer':EXPECTED_RENDERER,'seed':SEED,'configs':{k:dataclasses.asdict(v.config) for k,v in gens.items()},'bank_census':bank.census(),'planned_gates':{'pooled_attenuation_db':15,'independent_positive_component_median_db':15,'positive_baseline_components':30,'silent_baseline_false_active_blocks':0,'invalid_or_missing_cases':0},'primary_stratum':PRIMARY,'diagnostic_stratum':DIAG,'rows':freeze(bank,gens)}
        h=write_once(a.plan,plan);print('FROZEN',h,'rows',len(plan['rows']),'components',len(bank.groups['dev','speech']),flush=True);return
    if not all((a.output,a.renderer_dll,a.renderer_profile,a.dotnet)):raise ValueError('Output and exact renderer paths required')
    if sha(a.plan)!=PLAN_SHA:raise ValueError('Exact independent frozen plan digest mismatch')
    plan=json.load(open(a.plan))
    if plan['index_sha256']!=INDEX_SHA or plan['source_files']!=FILES or plan['renderer']!=EXPECTED_RENDERER or plan['seed']!=SEED or len(plan['rows'])!=216:raise ValueError('Frozen plan identity')
    # Require source coverage in both strata independently.
    for k in gens:
        rr=[r for r in plan['rows'] if r['stratum']==k]
        if len(rr)!=108 or {r['id'] for r in rr}!=set(bank.by_id):raise ValueError('Invalid source coverage')
    import torch
    torch.set_num_threads(a.threads);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    from train_expanded_curriculum import predict,digital,metric,summarize,valid_pcm,make_targets,Head
    from train_preliminary import renderer_identity
    from digital_replay import Renderer
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    if renderer_identity(renderer)!=EXPECTED_RENDERER:raise ValueError('Pinned real renderer differs')
    head=None;stage=None;expected_baseline={}
    if a.mode=='score':
        if not a.baseline_receipt or sha(a.baseline_receipt)!=BASELINE_SHA:raise ValueError('Exact independently measured baseline receipt required')
        br=json.load(open(a.baseline_receipt))
        if br['panel_sha256']!=PLAN_SHA or br['renderer']!=EXPECTED_RENDERER or br['mode']!='baseline' or len(br['rows'])!=216:raise ValueError('Baseline receipt identity mismatch')
        expected_baseline={(r['stratum'],r['id']):(r['baseline_energy'],r['baseline_active_blocks']) for r in br['rows']}
        if len(expected_baseline)!=216:raise ValueError('Duplicate baseline rows')
        if not a.checkpoint or not a.checkpoint_sha256 or sha(a.checkpoint)!=a.checkpoint_sha256:raise ValueError('Exact evaluated checkpoint identity required')
        z=torch.load(a.checkpoint,map_location='cpu',weights_only=True)
        if not a.original_dev_plan or not a.base_index or not a.selection_reason or not a.selection_reason.strip():raise ValueError('Exact original input indices, original dev plan and prior-panel candidate selection reason required')
        parent_state=None;parent_sha=None
        if a.parent_checkpoint:
            parent_sha=sha(a.parent_checkpoint)
            if parent_sha!=z.get('config',{}).get('parent_checkpoint_sha256'):raise ValueError('Continuation parent SHA mismatch')
            parent_state=torch.load(a.parent_checkpoint,map_location='cpu',weights_only=True)
        candidate_contract=validate_candidate(z,proto,a.base_index,a.additive_index,a.original_dev_plan,a.index,parent_state,parent_sha)
        selection={'scope':'single checkpoint selected on original evaluated panel before any VCTK candidate inference','checkpoint_sha256':a.checkpoint_sha256,'original_panel_sha256':ORIGINAL_PANEL_SHA,'vctk_panel_sha256':PLAN_SHA,'selection_reason':a.selection_reason.strip(),'candidate_contract':candidate_contract}
        write_once(a.plan.with_name('vctk_primary_candidate_selection.json'),selection)
        head=Head(48,1,phase=True,signed=True,frequency_layout='ordered');head.load_state_dict(z['model'],strict=True);head.eval();stage=z['step']
    rows=[];start=time.monotonic();dll,profile,dotnet=renderer
    with subprocess.Popen([dotnet,str(dll),'reference-pipe',str(profile)],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc)
        with torch.inference_mode():
            for r in plan['rows']:
                s=draw(gens[r['stratum']],r);lo,hi=s.score_start,s.score_stop
                target=make_targets(s,'n1')[0,1].numpy()
                ref=digital(pipe,target,lo,hi);base=digital(pipe,s.mixture,lo,hi)
                if np.any(ref):raise ValueError('Speech-only clean residual must render silence')
                brief={k:r[k] for k in ('stratum','role','family','leakage_family','index','id')}
                if head is not None and expected_baseline[(r['stratum'],r['id'])]!=(float(np.sum(base**2)),int(np.sum(base.max(1)>0))):raise ValueError('Digital baseline changed since frozen receipt')
                if head is None:
                    rows.append(brief|{'baseline_energy':float(np.sum(base**2)),'baseline_active_blocks':int(np.sum(base.max(1)>0))})
                else:
                    x=torch.from_numpy(s.mixture[None]);_,_,w=predict(head,x);out=w[0,1].numpy()
                    cand=digital(pipe,out,lo,hi) if valid_pcm(out) and valid_pcm(w[0,0].numpy()) else None
                    err=float(np.sum((out[:,lo:hi].astype(np.float64)-target[:,lo:hi])**2)/max(np.sum(s.mixture[:,lo:hi].astype(np.float64)**2),1e-30))
                    rows.append(brief|{'digital':metric(ref,base,cand,target,lo,hi,'nuisance'),'waveform_error':err})
                if len(rows)%36==0:print(a.mode,len(rows),'/',len(plan['rows']),'seconds',round(time.monotonic()-start,2),flush=True)
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError('Actual renderer failed')
    sums={}
    for stratum in gens:
        rr=[r for r in rows if r['stratum']==stratum]
        if head is None:
            energy=defaultdict(float)
            for r in rr:energy[r['leakage_family']]+=r['baseline_energy']
            sums[stratum]={'examples':len(rr),'independent_components':len(energy),'positive_baseline_components':sum(v>0 for v in energy.values()),'silent_baseline_examples':sum(r['baseline_energy']==0 for r in rr),'pooled_baseline_energy':sum(energy.values()),'support_30_pass':sum(v>0 for v in energy.values())>=30}
        else:
            n=summarize(rr,'n1')['speech'];checks=gates(n,rr)
            sums[stratum]={'summary':n,'nuisance_only_checks':checks,'nuisance_only_pass':all(checks.values())}
    out={'scope':plan['scope'],'mode':a.mode,'panel_sha256':sha(a.plan),'renderer':EXPECTED_RENDERER,'checkpoint_sha256':a.checkpoint_sha256,'evaluated_step':stage,'seconds':time.monotonic()-start,'strata':sums,'rows':rows,'qualification':'nuisance-only independent VCTK extension; primary ordinary stratum not replaced by native diagnostic, no full Phase1 or representative qualification'}
    if head is not None:out['baseline_receipt_sha256']=BASELINE_SHA;out['candidate_contract']=candidate_contract;out['selection_sha256']=sha(a.plan.with_name('vctk_primary_candidate_selection.json'))
    # Result wall time differs each rerun; explicit fresh output target.
    write_once(a.output,out)
    print(json.dumps(sums,sort_keys=True),flush=True)
if __name__=='__main__':main()
