"""Controlled repeated fixed-set N1, exact clean-source ratio supervision.

A direct acoustic objective versus the same objective plus source-energy-
weighted reachable complex mask labels. No model-scored source selection,
inverse weak mix weights, new architecture, or validation/test audio.
Preflight calibrates one global weight from real train-only gradient strata.
"""
import argparse,copy,io,math,random,time,shutil
from pathlib import Path
import numpy as np
import torch

from train_n1_signed_range_branch import (prepare,dev_binding,check_optimizer as range_optimizer,SCHEMA as RANGE_SCHEMA)
from n1_signed_range_renderer import final_model
from n1_signed_range_branch import RangeHead,Q99,LEGACY
from n1_ideal_complex_mask_feasibility import ideal_ratio,bounded
from train_n1_mixture_fork import recover_target,stft,SCORE_START,SCORE_STOP,PCM_MIN,PCM_MAX
from train_n1_easy_objective_fork import terms
from train_n1_gain_diversity import canonical,digest,model_hash
from train_dnr_prototype import exact_bytes,unique_json
from causal_separator import full_sequence
from n1_n2_poc import SoloStage
from train_preliminary import CONTEXT,SCORE

SCHEMA='HB-N1-FIXED-TEACHER-1'
BASE_SHARED=1008;BASE_BRANCH=96;MAX_UPDATES=288
SOURCE_SEED='fixed-teacher-source-only-2027-01-01'
ORACLE_SHA='b6db045d648e5ce42375a906fb14a7375dfca43686bd671143260b09599aefc4'
RANGE_PREFLIGHT='b5497be8dbba9d0aebcaef2373d72eeaab586bf8d461c96c1865b3bc35ee658c'


def source_hash():
    folder=Path(__file__).resolve().parent
    return digest(canonical({'self':digest(Path(__file__).read_bytes()),
        'range_trainer':digest((folder/'train_n1_signed_range_branch.py').read_bytes()),
        'range_branch':digest((folder/'n1_signed_range_branch.py').read_bytes()),
        'teacher_ideal':digest((folder/'n1_ideal_complex_mask_feasibility.py').read_bytes())}))


def freeze_fixed(plan,oracle):
    # Each four-case group is one family pair, two native windows x two ratios.
    # Use actual source-only clean support and predeclared hash ordering,
    # never candidate metrics or teacher renderer score for selection.
    pools=[]
    for i in range(8):
        rr=plan['fixed_pairs'][i*4:i*4+4]
        eligible=[]
        for j in (0,2):
            v=rr[j:j+2]
            if {c['pair']['requested_ratio_db'] for c in v}!={0,-6}:raise ValueError('Unexpected ratio pair')
            if min(c['clean_digital']['active'] for c in v)>=5:
                q=next(c['clean_digital']['quiet'] for c in v if c['pair']['requested_ratio_db']==-6)
                eligible.append((q>=2,digest((SOURCE_SEED+'/'+str(i)+'/'+str(j)).encode()),v))
        if eligible:
            selected=sorted(eligible,key=lambda a:(not a[0],a[1]))[0]
            pools.append((selected[0],digest((SOURCE_SEED+'/pair/'+str(i)).encode()),i,selected[2]))
    chosen=sorted(pools,key=lambda p:(not p[0],p[1]))[:4]
    if len(chosen)!=4 or sum(p[0] for p in chosen)<3:raise ValueError('Insufficient source-only independent quiet support')
    novel=[c for q in chosen for c in q[3]]
    if len({c['target_sha256'] for c in novel})!=8:raise ValueError('Unique fixed source targets required')
    # Privileged reference metrics are read only after deterministic selection.
    by={r['target_sha256']:r for r in oracle['rows']['tied_effect_power_q0.99']}
    oracles={c['target_sha256']:{'candidate_valid':by[c['target_sha256']]['candidate_valid'],
        'renderer':by[c['target_sha256']]['renderer']} for c in novel}
    # Keep historical isolated rows exactly as they were, repeat the 96-step
    # cycle in both arms. No model scores or external labels influence batches.
    updates=[];mixed_i=0
    for idx in range(MAX_UPDATES):
        r=plan['updates'][idx%96]
        if r['mixed']:
            batch=[{**novel[(mixed_i+j)%8],'bank':'new'} for j in range(4)]
            mixed_i+=4
        else:batch=r['batch']
        updates.append({'step':idx+1,'global_step':BASE_SHARED+idx+1,'mixed':r['mixed'],'batch':batch})
    if mixed_i!=576:raise ValueError('Exact repeated exposure budget drift')
    isolated={c['target_sha256']:c for r in updates[:96] if not r['mixed'] for c in r['batch']}
    return {'source_only_seed':SOURCE_SEED,'family_pair_ordinals':[q[2] for q in chosen],'fixed_cases':novel,
        'isolated_cases':list(isolated.values()),'teacher_oracle':oracles,'updates':updates,
        'scope':'four previously trained pairs, 8 fixed real moderate cases, exact same native isolated replay and q99 ancestor'}


