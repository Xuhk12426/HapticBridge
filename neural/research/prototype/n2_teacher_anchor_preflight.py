"""Train-only N2 correction and exact native quiet identity gradient audit.

No persistent optimization, no dev/test, no change to N1 or production.
Tests independently justified source-specific q99 and original quiet anchor.
"""
import argparse,copy,json,math
from pathlib import Path
import numpy as np
import torch

import subprocess,tempfile
from train_n2_signed_range_branch import prepare,attach,check_optimizer
from n2_signed_range_branch import inherit,Q99,LEGACY
from train_n2_fixed_moderate import n2_terms,recover_case
from n1_mixture_renderer import valid_pcm,score_outputs,render_rms
from poc4_official_n2_diagnostic import pipe_rms
from digital_replay import Renderer
from n1_ideal_complex_mask_feasibility import ideal_ratio,bounded
from train_n1_mixture_fork import stft,SCORE_START,SCORE_STOP,PCM_MIN,PCM_MAX
from train_n1_gain_diversity import canonical,digest,model_hash
from train_dnr_prototype import exact_bytes,unique_json
from causal_separator import full_sequence
from n1_n2_poc import SoloStage
from train_preliminary import CONTEXT,SCORE

CAPACITY_RESULT='98732df498fa13003a2c115370efec1dfb10fde1bf9e5f15b2d7164c830d507c'
SEED='N2-teacher-native-quiet-anchor-2027-01-01'


def freeze(plan,capacity):
    options=[]
    for i in range(4):
        group=plan['mixed'][i*4:i*4+4];candidates=[]
        for j in (0,2):
            rr=group[j:j+2];c=[r['case'] for r in rr]
            if min(r['clean_digital']['active'] for r in c)>=5:
                quiet=next(r['clean_digital']['quiet'] for r in c if r['pair']['requested_ratio_db']==-6)
                candidates.append((quiet>=2,digest((SEED+'/'+str(i)+'/'+str(j)).encode()),rr))
        if not candidates:raise ValueError('One music family lacks actual moderate source support')
        options.append(sorted(candidates,key=lambda z:(not z[0],z[1]))[0])
    if sum(a[0] for a in options)<3:raise ValueError('Insufficient native quiet overlap coverage')
    cases=[c for z in options for c in z[2]]
    by={r['target_sha256']:r for r in capacity['rows']['n2_fx_energy_q0.99']}
    oracle=[by[c['case']['target_sha256']] for c in cases]
    quiet=plan['quiet_native_fx']
    if not quiet:raise ValueError('No actual previously verified quiet anchor')
    isolates=plan['isolated']['mx']+plan['isolated']['fx']+[quiet]
    updates=[];mi=0
    for r in plan['updates'][:16]:
        if r['mixed']:
            batch=[cases[(mi+i)%8] for i in range(4)];mi+=4
        else:batch=r['batch']
        updates.append({'step':r['step'],'global_step':200+r['step'],'mixed':r['mixed'],'batch':batch})
    return {'scope':'four fixed prior music/effect families, 8 mixed, same isolated quiet anchor replay; exact source-only',
        'cases':cases,'isolates':isolates,'quiet_anchor':quiet,'q99_oracle':oracle,'updates':updates}


def td(t):
    with torch.no_grad():
        z=stft(t.sum(1).double());m=stft(t[:,0].double());f=stft(t[:,1].double());s=slice(SCORE_START,SCORE_STOP)
        target=bounded(ideal_ratio(z,m,True),Q99,True)[:,s].to(torch.complex64)
        w=((m[:,s].abs().square()+f[:,s].abs().square())*.5)*(z[:,s].abs()>0)
        den=w.sum((1,2,3),keepdim=True)
        if not torch.isfinite(w).all() or not (den>0).all():raise ValueError('Invalid clean role weights')
        w=(w/den).float()
        cancel=torch.where(m[:,s].abs()+f[:,s].abs()>0,z[:,s].abs()/torch.where(m[:,s].abs()+f[:,s].abs()>0,m[:,s].abs()+f[:,s].abs(),1),torch.ones_like(m[:,s].real)).float()
        req=torch.maximum(torch.maximum((-target.real).clamp_min(0),(target.real-1).clamp_min(0)),target.imag.abs())
    return target,w,cancel,req


