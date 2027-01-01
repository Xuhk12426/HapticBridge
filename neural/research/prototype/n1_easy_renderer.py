"""Actual renderer diagnostic for the frozen N1 easy-stage pair and isolated dev panels."""
import argparse
from pathlib import Path
import tempfile

import numpy as np
import torch
from n1_mixture_renderer import oracle_case, candidate_case, summarize_mixed
from train_n1_mixture_fork import parent_artifacts, recover_target
from train_n1_easy_objective_fork import verify_easy_lineage, easy_source_hash, SCHEMA, UPDATES
from train_n1_gain_diversity import bank_from_selection, canonical, digest, select_crop, model_hash
from train_dnr_prototype import exact_bytes, unique_json
from train_preliminary import renderer_identity, families


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','manifest','selection','parent-folder','census','easy-preflight','per-role-folder','clean-mean-folder','renderer-dll','renderer-profile','output'):
        p.add_argument('--'+k,type=Path,required=True)
    for k in ('parent-checkpoint-sha256','census-sha256','easy-preflight-sha256','per-role-sha256','clean-mean-sha256','dotnet'):
        p.add_argument('--'+k,required=True)
    a=p.parse_args();a.threads=4
    if a.output.exists():raise ValueError('Fresh diagnostic output required')
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    _,selected,_,prior,_,old,parent,_,binding=parent_artifacts(a)
    ready=unique_json(exact_bytes(a.easy_preflight,expected_sha=a.easy_preflight_sha256))
    b=ready['binding']
    if (ready['schema']!=SCHEMA or ready['optimizer_updates']!=0 or
        any(b[k]!=v for k,v in binding.items() if k!='updates') or b['updates']!=UPDATES or
        b['easy_source_sha256']!=easy_source_hash() or digest(canonical(ready['plan']))!=b['easy_plan_sha256']):
        raise ValueError('Frozen easy preflight mismatch')
    plan=ready['plan']
    models={'parent':(a.parent_checkpoint_sha256,parent.eval())}
    for name,folder,sha in [('per-role',a.per_role_folder,a.per_role_sha256),('clean-mean',a.clean_mean_folder,a.clean_mean_sha256)]:
        run,verified,head=verify_easy_lineage(folder,sha,ready)
        if run['objective']!=name or verified!=plan:raise ValueError('Unexpected candidate')
        models[name]=(sha,head)
    ids={r[k]['id'] for r in plan['fixed_pairs'] for k in ('primary','donor')}
    val=[r for role in ('dx','fx') for r in old['isolated_regression']['val/'+role]]
    ids|={r['id'] for r in val}
    chosen={k:[r for r in g if r['id'] in ids] for k,g in selected.items() if k[0] in ('train','val')}
    bank,decoded=bank_from_selection(a.root,chosen)
    if set(bank)!=ids or decoded!={i:prior[i] for i in ids}:raise ValueError('Exact decoded source mismatch')
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    if unique_json(exact_bytes(renderer[1]))['Strength']!=.35:raise ValueError('Unexpected renderer strength')
    panels={'train-fixed':[],'disclosed-isolated-dev':[]}
    for i,c in enumerate(plan['fixed_pairs']):
        d,f=recover_target(bank,c)
        panels['train-fixed'].append((d,f,{'index':i,'sources':[{'families':families(bank[c[k]['id']][0])} for k in ('primary','donor')],
            'ratio_db':c['pair']['requested_ratio_db'],'target_sha256':c['target_sha256']}))
    for i,c in enumerate(val):
        wave,_=select_crop(*bank[c['id']],c['crop_seed'])
        d,f=(wave,np.zeros_like(wave)) if c['role']=='dx' else (np.zeros_like(wave),wave)
        panels['disclosed-isolated-dev'].append((d,f,{'index':i,'sources':[{'families':families(bank[c['id']][0])}],
            'ratio_db':None,'role':c['role'],'target_sha256':digest(np.stack((d,f)).tobytes())}))
    result={'scope':'train-fixed overlap and original disclosed isolated dev only; no independent generalization, no N2/N3, no playback',
            'renderer':renderer_identity(renderer),'easy_preflight_sha256':a.easy_preflight_sha256,
            'models':{n:{'checkpoint_sha256':sha,'model_sha256':model_hash(h)} for n,(sha,h) in models.items()},
            'panels':{},'test_audio_accessed':0,'external_audio_accessed':0,'optimizer_updates':0}
    with tempfile.TemporaryDirectory(prefix='n1-easy-render-',dir=a.output.parent) as temp:
        folder=Path(temp)
        for name,cases in panels.items():
            oracle=[oracle_case(parent,d+f,d,f,renderer,folder,i) for i,(d,f,_) in enumerate(cases)]
            rows={}
            for arm,(_,head) in models.items():
                rows[arm]=[candidate_case(head,d+f,d,f,m,renderer,folder) for d,f,m in cases]
                for r,(_,_,m) in zip(rows[arm],cases):
                    r['active']=[m['role']] if 'role' in m else ['dx','fx']
            result['panels'][name]={'oracle_cases':len(oracle),'oracle_max_abs':max(r['max_abs_reconstruction_error'] for r in oracle),
                'rows':rows,'summary':{arm:summarize_mixed(r) for arm,r in rows.items()}}
    with a.output.open('xb') as f:f.write(canonical(result))


if __name__=='__main__':main()