def prepare_fixed(a):
    _,_,old_plan,targets,bank,common,selected,rows=prepare(a)
    range_pf=unique_json(exact_bytes(a.range_preflight,expected_sha=RANGE_PREFLIGHT))
    if range_pf['config']!=common or range_pf['plan']!=old_plan:raise ValueError('Range preflight lineage changed')
    db=dev_binding(a,selected,rows)
    cfg={**common,**db,'arm':'expanded','radius':Q99,'preflight_sha256':RANGE_PREFLIGHT}
    parent,r=final_model(a.expanded_parent,a.expanded_parent_sha256,cfg)
    cp=torch.load(io.BytesIO(exact_bytes(a.expanded_parent/'current.pt',expected_sha=a.expanded_parent_sha256,cap=128*1024**2)),
        map_location='cpu',weights_only=True)
    opt=torch.optim.Adam(parent.parameters(),lr=cfg['lr']);opt.load_state_dict(cp['optimizer']);range_optimizer(parent,opt,96)
    oracle=unique_json(exact_bytes(a.oracle,expected_sha=ORACLE_SHA))
    plan=freeze_fixed(old_plan,oracle);binding={'schema':SCHEMA,'source_sha256':source_hash(),
        'parent_checkpoint_sha256':a.expanded_parent_sha256,'parent_model_sha256':model_hash(parent),
        'prior_range_preflight_sha256':RANGE_PREFLIGHT,'oracle_sha256':ORACLE_SHA,'plan_sha256':digest(canonical(plan)),
        'base_shared_step':BASE_SHARED,'base_branch_step':BASE_BRANCH,'max_updates':MAX_UPDATES,'lr':cfg['lr'],
        'radius':Q99,'weights':{'spectral':1.,'waveform':1.,'pcm':20.},'clip':5.,'threads':4}
    return parent,opt,plan,targets,bank,binding


def teacher_data(t):
    with torch.no_grad():
        x=t.sum(1).double();z=stft(x);d=stft(t[:,0].double());f=stft(t[:,1].double())
        cut=slice(SCORE_START,SCORE_STOP)
        m=bounded(ideal_ratio(z,d,True),Q99,True)[:,cut].to(torch.complex64)
        dz=d[:,cut];fz=f[:,cut];zz=z[:,cut]
        w=((dz.abs().square()+fz.abs().square())*.5)*(zz.abs()>0)
        den=w.sum((1,2,3),keepdim=True)
        if not bool(torch.isfinite(w).all() and (den>0).all()):raise ValueError('No finite source clean support')
        w=(w/den).float()
        source=dz.abs()+fz.abs();cancel=torch.where(source>0,zz.abs()/torch.where(source>0,source,1),torch.ones_like(source)).float()
        correction=torch.maximum(torch.maximum((-m.real).clamp_min(0),(m.real-1).clamp_min(0)),m.imag.abs())
        return m,w,cancel,correction


def teacher_loss(head,t,td,region=None):
    target,w,cancel,required=td
    _,_,mask=head(stft(t.sum(1)),return_mask=True)
    mask=mask[:,SCORE_START:SCORE_STOP,0]
    if region=='severe':w=w*(cancel<=.1)
    elif region=='moderate':w=w*((cancel>.1)&(cancel<=.5))
    elif region=='ordinary':w=w*(cancel>.5)
    elif region=='required-outside':w=w*(required>LEGACY)
    return ((mask-target).abs().square()*w).sum((1,2,3)).mean()


def base_loss(h,t):
    a,b,c=terms(h,t.sum(1),t,'clean-mean')
    return a+b+20*c,(a,b,c)


def grads(loss,head):
    names=list(head.named_parameters())
    vals=torch.autograd.grad(loss,[p for _,p in names])
    return {k:g.detach().double().flatten() for (k,_),g in zip(names,vals)}


def flatten(g,group):
    return torch.cat([v for k,v in g.items() if (k.startswith('correction_branch.'))==(group=='branch')])


