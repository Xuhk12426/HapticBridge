"""Matched learned finite correction comparison, exact diverse912 ancestry.

Original radius versus one source-derived q99 radius, both 196-parameter
zero-initialized correction branch, matched identical 96 actual updates.
No external/test, no production or gain controls. Fresh dev metadata must
be frozen before training; no dev waveform decoding in either arm.
"""
import argparse,copy,io,json,random,shutil,time
from pathlib import Path
import numpy as np
import torch

from n1_signed_range_branch import RangeHead,inherit,LEGACY,Q99
from train_dnr_prototype import exact_bytes,unique_json
from train_n1_mixture_fork import parent_artifacts,recover_target,stft,PCM_MIN,PCM_MAX
from train_n1_gain_diversity import canonical,digest,model_hash,bank_from_selection
from train_n1_easy_objective_fork import terms,fixed_metrics
from train_n1_moderate_diversity import source_manifest,new_bank,source_hash as prior_hash
from n1_moderate_renderer import verify_descendant
from train_n1_waveform_fork import restore_fork
from causal_separator import full_sequence,Stream
from n1_n2_poc import SoloStage
from train_preliminary import families,CONTEXT,SCORE

SCHEMA='HB-N1-SIGNED-RANGE-BRANCH-1'
PARENT=912;UPDATES=96;MILESTONES=(48,96)
CAPACITY_PLAN='336efa9ad6d193384eb4b92d07b93a8ef32f2f9c57abc8eb406ba09cb6caf198'


def source_hash():
    return digest(canonical({'self':digest(Path(__file__).read_bytes()),'branch':digest(Path(__file__).with_name('n1_signed_range_branch.py').read_bytes()),
        'prior':prior_hash(),'verification':digest(Path(__file__).with_name('n1_moderate_renderer.py').read_bytes())}))


def check_optimizer(h,opt,cursor):
    named=dict(h.named_parameters())
    expected={p for name,p in named.items() if cursor or not name.startswith('correction_branch.')}
    if set(opt.state)!=expected:raise ValueError('Named Adam partition changed')
    for name,p in named.items():
        if p not in expected:continue
        st=opt.state[p];step=cursor if name.startswith('correction_branch.') else PARENT+cursor
        if float(st['step'])!=step or any(st[k].shape!=p.shape or st[k].dtype!=p.dtype or not torch.isfinite(st[k]).all()
            for k in ('exp_avg','exp_avg_sq')):raise ValueError('Invalid per-parameter Adam step or moments')


def attach_optimizer(parent,old,h):
    if len(old.param_groups)!=1:raise ValueError('One original Adam group required')
    opt=torch.optim.Adam(h.parameters(),lr=old.param_groups[0]['lr'])
    for k,v in old.param_groups[0].items():
        if k!='params':opt.param_groups[0][k]=copy.deepcopy(v)
    source=dict(parent.named_parameters())
    for name,p in h.named_parameters():
        if name in source:
            if not torch.equal(p,source[name]):raise ValueError('Warm model state drift')
            opt.state[p]=copy.deepcopy(old.state[source[name]])
        elif not name.startswith('correction_branch.'):raise ValueError('Unexpected new parameter')
    check_optimizer(h,opt,0)
    return opt