def aux(h,t,a,region=None):
    target,w,cancel,req=a;_,_,mask=h(stft(t.sum(1)),return_mask=True)
    mask=mask[:,SCORE_START:SCORE_STOP,0]
    if region=='severe':w=w*(cancel<=.1)
    elif region=='required-outside':w=w*(req>LEGACY)
    return ((mask-target).abs().square()*w).sum((1,2,3)).mean()


def direct(h,t):
    x,y,z=n2_terms(h,t.sum(1),t)
    return x+y+20*z


def grads(g,h):
    names=list(h.named_parameters());vals=torch.autograd.grad(g,[p for _,p in names])
    return {k:v.detach().double().flatten() for (k,_),v in zip(names,vals)}


def flatten(g,group):return torch.cat([v for k,v in g.items() if k.startswith('correction_branch.')==(group=='branch')])


def compare(a,b):
    n1=float(a.norm());n2=float(b.norm())
    if not np.isfinite(n1+n2):raise ValueError('Nonfinite N2 gradient')
    return {'base':n1,'aux':n2,'ratio':n1/n2 if n1>0 and n2>0 else None,'cos':float(torch.dot(a,b)/(n1*n2)) if n1>0 and n2>0 else None}


def probe(h,bank,plan):
    rows=[];vectors=[]
    for c in plan['cases']+plan['isolates']:
        target=torch.from_numpy(recover_case(bank,c)[None]);data=td(target)
        gl=direct(h,target);dg=grads(gl,h)
        al=aux(h,target,data);ag=grads(al,h)
        role='mixed' if c['mode']=='mixed' else c['role']
        quiet=c==plan['quiet_anchor']
        label={'role':role,'ratio_db':c['case']['pair']['requested_ratio_db'] if role=='mixed' else None,'quiet_native':quiet}
        r={'case_sha256':digest(canonical(c)),**label,'direct_loss':float(gl.detach()),'aux_loss':float(al.detach()),
            'groups':{g:compare(flatten(dg,g),flatten(ag,g)) for g in ('shared','branch')}}
        for region,mask in [('severe',data[2]<=.1),('required-outside',data[3]>LEGACY)]:
            v=aux(h,target,data,region);rg=grads(v,h)
            r[region]={'weight':float((data[1]*mask).sum()),'branch_gradient':float(flatten(rg,'branch').norm()),'shared_gradient':float(flatten(rg,'shared').norm())}
        rows.append(r);vectors.append((label,dg,ag))
    weights={}
    for name,condition in [('mixed',lambda q:q['role']=='mixed'),('identity',lambda q:q['role']!='mixed')]:
        strata=[]
        for group in ('shared','branch'):
            subsets=[q for q in rows if condition(q)]
            split=[[q for q in subsets if q['ratio_db']==x] for x in (0,-6)] if name=='mixed' else [[q for q in subsets if q['role']==x] for x in ('mx','fx')]+[[q for q in subsets if q['quiet_native']]]
            for rr in split:
                values=[q['groups'][group]['ratio'] for q in rr if q['groups'][group]['ratio'] is not None]
                if not values:raise ValueError('Unsupported N2 gradient stratum')
                strata.append(float(np.median(values)))
        weights[name]=min(strata)
    conflict={}
    for g in ('shared','branch'):
        mixed=torch.stack([flatten(d,g) for l,d,b in vectors if l['role']=='mixed']).mean(0)
        quiet=next(flatten(d,g) for l,d,b in vectors if l['quiet_native'])
        ma=torch.stack([flatten(b,g) for l,d,b in vectors if l['role']=='mixed']).mean(0)*weights['mixed']
        qa=next(flatten(b,g) for l,d,b in vectors if l['quiet_native'])*weights['identity']
        conflict[g]={'mixed_direct_vs_quiet_direct':compare(mixed,quiet),'mixed_teacher_vs_quiet_identity':compare(ma,qa),
            'mixed_combined_vs_quiet_combined':compare(mixed+ma,quiet+qa)}
    return rows,weights,conflict