def compare(a,b):
    na=float(a.norm());nb=float(b.norm())
    if not math.isfinite(na+nb):raise ValueError('Nonfinite gradient')
    cos=float(torch.dot(a,b)/(na*nb)) if na>0 and nb>0 else None
    return {'base_norm':na,'aux_norm':nb,'cosine':cos,'ratio':na/nb if nb>0 else None}


def initial_gradients(h,plan,targets,teachers):
    rows=[];group_vectors={};isolated=[]
    for c in plan['fixed_cases']:
        t=torch.from_numpy(targets[c['target_sha256']][None]);td=teachers[c['target_sha256']]
        b,_=base_loss(h,t);bg=grads(b,h);a=teacher_loss(h,t,td);ag=grads(a,h)
        groups={g:compare(flatten(bg,g),flatten(ag,g)) for g in ('shared','branch')}
        regs={}
        for region in ('severe','moderate','ordinary','required-outside'):
            v=teacher_loss(h,t,td,region);rg=grads(v,h);cancel=td[2];weights=td[1];req=td[3]
            mask={'severe':cancel<=.1,'moderate':(cancel>.1)&(cancel<=.5),'ordinary':cancel>.5,'required-outside':req>LEGACY}[region]
            regs[region]={'loss':float(v.detach()),'weighted_mass':float((weights*mask).sum()),
                'shared_norm':float(flatten(rg,'shared').norm()),'branch_norm':float(flatten(rg,'branch').norm())}
        rows.append({'target_sha256':c['target_sha256'],'ratio_db':c['pair']['requested_ratio_db'],'loss':float(b.detach()),
            'aux':float(a.detach()),'groups':groups,'regions':regs})
        group_vectors[c['target_sha256']]={'base':bg,'aux':ag}
    for c in plan['isolated_cases']:
        t=torch.from_numpy(targets[c['target_sha256']][None]);v,_=base_loss(h,t);isolated.append(grads(v,h))
    scales=[]
    for ratio in (0,-6):
        for g in ('shared','branch'):
            rr=[r['groups'][g]['ratio'] for r in rows if r['ratio_db']==ratio and r['groups'][g]['ratio'] is not None and r['groups'][g]['ratio']>0]
            if not rr:raise ValueError('Unsupported teacher group stratum')
            scales.append(float(np.median(rr)))
    lam=min(scales)
    if not math.isfinite(lam) or lam<=0:raise ValueError('Unsupported global teacher coefficient')
    conflict={}
    for g in ('shared','branch'):
        b=torch.stack([flatten(o['base'],g) for o in group_vectors.values()]).mean(0)
        q=torch.stack([flatten(o['aux'],g) for o in group_vectors.values()]).mean(0)*lam
        r=torch.stack([flatten(o,g) for o in isolated]).mean(0)
        conflict[g]={'base_vs_scaled_teacher':compare(b,q),'base_vs_replay':compare(b,r),
            'combined_vs_replay':compare(b+q,r),'teacher_vs_replay':compare(q,r)}
    return rows,lam,conflict


def optimize(h,opt,t,teacher,lam):
    h.train();opt.zero_grad(set_to_none=True);total=np.zeros(5)
    for i in (0,2):
        u=t[i:i+2];base,val=base_loss(h,u)
        aux=teacher_loss(h,u,tuple(v[i:i+2] for v in teacher)) if teacher is not None and lam else base*0
        loss=base+lam*aux
        if not torch.isfinite(loss):raise ValueError('Nonfinite teacher update')
        (.5*loss).backward();total+=.5*np.asarray([float(q.detach()) for q in (*val,aux,loss)])
    norm=float(torch.nn.utils.clip_grad_norm_(h.parameters(),5.,error_if_nonfinite=True))
    g=h.correction_branch.weight.grad
    if g is None or not torch.isfinite(g).all():raise ValueError('Correction gradient missing')
    opt.step()
    return {'losses':total.tolist(),'gradient_norm':norm,'branch_grad_norm':float(g.double().norm())}