def prepare(a):
    _,selected,_,prior,_,_,_,_,_=parent_artifacts(a)
    pf=unique_json(exact_bytes(a.moderate_preflight,expected_sha=a.moderate_preflight_sha256))
    parent,pc=verify_descendant(a.moderate_parent,a.moderate_parent_sha256,pf,a.moderate_preflight_sha256,'diverse')
    oldopt=torch.optim.Adam(parent.parameters(),lr=pc['lr'])
    restore_fork(a.moderate_parent/'current.pt',a.moderate_parent_sha256,parent,oldopt,pc)
    capacity=unique_json(exact_bytes(a.capacity_plan,expected_sha=CAPACITY_PLAN))
    if capacity['retained_bound_candidates']['tied_effect_power_q0.99']!=Q99 or capacity['preflight_sha256']!=a.moderate_preflight_sha256:
        raise ValueError('Actual source-derived q99 binding mismatch')
    ids=set(pf['decoded_old_receipts']);picked={k:[r for r in rr if r['id'] in ids] for k,rr in selected.items() if k[0]=='train'}
    oldbank,rc=bank_from_selection(a.root,picked)
    if rc!=pf['decoded_old_receipts']:raise ValueError('Previous old replay decode drift')
    rows=source_manifest(exact_bytes(a.new_manifest,expected_sha=a.new_manifest_sha256))
    novel={c[k]['id'] for c in pf['plan']['novel_fixed_cases'] for k in ('primary','donor')}
    bank,rc=new_bank(a.new_root,[r for r in rows if r['id'] in novel],prior)
    if rc!={i:pf['decoded_train_receipts'][i] for i in novel}:raise ValueError('Previous new source decode drift')
    targets={}
    for r in pf['plan']['updates']['diverse']:
        for c in r['batch']:
            v=recover_target(oldbank if c['bank']=='old' else bank,c)
            if digest(v.tobytes())!=c['target_sha256']:raise ValueError('Exact target drift')
            targets[c['target_sha256']]=v
    mixed=[{**c,'easy_pair':i//4} for i,c in enumerate(pf['plan']['novel_fixed_cases'])]
    plan={'updates':[{'step':r['step'],'global_step':PARENT+r['step'],'mixed':r['mixed'],'batch':r['batch']} for r in pf['plan']['updates']['diverse']],
        'fixed_pairs':mixed,'scope':'same previous 96 diverse case schedule, half isolated, no source or loss change'}
    common={'schema':SCHEMA,'source_sha256':source_hash(),'parent_checkpoint_sha256':a.moderate_parent_sha256,
        'parent_global_step':PARENT,'parent_model_sha256':model_hash(parent),'moderate_preflight_sha256':a.moderate_preflight_sha256,
        'capacity_plan_sha256':CAPACITY_PLAN,'new_manifest_sha256':a.new_manifest_sha256,'plan_sha256':digest(canonical(plan)),
        'lr':pc['lr'],'updates':UPDATES,'evaluated_local_steps':list(MILESTONES),'threads':4,
        'weights':{'spectral':1.,'waveform':1.,'pcm':20.},'gradient_clip':5.,'legacy_radius':LEGACY,'expanded_radius':Q99}
    return parent,oldopt,plan,targets,bank,common,selected,rows


def dev_binding(a,selected,rows):
    if not a.dev_protocol or not a.dev_protocol_sha256:raise ValueError('Frozen independent development metadata before training required')
    raw=unique_json(exact_bytes(a.dev_protocol,expected_sha=a.dev_protocol_sha256));rr=raw['rows'];pairs=raw['pairs']
    ids={r['id'] for r in rr};oldfam={f for v in selected.values() for r in v for f in families(r)}
    oldfam|={f for r in rows for f in r['families']}
    if len(rr)!=8 or len(ids)!=8 or len(pairs)!=4 or {i for pair in pairs for i in pair}!=ids:
        raise ValueError('Exactly four independent fresh source pairs required')
    by_id={r['id']:r for r in rr};ff=set();hashes=set()
    for d,f in pairs:
        if by_id[d]['role']!='dx' or by_id[f]['role']!='fx':raise ValueError('Dev roles mismatch')
    for r in rr:
        if not r['families'] or set(r['families'])&ff or set(r['families'])&oldfam or r['sha256'] in hashes:
            raise ValueError('Dev alias/hash overlap')
        ff|=set(r['families']);hashes.add(r['sha256'])
    return {'dev_protocol_sha256':a.dev_protocol_sha256,'dev_pairs':pairs,'dev_audio_accessed':0}


def update(head,opt,target):
    head.train();opt.zero_grad(set_to_none=True);total=np.zeros(4)
    for i in (0,2):
        t=target[i:i+2];val=terms(head,t.sum(1),t,'clean-mean');loss=val[0]+val[1]+20*val[2]
        if not torch.isfinite(loss):raise ValueError('Nonfinite correction loss')
        (.5*loss).backward();total+=.5*np.asarray([float(q.detach()) for q in (*val,loss)])
    g=head.correction_branch.weight.grad
    b=head.correction_branch.bias.grad
    if g is None or b is None or not torch.isfinite(g).all() or not torch.isfinite(b).all():raise ValueError('Missing/invalid correction gradients')
    row_norms=g.flatten(1).double().norm(dim=1).tolist()
    norm=float(torch.nn.utils.clip_grad_norm_(head.parameters(),5.,error_if_nonfinite=True))
    opt.step()
    return {'loss':total.tolist(),'gradient_norm':norm,'branch_weight_row_grad_norms':row_norms,'branch_bias_gradient':b.detach().tolist()}


def measure_masks(head,plan,targets):
    result=[]
    with torch.inference_mode():
        head.eval()
        for c in plan['fixed_pairs']:
            t=torch.from_numpy(targets[c['target_sha256']][None]);x=t.sum(1);z=stft(x)
            _,_,m=head(z,return_mask=True)
            if not torch.isfinite(m).all():raise ValueError('Nonfinite mask')
            if isinstance(head,RangeHead):
                rad=head.radius
                if (float(m.real.min()) < -rad-1e-6 or float(m.real.max())>1+rad+1e-6 or float(m.imag.abs().max())>rad+1e-6):raise ValueError('Signed bound escaped')
            if bool((m.imag[...,0]!=0).any() or (m.imag[...,-1]!=0).any() or (m.real[...,-1]!=m.real[...,-2]).any()):
                raise ValueError('DC/Nyquist constraint escaped')
            w=full_sequence(SoloStage(head,'n1'),x)[:,:2]
            sc=slice(CONTEXT,CONTEXT+SCORE);q=t[...,sc];p=w[...,sc];e=q.square().sum((2,3))[0]
            errors=(p-q).square().sum((2,3))[0]/e
            corr=torch.maximum(torch.maximum((-m.real).clamp_min(0),(m.real-1).clamp_min(0)),m.imag.abs())
            result.append({'target_sha256':c['target_sha256'],'ratio_db':c['pair']['requested_ratio_db'],'waveform_error_power_ratio':errors.tolist(),
                'waveform_output_power_ratio':(p.square().sum((2,3))[0]/e).tolist(),
                'all_dx_error_power_ratio':[float(e[1]/e[0]),1.],'all_fx_error_power_ratio':[1.,float(e[0]/e[1])],
                'mask_required_max':float(corr.max()),'mask_outside_legacy_bins':int((corr>LEGACY+1e-6).sum()),
                'mask_bins':corr.numel(),'role_pcm_overrail_counts':[int(((v<PCM_MIN)|(v>PCM_MAX)).sum()) for v in w[0]]})
    return result


def save(out,h,opt,config,step,history,ev,elapsed):
    check_optimizer(h,opt,step)
    payload={'config':config,'cursor':step,'global_step':PARENT+step,'model':h.state_dict(),'optimizer':opt.state_dict(),
        'history':history,'evaluations':ev,'elapsed_training_seconds':elapsed,'python_rng_state':random.getstate(),'torch_rng_state':torch.get_rng_state()}
    temp=out/'current.pt.partial';p=out/'current.pt';torch.save(payload,temp);temp.replace(p);sha=digest(p.read_bytes())
    if step in MILESTONES:
        dst=out/f'evaluated-{step:03d}.pt';tmp=dst.with_suffix('.partial')
        if not dst.exists():shutil.copyfile(p,tmp);exact_bytes(tmp,expected_sha=sha,cap=128*1024**2);tmp.replace(dst)
        exact_bytes(dst,expected_sha=sha,cap=128*1024**2)
    return sha


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('mode','parent-checkpoint-sha256','census-sha256','new-manifest-sha256','moderate-preflight-sha256','moderate-parent-sha256'):
        p.add_argument('--'+k,required=True)
    for k in ('root','manifest','selection','parent-folder','census','new-root','new-manifest','moderate-preflight','moderate-parent','capacity-plan','output'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dev-protocol',type=Path);p.add_argument('--dev-protocol-sha256')
    p.add_argument('--preflight',type=Path);p.add_argument('--preflight-sha256');p.add_argument('--arm',choices=('legacy','expanded'));p.add_argument('--resume-checkpoint-sha256')
    a=p.parse_args();a.threads=4
    torch.set_num_threads(4);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if any(a.output.resolve().is_relative_to(x.resolve()) for x in (a.root,a.new_root,a.parent_folder,a.moderate_parent)):raise ValueError('Output outside inputs')
    parent,old,plan,targets,bank,common,selected,rows=prepare(a)
    if a.mode=='preflight':
        if a.arm or a.output.exists():raise ValueError('Fresh preflight')
        actual=torch.from_numpy(np.stack([targets[c['target_sha256']] for c in plan['updates'][1]['batch']]))
        x=actual.sum(1);models={k:inherit(parent,r) for k,r in [('legacy',LEGACY),('expanded',Q99)]}
        checks={};probes={}
        p=SoloStage(parent.eval(),'n1')
        with torch.inference_mode():
            y=full_sequence(p,x);_,_,mask=parent(stft(x),return_mask=True)
        for name,h in models.items():
            with torch.inference_mode():
                q=full_sequence(SoloStage(h.eval(),'n1'),x);_,_,hm=h(stft(x),return_mask=True)
            if not torch.equal(y,q) or not torch.equal(mask,hm):raise ValueError('Inherited spectral/PCM not bit-exact')
            opt=attach_optimizer(parent,old,h)
            v=update(h,opt,actual);check_optimizer(h,opt,1)
            if min(v['branch_weight_row_grad_norms'])<=0:raise ValueError('New branch row gradient dead')
            with torch.inference_mode():_,_,after=h(stft(x),return_mask=True)
            checks[name]={'initial_exact_wola_and_mask':True,'parameters':sum(p.numel() for p in h.parameters()),
                'discarded_clone_first_step_max_mask_delta':float((after-mask).abs().max())}
            probes[name]=v
        result={'config':common,'plan':plan,'initial_train':measure_masks(parent,plan,targets),'checks':checks,'discarded_clone_probes':probes,
            'retained_parent_optimizer_updates':0,'test_audio_accessed':0,'dev_audio_accessed':0}
        with a.output.open('xb') as f:f.write(canonical(result))
        return
    if a.mode!='train' or not a.arm or not a.preflight or not a.preflight_sha256:raise ValueError('Reviewed train preflight required')
    pf=unique_json(exact_bytes(a.preflight,expected_sha=a.preflight_sha256))
    if pf['config']!=common or pf['plan']!=plan or pf['retained_parent_optimizer_updates']!=0:raise ValueError('Exact signed-range freeze mismatch')
    db=dev_binding(a,selected,rows)
    config={**common,**db,'arm':a.arm,'radius':LEGACY if a.arm=='legacy' else Q99,'preflight_sha256':a.preflight_sha256}
    head=inherit(parent,config['radius']);opt=attach_optimizer(parent,old,head);out=a.output
    if a.resume_checkpoint_sha256:
        if (out/'result.json').exists() or exact_bytes(out/'run.json')!=canonical(config) or exact_bytes(out/'plan.json')!=canonical(plan):
            raise ValueError('Resume config/plan mismatch')
        cp=torch.load(io.BytesIO(exact_bytes(out/'current.pt',expected_sha=a.resume_checkpoint_sha256,cap=128*1024**2)),weights_only=True,map_location='cpu')
        cursor,history,ev,elapsed=cp['cursor'],cp['history'],cp['evaluations'],cp['elapsed_training_seconds']
        if (cp['config']!=config or cp['global_step']!=PARENT+cursor or not 0<=cursor<=UPDATES or len(history)!=cursor or
            any(z['case_sha256']!=digest(canonical(r)) for z,r in zip(history,plan['updates'])) or
            [z['step'] for z in ev]!=[i for i in MILESTONES if i<=cursor]):raise ValueError('Resume history drift')
        head.load_state_dict(cp['model'],strict=True);opt.load_state_dict(cp['optimizer']);check_optimizer(head,opt,cursor)
        random.setstate(cp['python_rng_state']);torch.set_rng_state(cp['torch_rng_state'])
    else:
        out.mkdir(parents=True,exist_ok=False)
        (out/'run.json').write_bytes(canonical(config));(out/'plan.json').write_bytes(canonical(plan));cursor,history,ev,elapsed=0,[],[],0.
        save(out,head,opt,config,0,history,ev,0.)
    start=time.perf_counter()
    for row in plan['updates'][cursor:]:
        t=torch.from_numpy(np.stack([targets[c['target_sha256']] for c in row['batch']]))
        z=update(head,opt,t);step=row['step']
        history.append({'step':step,'global_step':PARENT+step,'case_sha256':digest(canonical(row)),**z})
        if step in MILESTONES:ev.append({'step':step,'new_fixed':measure_masks(head,plan,targets)})
        if step%24==0:
            sha=save(out,head,opt,config,step,history,ev,elapsed+time.perf_counter()-start)
            print({'arm':a.arm,'step':step,'sha':sha},flush=True)
    result={'config':config,'checkpoint_sha256':digest((out/'current.pt').read_bytes()),'evaluations':ev,'elapsed_training_seconds':elapsed+time.perf_counter()-start,
        'dev_audio_accessed':0,'test_audio_accessed':0}
    with (out/'result.json').open('xb') as f:f.write(canonical(result))


if __name__=='__main__':main()
