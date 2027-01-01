"""Frozen completed moderate descendants, actual renderer and fresh source-only dev."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

import torch
import numpy as np
from train_n1_moderate_diversity import (SCHEMA, UPDATES, PARENT_GLOBAL, MILESTONES, source_hash,
    source_manifest, new_bank, order, eligible_pair, recover_parent)
from train_n1_mixture_fork import parent_artifacts,recover_target
from train_n1_waveform_fork import restore_fork,snapshot_receipts
from train_n1_gain_diversity import canonical,digest,model_hash,bank_from_selection,select_crop
from train_dnr_prototype import exact_bytes,unique_json
from train_preliminary import decode, families, renderer_identity
from n1_mixture_renderer import oracle_case,candidate_case,summarize_mixed
from digital_replay import Renderer
from subband import Head

DEV_SCHEMA='HB-N1-MODERATE-DEV-1'


def dev_design(rows,manifest_sha):
    # Source identities and pair order frozen BEFORE training. Exact crop
    # support is recovered solely from the same predeclared input-only
    # routine as train preflight after both checkpoints; no substitutions.
    fresh=[r for r in rows if r['split']=='dev' and not r['reserve']]
    ds=order('fresh-dev-dx',[r['id'] for r in fresh if r['role']=='dx'])
    fs=order('fresh-dev-fx',[r['id'] for r in fresh if r['role']=='fx'])
    if len(ds)!=4 or len(fs)!=4:raise ValueError('Expected four independent pairs')
    return {'schema':DEV_SCHEMA,'manifest_sha256':manifest_sha,'pair_ids':list(map(list,zip(ds,fs))),
        'training_source_hash':source_hash(),'evaluation_source_sha256':digest(Path(__file__).read_bytes()),
        'geometry':'eligible_pair fixed actual native RMS rank; two nonoverlap 200ms scored windows each; 0/-6 ratios, no replacement after infeasibility',
        'audio_accessed':0,'scope':'fresh supplemental development, not representative DnR or test'}


def verify_descendant(folder,sha,pf,pfsha,arm):
    run=unique_json(exact_bytes(folder/'run.json'));result=unique_json(exact_bytes(folder/'result.json'))
    plan=unique_json(exact_bytes(folder/'plan.json',expected_sha=run['plan_sha256']))
    if (pf['config']['source_sha256']!=source_hash() or run!={**pf['config'],'arm':arm,'preflight_sha256':pfsha}
        or run['schema']!=SCHEMA or run['updates']!=UPDATES or run['parent_global_step']!=PARENT_GLOBAL
        or result['config']!=run or result['checkpoint_sha256']!=sha or plan!=pf['plan']
        or result['dev_audio_accessed']!=0 or result['test_audio_accessed']!=0):
        raise ValueError('Completed moderate descendant provenance mismatch')
    h=Head(48,1,phase=True,signed=True,frequency_layout='ordered')
    opt=torch.optim.Adam(h.parameters(),lr=run['lr'])
    cp=restore_fork(folder/'current.pt',sha,h,opt,run)
    rs=snapshot_receipts(folder)
    if (cp['cursor']!=UPDATES or cp['global_step']!=PARENT_GLOBAL+UPDATES or
        set(rs)!={str(i) for i in MILESTONES} or rs[str(UPDATES)]!=sha or
        rs!=result['evaluated_checkpoint_sha256'] or result['final']!=cp['evaluations'][-1]['evaluations'] or
        result['interim']!=cp['evaluations'][:-1] or
        [(v['step'],v['global_step']) for v in cp['evaluations']]!=[(i,PARENT_GLOBAL+i) for i in MILESTONES] or
        any(z['case_sha256']!=digest(canonical(r)) or z['mixed_input']!=r['mixed'] for z,r in zip(cp['history'],plan['updates'][arm]))):
        raise ValueError('Completed history/milestone provenance drift')
    for i,hsh in rs.items():exact_bytes(folder/f'evaluated-local{int(i):03d}-global{PARENT_GLOBAL+int(i):04d}.pt',expected_sha=hsh,cap=128*1024**2)
    return h.eval(),run


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=('freeze','evaluate'),required=True)
    for k in ('new-manifest','output'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--new-manifest-sha256',required=True)
    for k in ('root','manifest','selection','parent-folder','census','easy-preflight','easy-parent','new-root',
              'preflight','dev-design','fixed-folder','diverse-folder','renderer-dll','renderer-profile'):
        p.add_argument('--'+k,type=Path)
    for k in ('parent-checkpoint-sha256','census-sha256','easy-preflight-sha256','easy-parent-sha256','preflight-sha256',
              'dev-design-sha256','fixed-sha256','diverse-sha256','dotnet'):
        p.add_argument('--'+k)
    a=p.parse_args();a.threads=4
    if a.output.exists():raise ValueError('Fresh output only')
    rows=source_manifest(exact_bytes(a.new_manifest,expected_sha=a.new_manifest_sha256))
    design=dev_design(rows,a.new_manifest_sha256)
    if a.mode=='freeze':
        with a.output.open('xb') as f:f.write(canonical(design))
        return
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if unique_json(exact_bytes(a.dev_design,expected_sha=a.dev_design_sha256))!=design:raise ValueError('Dev source protocol drift')
    pf=unique_json(exact_bytes(a.preflight,expected_sha=a.preflight_sha256))
    # Verify both exact completed descendant and parent before reading any dev audio.
    h1,r1=verify_descendant(a.fixed_folder,a.fixed_sha256,pf,a.preflight_sha256,'fixed')
    h2,r2=verify_descendant(a.diverse_folder,a.diverse_sha256,pf,a.preflight_sha256,'diverse')
    if {k:v for k,v in r1.items() if k!='arm'}!={k:v for k,v in r2.items() if k!='arm'}:raise ValueError('Mismatched arms')
    _,selected,_,prior,_,old,_,_,_=parent_artifacts(a)
    ready=unique_json(exact_bytes(a.easy_preflight,expected_sha=a.easy_preflight_sha256))
    h0,_,easy=recover_parent(a,ready)
    if model_hash(h0)!=pf['config']['parent_model_sha256']:raise ValueError('Exact ancestor drift')
    models={'parent':(a.easy_parent_sha256,h0.eval()),'fixed':(a.fixed_sha256,h1),'diverse':(a.diverse_sha256,h2)}
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    if renderer_identity(renderer)!=pf['config']['renderer_identity']:raise ValueError('Actual renderer drift')
    train,rc=new_bank(a.new_root,rows,prior)
    if rc!=pf['decoded_train_receipts']:raise ValueError('Train decode mismatch')
    dev={};devrc={}
    for r in rows:
        if r['split']!='dev' or r['reserve']:continue
        pcm,dr=decode(a.new_root,r)
        if dr['decoded_sha256']!=r['expected_decoded_sha256'] or dr['decoded_sha256'] in [z['decoded_sha256'] for z in list(prior.values())+list(rc.values())+list(devrc.values())]:
            raise ValueError('Fresh reviewed dev decode mismatch')
        dev[r['id']]=(r,pcm);devrc[r['id']]=dr
    # Input-only realization precedes any model predictions; no model scores
    # can enter source window selection. Preserve infeasible cases as missing.
    fresh=[];rejected=[];cache={}
    with subprocess.Popen([a.dotnet,str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc)
        for d,f in design['pair_ids']:
            cases=eligible_pair(dev,dev[d][0],dev[f][0],cache,pipe)
            if cases is None:rejected.append([d,f]);continue
            fresh.extend(cases)
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError('Reference pipe failed')
    panels={}
    for name,cases,bank in [('new-training',pf['plan']['novel_fixed_cases'],train),('fresh-moderate-dev',fresh,dev)]:
        z=[]
        for i,c in enumerate(cases):
            d,f=recover_target(bank,c);m={'index':i,'sources':[{'families':families(bank[c[k]['id']][0])} for k in ('primary','donor')],
                'ratio_db':c['pair']['requested_ratio_db'],'target_sha256':c['target_sha256']}
            z.append((d,f,m))
        panels[name]=z
    old_ids={c['id'] for role in ('dx','fx') for c in old['isolated_regression']['val/'+role]}
    chosen={k:[r for r in rr if r['id'] in old_ids] for k,rr in selected.items() if k[0]=='val'}
    oldbank,oldrc=bank_from_selection(a.root,chosen)
    if set(oldbank)!=old_ids or oldrc!={i:prior[i] for i in old_ids}:raise ValueError('Old isolated dev drift')
    z=[]
    for i,c in enumerate([r for role in ('dx','fx') for r in old['isolated_regression']['val/'+role]]):
        w,_=select_crop(*oldbank[c['id']],c['crop_seed']);d,f=(w,np.zeros_like(w)) if c['role']=='dx' else (np.zeros_like(w),w)
        z.append((d,f,{'index':i,'sources':[{'families':families(oldbank[c['id']][0])}], 'ratio_db':None,'role':c['role'],
                     'target_sha256':digest(np.stack((d,f)).tobytes())}))
    panels['disclosed-isolated-dev']=z
    result={'scope':'actual renderer; fresh custom 4-family-pair dev only, not DnR representative or test',
        'preflight_sha256':a.preflight_sha256,'dev_design_sha256':a.dev_design_sha256,'renderer':renderer_identity(renderer),
        'models':{n:{'checkpoint_sha256':sha,'model_sha256':model_hash(h)} for n,(sha,h) in models.items()},
        'dev_source_realized':fresh,'dev_rejected_pairs':rejected,'dev_decode_receipts':devrc,'panels':{},'test_audio_accessed':0,'optimizer_updates':0}
    # Write source-only realized immutable plan *before* model scoring.
    source_path=a.output.with_name(a.output.stem+'-realized-dev.json')
    with source_path.open('xb') as out:out.write(canonical({'design':design,'cases':fresh,'rejected':rejected,'decoded':devrc}))
    result['dev_realized_sha256']=digest(source_path.read_bytes())
    with tempfile.TemporaryDirectory(prefix='hb-n1-moderate-render-',dir=a.output.parent) as temp:
        folder=Path(temp)
        for name,cases in panels.items():
            if not cases:
                result['panels'][name]={'cases':0,'scope':'no input-feasible dev pairs; no scoring'};continue
            oracle=[oracle_case(h0,d+f,d,f,renderer,folder,i) for i,(d,f,_) in enumerate(cases)]
            by={}
            for arm,(_,head) in models.items():
                by[arm]=[candidate_case(head,d+f,d,f,m,renderer,folder) for d,f,m in cases]
                for row,(_,_,m) in zip(by[arm],cases):row['active']=[m['role']] if 'role' in m else ['dx','fx']
            result['panels'][name]={'oracle_cases':len(oracle),'oracle_max_abs':max(x['max_abs_reconstruction_error'] for x in oracle),
                'rows':by,'summary':{arm:summarize_mixed(r) for arm,r in by.items()}}
    with a.output.open('xb') as f:f.write(canonical(result))

if __name__=='__main__':main()