def measure(h,cases,targets,teachers):
    rows=[]
    with torch.inference_mode():
        h.eval()
        for c in cases:
            t=torch.from_numpy(targets[c['target_sha256']][None]);x=t.sum(1);w=full_sequence(SoloStage(h,'n1'),x)[:,:2]
            sc=slice(CONTEXT,CONTEXT+SCORE);p=w[...,sc];q=t[...,sc];e=q.square().sum((2,3))[0]
            errors=(p-q).square().sum((2,3))[0];output=p.square().sum((2,3))[0]
            row={'target_sha256':c['target_sha256'],'mixed':c['mixed'],'ratio_db':c['pair']['requested_ratio_db'] if c['mixed'] else None,
                'role_error':[float(errors[i]/e[i]) if e[i]>0 else None for i in (0,1)],
                'role_output_power':[float(output[i]/e[i]) if e[i]>0 else None for i in (0,1)],
                'role_absent_leak':[float(output[i]/x[...,sc].square().sum()) if e[i]==0 else None for i in (0,1)],
                'role_pcm_overrail_counts':[int(((v<PCM_MIN)|(v>PCM_MAX)).sum()) for v in w[0]]}
            if c['mixed']:
                td=teachers[c['target_sha256']];_,_,m=h(stft(x),return_mask=True);mask=m[:,SCORE_START:SCORE_STOP,0]
                corr=torch.maximum(torch.maximum((-mask.real).clamp_min(0),(mask.real-1).clamp_min(0)),mask.imag.abs())
                wgt=td[1];req=td[3]>LEGACY
                row['mask_outside_legacy']=int((corr>LEGACY+1e-6).sum());row['mask_max']=float(corr.max())
                row['required_outside_weight']=float((wgt*req).sum())
                row['learned_outside_required_weight']=float((wgt*req*(corr>LEGACY+1e-6)).sum())
                row['teacher_required_outside_error']=float(teacher_loss(h,t,td,'required-outside'))
                row['teacher_error']=float(teacher_loss(h,t,td))
            rows.append(row)
    return rows


def clone(parent,opt):
    h=copy.deepcopy(parent);o=torch.optim.Adam(h.parameters(),lr=opt.param_groups[0]['lr']);o.load_state_dict(copy.deepcopy(opt.state_dict()));range_optimizer(h,o,96)
    return h,o


def save(out,config,h,opt,step,hist,ev,elapsed):
    range_optimizer(h,opt,BASE_BRANCH+step)
    payload={'config':config,'cursor':step,'global_step':BASE_SHARED+step,'model':h.state_dict(),'optimizer':opt.state_dict(),'history':hist,
        'evaluations':ev,'elapsed_training_seconds':elapsed,'python_rng_state':random.getstate(),'torch_rng_state':torch.get_rng_state()}
    tmp=out/'current.pt.partial';p=out/'current.pt';torch.save(payload,tmp);tmp.replace(p);sha=digest(p.read_bytes())
    if step%48==0:
        dst=out/f'evaluated-{step:03d}.pt';tmp=dst.with_suffix('.partial')
        if not dst.exists():shutil.copyfile(p,tmp);exact_bytes(tmp,expected_sha=sha,cap=128*1024**2);tmp.replace(dst)
        exact_bytes(dst,expected_sha=sha,cap=128*1024**2)
    return sha