def clone_step(h,opt,t,teacher,weight):
    h.train();opt.zero_grad(set_to_none=True);tot=np.zeros(3)
    for i in (0,2):
        z=t[i:i+2];a=tuple(v[i:i+2] for v in teacher);b=direct(h,z);u=aux(h,z,a)
        loss=b+weight*u
        if not torch.isfinite(loss):raise ValueError('Nonfinite N2 anchor clone')
        (.5*loss).backward();tot+=.5*np.asarray([float(b.detach()),float(u.detach()),float(loss.detach())])
    g=h.correction_branch.weight.grad
    if g is None or not torch.isfinite(g).all():raise ValueError('Missing correction branch gradient')
    rows=g.flatten(1).double().norm(dim=1).tolist()
    norm=float(torch.nn.utils.clip_grad_norm_(h.parameters(),5.,error_if_nonfinite=True));opt.step()
    return {'losses':tot.tolist(),'raw_gradient_norm':norm,'branch_row_norms':rows}


def quiet_actual(h,bank,c,renderer,pipe,folder):
    t=recover_case(bank,c);m,f=t
    if np.any(m):raise ValueError('Expected exact zero music quiet anchor')
    with torch.inference_mode():v=full_sequence(SoloStage(h.eval(),'n2'),torch.from_numpy(f[None]))[0].numpy()
    clean=pipe_rms(pipe,f)
    if not np.array_equal(clean,render_rms(f,renderer,folder)):raise ValueError('Quiet actual reference parity')
    outputs={'clean':clean,'baseline':clean};good=valid_pcm(v[2])
    if good:outputs['candidate']=pipe_rms(pipe,v[2])
    r=score_outputs(outputs,m,f)
    return {'candidate_valid':good,'renderer':r,'quiet_native_reference_target_sha256':c['target_sha256'],
        'physical_waveform_error_ratio':float(np.sum((v[2]-f).astype(np.float64)**2)/np.sum(f.astype(np.float64)**2))}


def main():
    p=argparse.ArgumentParser()
    for k in ('archive-folder','dnr-root','receipt','old-bank-root','new-root','new-manifest','renderer-dll','renderer-profile','prior-preflight','capacity-plan','capacity-result','output'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dotnet',required=True);a=p.parse_args()
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if a.output.exists():raise ValueError('Fresh N2 teacher preflight')
    parent,opt,bank,_,plan,binding=prepare(a)
    cap=unique_json(exact_bytes(a.capacity_result,expected_sha=CAPACITY_RESULT))
    fixed=freeze(plan,cap);h=inherit(parent,Q99);o=attach(parent,opt,h);check_optimizer(h,o,0)
    rows,weights,conflict=probe(h,bank,fixed)
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    mixed=next(r for r in fixed['updates'] if r['mixed']);quiet=next(r for r in fixed['updates'] if fixed['quiet_anchor'] in r['batch'])
    mt=torch.from_numpy(np.stack([recover_case(bank,c) for c in mixed['batch']]));qt=torch.from_numpy(np.stack([recover_case(bank,c) for c in quiet['batch']]))
    probes={}
    with tempfile.TemporaryDirectory(prefix='hb-n2-native-quiet-probe-',dir=a.output.parent) as temp,subprocess.Popen([a.dotnet,str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc);initial=quiet_actual(h,bank,fixed['quiet_anchor'],renderer,pipe,Path(temp))
        for arm in ('identity','teacher'):
            ch=inherit(parent,Q99);co=attach(parent,opt,ch);one=clone_step(ch,co,mt,td(mt),weights['mixed'] if arm=='teacher' else 0.)
            check_optimizer(ch,co,1);after_mixed=quiet_actual(ch,bank,fixed['quiet_anchor'],renderer,pipe,Path(temp))
            two=clone_step(ch,co,qt,td(qt),weights['identity']);check_optimizer(ch,co,2)
            probes[arm]={'discarded_optimizer_updates':2,'mixed':one,'quiet':two,'quiet_after_mixed':after_mixed,'quiet_after_replay':quiet_actual(ch,bank,fixed['quiet_anchor'],renderer,pipe,Path(temp))}
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError('Quiet reference process failed')
    result={'scope':'N2 original200 inherited q99 correction, actual train-only gradients/quiet anchor, no optimizer update',
        'binding':binding,'source_sha256':digest(Path(__file__).read_bytes()),'capacity_result_sha256':CAPACITY_RESULT,'fixed':fixed,
        'gradient_rows':rows,'proposed_weights':weights,'quiet_gradient_conflict':conflict,'parent_model_sha256':model_hash(parent),
        'retained_optimizer_updates':0,'dev_audio_accessed':0,'test_audio_accessed':0,'initial_quiet_actual':initial,'discarded_clone_probes':probes}
    with a.output.open('xb') as f:f.write(canonical(result))

if __name__=='__main__':main()