def main():
    p=argparse.ArgumentParser();p.add_argument('--mode',choices=('preflight','train'),required=True)
    for k in ('parent-checkpoint-sha256','census-sha256','new-manifest-sha256','moderate-preflight-sha256','moderate-parent-sha256','expanded-parent-sha256','dev-protocol-sha256'):
        p.add_argument('--'+k,required=True)
    for k in ('root','manifest','selection','parent-folder','census','new-root','new-manifest','moderate-preflight','moderate-parent','capacity-plan',
              'range-preflight','expanded-parent','dev-protocol','oracle','output'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--preflight',type=Path);p.add_argument('--preflight-sha256');p.add_argument('--arm',choices=('direct','teacher'))
    p.add_argument('--target-updates',type=int,choices=(96,192,288),default=96);p.add_argument('--resume-sha256')
    a=p.parse_args();a.threads=4
    torch.set_num_threads(4 if a.mode=='train' else 1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if any(a.output.resolve().is_relative_to(v.resolve()) for v in (a.root,a.new_root,a.parent_folder,a.moderate_parent,a.expanded_parent)):raise ValueError('Output outside inputs')
    h,opt,plan,targets,bank,common=prepare_fixed(a)
    teachers={c['target_sha256']:teacher_data(torch.from_numpy(targets[c['target_sha256']][None])) for c in plan['fixed_cases']}
    th={k:digest(v[0].numpy().tobytes()) for k,v in teachers.items()}
    common={**common,'teacher_mask_hashes':th}
    if a.mode=='preflight':
        if a.arm or a.output.exists():raise ValueError('Fresh preflight')
        rows,lam,conflict=initial_gradients(h,plan,targets,teachers)
        initial=measure(h,plan['fixed_cases']+plan['isolated_cases'],targets,teachers)
        t=torch.from_numpy(np.stack([targets[c['target_sha256']] for c in plan['updates'][1]['batch']]))
        td=tuple(torch.cat([teachers[c['target_sha256']][i] for c in plan['updates'][1]['batch']],0) for i in range(4))
        probes={}
        for name,w in [('direct',0.),('teacher',lam)]:
            m,o=clone(h,opt);z=optimize(m,o,t,td,w);range_optimizer(m,o,97)
            probes[name]={'update':z,'metrics':measure(m,plan['fixed_cases'],targets,teachers)}
        with a.output.open('xb') as f:f.write(canonical({'config':common,'plan':plan,'gradient_rows':rows,'lambda':lam,'gradient_conflict':conflict,
            'initial':initial,'discarded_clone_updates':probes,'retained_parent_optimizer_updates':0,'test_audio_accessed':0,'dev_audio_accessed':0}))
        return
    if not a.preflight or not a.preflight_sha256 or not a.arm:raise ValueError('Reviewed fixed teacher preflight')
    ready=unique_json(exact_bytes(a.preflight,expected_sha=a.preflight_sha256))
    if ready['config']!=common or ready['plan']!=plan or ready['retained_parent_optimizer_updates']!=0:raise ValueError('Frozen fixed teacher plan changed')
    lam=0. if a.arm=='direct' else ready['lambda'];cfg={**common,'arm':a.arm,'lambda':lam,'preflight_sha256':a.preflight_sha256}
    out=a.output
    if a.resume_sha256:
        cp=torch.load(io.BytesIO(exact_bytes(out/'current.pt',expected_sha=a.resume_sha256,cap=128*1024**2)),weights_only=True,map_location='cpu')
        cursor,hist,ev,elapsed=cp['cursor'],cp['history'],cp['evaluations'],cp['elapsed_training_seconds']
        if (cp['config']!=cfg or cp['global_step']!=BASE_SHARED+cursor or len(hist)!=cursor or
            any(z['case_sha256']!=digest(canonical(r)) for z,r in zip(hist,plan['updates'])) or
            [z['step'] for z in ev]!=list(range(48,cursor+1,48)) or a.target_updates<=cursor):
            raise ValueError('Resume bound/history drift')
        for s in range(48,cursor+1,48):
            if not (out/f'evaluated-{s:03d}.pt').exists():raise ValueError('Evaluated checkpoint lost')
        h.load_state_dict(cp['model'],strict=True);opt.load_state_dict(cp['optimizer']);range_optimizer(h,opt,BASE_BRANCH+cursor)
        random.setstate(cp['python_rng_state']);torch.set_rng_state(cp['torch_rng_state'])
    else:
        out.mkdir(exist_ok=False);(out/'run.json').write_bytes(canonical(cfg));(out/'plan.json').write_bytes(canonical(plan));cursor,hist,ev,elapsed=0,[],[],0.
        save(out,cfg,h,opt,0,hist,ev,0.)
    started=time.perf_counter()
    for r in plan['updates'][cursor:a.target_updates]:
        t=torch.from_numpy(np.stack([targets[c['target_sha256']] for c in r['batch']]))
        td=tuple(torch.cat([teachers[c['target_sha256']][i] for c in r['batch']],0) for i in range(4)) if r['mixed'] and lam else None
        u=optimize(h,opt,t,td,lam);step=r['step'];hist.append({'step':step,'global_step':BASE_SHARED+step,'case_sha256':digest(canonical(r)),**u})
        if step%48==0:ev.append({'step':step,'fixed':measure(h,plan['fixed_cases']+plan['isolated_cases'],targets,teachers)})
        if step%24==0:
            sha=save(out,cfg,h,opt,step,hist,ev,elapsed+time.perf_counter()-started);print(step,sha,flush=True)
    result={'config':cfg,'checkpoint_sha256':digest((out/'current.pt').read_bytes()),'cursor':a.target_updates,'evaluations':ev,
        'elapsed_training_seconds':elapsed+time.perf_counter()-started,'scope':'bounded fixed-set diagnostic, not selected production or independent qualification',
        'test_audio_accessed':0,'dev_audio_accessed':0}
    with (out/f'result-{a.target_updates:03d}.json').open('xb') as f:f.write(canonical(result))


if __name__=='__main__':main()
