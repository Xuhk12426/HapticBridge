"""Bounded privileged train-only q99 quiet-cohort feasibility, no learned model."""
import argparse,math,tempfile,subprocess,time
from pathlib import Path
import numpy as np
import torch
from torch.nn.functional import pad,relu
from causal_separator import PREFIX,HOP
from mask_panel import spectrum,synth
from n1_ideal_complex_mask_feasibility import ideal_ratio,bounded
from n1_moderate_mask_ceiling import EXPECTED_PREFLIGHT,EXPECTED_MANIFEST,pcm,pipe_render,rms,direct_render,observe,HOPS
from n1_mixture_renderer import valid_pcm,score_outputs,summarize_mixed,acoustic_metrics
from n1_renderer_observation_loss import RendererObservation,FIELD_INDICES,GROUPS
from n1_mixture_objective_audit import clean_mean_role_errors
from train_n1_mixture_fork import recover_target,stft,CONTEXT,SCORE,SCORE_START,SCORE_STOP,PCM_MIN,PCM_MAX,PCM_TOP_K
from train_n1_gain_diversity import canonical,digest
from train_n1_moderate_diversity import source_manifest,source_hash,SCHEMA
from train_preliminary import decode,renderer_identity
from train_dnr_prototype import exact_bytes,unique_json
from digital_replay import Renderer
from n1_signed_range_branch import Q99

TEACHER_SHA='e900b011f9a29962644ef6959b1a0e8ff699f6ff7cee841b10e20a9e6f675ca3'
STEPS=96
CUT=CONTEXT//240
BOUNDS=((-Q99,1+Q99),(-Q99,Q99))


def pack(m):return m.real[...,:-1].clone(),m.imag[...,1:-1].clone()
def unpack(p):return torch.complex(torch.cat((p[0],p[0][...,-1:]),-1),pad(p[1],(1,1)))
def project(p):return tuple(v.clamp(lo,hi) for v,(lo,hi) in zip(p,BOUNDS))
def validate(p):
    for v,(lo,hi) in zip(p,BOUNDS):
        if not bool(torch.isfinite(v).all() and (v>=lo).all() and (v<=hi).all()):raise ValueError('Invalid bounded mask')
    m=unpack(p)
    if not torch.equal(m.real[...,-2],m.real[...,-1]) or bool((m.imag[...,0]!=0).any() or (m.imag[...,-1]!=0).any()):raise ValueError('Invalid mask edges')
def tangent(p,g):return tuple(torch.where(((v<=lo)&(z>0))|((v>=hi)&(z<0)),0.,z) for v,z,(lo,hi) in zip(p,g,BOUNDS))
def norm(x):return float(torch.sqrt(sum(t.square().sum() for t in x)))
def mapping(p,g,eta):return norm(tuple((v-u)/eta for v,u in zip(p,project(tuple(v-eta*z for v,z in zip(p,g))))))
def scalar(v):return {k:float(z.detach()) for k,z in v.items()}


def quiet_mask(ref,d,f):
    def acoustic(v):return np.sqrt(np.mean(v[...,CONTEXT:CONTEXT+SCORE].reshape(2,-1,240).astype(np.float64)**2,axis=(0,2)))
    e,n=acoustic(f),acoustic(d);active=ref.max(1)>=max(1.,float(ref.max())*.05)
    return active&(e>=10**(-70/20))&(n>=.001)&(e<=n*10**(-6/20))

class Problem:
    def __init__(self,targets,actual,quiet):
        raw=torch.from_numpy(np.stack(targets));self.target=raw.double();self.x=raw.sum(1).double()
        self.z=spectrum(self.x);self.d=spectrum(self.target[:,0]);self.f=spectrum(self.target[:,1]);self.t=torch.stack((self.d,self.f),2)
        ref=stft(self.x);off=PREFIX//HOP
        if PREFIX%HOP or not torch.allclose(ref,self.z[:,off:off+ref.shape[1]],rtol=0,atol=1e-12):raise ValueError('WOLA score mismatch')
        self.s=slice(SCORE_START+off,SCORE_STOP+off);self.sl=slice(CONTEXT,CONTEXT+SCORE)
        self.init=pack(bounded(ideal_ratio(self.z,self.d,True),Q99,True));validate(self.init)
        self.obs=RendererObservation(CONTEXT+SCORE);self.actual=actual;self.quiet=quiet
        with torch.no_grad():
            f=self.target[:,1,:,:CONTEXT+SCORE];q=torch.round(f*32768)/32768
            oq=self.obs(q);oc=self.obs(f);err=oq-actual
            if float(err.abs().max())>2e-9:raise ValueError('Actual renderer parity failed')
            actual_q=actual[:,CUT:][quiet];quant_error=(oc-actual)[:,CUT:][quiet]
            self.scale_detail={}
            for k,(b,feat) in GROUPS.items():
                power=float(actual_q[:,b,feat].square().mean());floor=float(quant_error[:,b,feat].square().mean())
                if max(power,floor)<=0 or not math.isfinite(power+floor):raise ValueError('Degenerate quiet scale')
                self.scale_detail[k]={'clean_mean_square':power,'measured_pcm_difference_mean_square':floor,'scale':max(power,floor),'floor_selected':floor>power}
            self.parity={'quantized_vs_actual_max_abs':float(err.abs().max()),'continuous_vs_actual_max_abs':float((oc-actual).abs().max())}
    def loss(self,p,obs=True):
        md=self.z*unpack(p);mf=self.z-md;s=self.s;sl=self.sl
        dh=synth(md,self.x.shape[-1]);fh=synth(mf,self.x.shape[-1]);w=torch.stack((dh,fh),1)
        spectral=clean_mean_role_errors(torch.stack((md,mf),2)[:,s].transpose(1,2),self.t[:,s].transpose(1,2),self.z[:,s].abs().square().sum((1,2,3)),(2,3,4)).mean()
        wave=clean_mean_role_errors(w[...,sl],self.target[...,sl],self.x[...,sl].square().sum((1,2)),(2,3)).mean()
        over=(relu(fh[...,:CONTEXT+SCORE]-PCM_MAX)+relu(PCM_MIN-fh[...,:CONTEXT+SCORE])).square().flatten(1)
        safety=(over.amax(1)+over.topk(PCM_TOP_K,dim=1).values.mean(1)+over.mean(1)).mean()
        v={'spectral':spectral,'waveform':wave,'pcm':safety,'acoustic':spectral+wave+20*safety}
        if obs:
            q=(self.obs(fh[...,:CONTEXT+SCORE])-self.actual)[:,CUT:][self.quiet]
            detail={k:q[:,b,f].square().mean()/self.scale_detail[k]['scale'] for k,(b,f) in GROUPS.items()}
            v.update(detail);v['quiet_observation']=torch.stack(tuple(detail.values())).mean()
        return v,dh,fh


def load(a,folder):
    old=unique_json(exact_bytes(a.preflight,expected_sha=EXPECTED_PREFLIGHT));cfg=old['config']
    if cfg['schema']!=SCHEMA or cfg['new_manifest_sha256']!=EXPECTED_MANIFEST or cfg['source_sha256']!=source_hash() or cfg['plan_sha256']!=digest(canonical(old['plan'])):raise ValueError('Moderate lineage mismatch')
    teacher=unique_json(exact_bytes(a.teacher_preflight,expected_sha=TEACHER_SHA));plan=teacher['plan'];cases=plan['fixed_cases']
    if teacher['config']['plan_sha256']!=digest(canonical(plan)) or any(teacher[k]!=0 for k in ('dev_audio_accessed','test_audio_accessed','retained_parent_optimizer_updates')) or len(cases)!=8:raise ValueError('Fixed scope mismatch')
    exact={c['target_sha256']:c for c in old['plan']['novel_fixed_cases']}
    if len({c['target_sha256'] for c in cases})!=8:raise ValueError('Repeated case')
    # Clean digital metadata was appended during range preflight. Compare all original source/target fields.
    for c in cases:
        prior=exact[c['target_sha256']]
        if any(c[k]!=v for k,v in prior.items()):raise ValueError('Fixed case drift')
    ids={c[k]['id'] for c in cases for k in ('primary','donor')};bank={};receipts={}
    rows=source_manifest(exact_bytes(a.new_manifest,expected_sha=EXPECTED_MANIFEST))
    for r in rows:
        if r['id'] not in ids:continue
        if r['split']!='train' or r['reserve']:raise ValueError('Train-only data required')
        v,rc=decode(a.new_root,r)
        if rc!=old['decoded_train_receipts'][r['id']] or rc['decoded_sha256']!=r['expected_decoded_sha256']:raise ValueError('Decode changed')
        bank[r['id']]=(r,v);receipts[r['id']]=rc
    if set(bank)!=ids or len(ids)!=8:raise ValueError('Source scope mismatch')
    targets=[recover_target(bank,c) for c in cases]
    if not all(valid_pcm(t[0]) and valid_pcm(t[1]) and valid_pcm(t.sum(0)) for t in targets):raise ValueError('Source PCM inadmissible')
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet);pin=renderer_identity(renderer)
    if pin!=cfg['renderer_identity']:raise ValueError('Renderer drift')
    clean_pcm=[pcm(t[1]) for t in targets];base_pcm=[pcm(t.sum(0)) for t in targets]
    clean=[];base=[];quiet=[]
    with subprocess.Popen([renderer[2],str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        pipe=Renderer(p)
        for i,(b,x,t,c) in enumerate(zip(clean_pcm,base_pcm,targets,cases)):
            raw=pipe_render(pipe,b)
            if i==0 and direct_render(b,renderer,folder)!=raw:raise ValueError('Actual pipe/file mismatch')
            r=rms(raw);z=rms(pipe_render(pipe,x));clean.append(r);base.append(z);q=quiet_mask(r,*t);quiet.append(q)
            met=score_outputs({'clean':r,'baseline':z,'candidate':r},*t)
            if (int(q.sum())!=met['quiet_clean_active_blocks'] or int(q.sum())!=c['clean_digital']['quiet'] or met['clean_threshold_active_blocks']!=c['clean_digital']['active'] or met['candidate_onset_within_5ms']!=met['visible_onsets']):raise ValueError('Quiet reference mismatch')
        p.stdin.close()
        if p.wait(timeout=30):raise ValueError('Renderer exit')
    if sum(int(q.sum()) for q in quiet)!=37:raise ValueError('37 quiet reference required')
    actual_raw=observe(clean_pcm,renderer,folder,True)
    if not np.array_equal(actual_raw[0],observe(clean_pcm[:1],renderer,folder,False)[0]):raise ValueError('Observation reset parity')
    actual=torch.from_numpy(actual_raw[:,:,:18*7].reshape(8,HOPS,18,7)[...,list(FIELD_INDICES)]).double()
    quiet=torch.tensor(np.stack(quiet),dtype=torch.bool)
    return cases,targets,renderer,receipts,clean,base,Problem(targets,actual,quiet)


def gradients(prob,p,lam=None):
    z=tuple(v.detach().requires_grad_(True) for v in p);v,_,_=prob.loss(z,obs=lam is None or lam!=0)
    if lam is None:
        ga=torch.autograd.grad(v['acoustic'],z,retain_graph=True);go=torch.autograd.grad(v['quiet_observation'],z)
        return scalar(v),ga,go
    obj=v['acoustic']+(lam*v['quiet_observation'] if lam else 0.)
    g=torch.autograd.grad(obj,z)
    if not all(torch.isfinite(k).all() for k in g):raise ValueError('Nonfinite projected gradient')
    return float(obj.detach()),g


def optimize(prob,lam,eta0):
    p=tuple(v.clone() for v in prob.init);eta=eta0;hist=[];started=time.perf_counter();last=None
    for step in range(STEPS+1):
        obj,g=gradients(prob,p,lam)
        if step in (0,24,48,96):
            with torch.no_grad():v,_,_=prob.loss(p)
            hist.append({'step':step,'objective':obj,'terms':scalar(v),'projected_mapping_fixed_eta':mapping(p,g,eta0),'last_step':last,'elapsed_seconds':time.perf_counter()-started})
        if step==STEPS:break
        # Common deterministic schedule, no selection by digital score. Armijo for constrained projected gradient.
        trial_eta=min(eta*2,16*eta0);accepted=False
        for bt in range(24):
            q=project(tuple(v-trial_eta*z for v,z in zip(p,g)));delta=norm(tuple(u-v for u,v in zip(q,p)))
            with torch.no_grad():vals,_,_=prob.loss(q,obs=bool(lam));new=float(vals['acoustic']+(lam*vals['quiet_observation'] if lam else 0.))
            if new<=obj-1e-4*delta*delta/trial_eta:
                accepted=True;p=q;eta=trial_eta;last={'accepted_eta':eta,'backtracks':bt,'delta_l2':delta,'post_objective':new};break
            trial_eta/=2
        if not accepted:raise ValueError('Projected descent failed Armijo; no endpoint selection')
        validate(p)
    return p,hist


def render(prob,p,cases,targets,renderer,clean,base):
    with torch.no_grad():v,dh,fh=prob.loss(p)
    complement=float((dh+fh-prob.x).abs().max())
    if complement>3e-6:raise ValueError('WOLA complement')
    rows=[]
    with subprocess.Popen([renderer[2],str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc)
        for i,(c,t,d,f) in enumerate(zip(cases,targets,dh.float().numpy(),fh.float().numpy())):
            legal=valid_pcm(d) and valid_pcm(f);out={'clean':clean[i],'baseline':base[i]}
            if legal:out['candidate']=rms(pipe_render(pipe,pcm(f)))
            rows.append({'index':i,'target_sha256':c['target_sha256'],'stage':'mixed','active':['dx','fx'],'sources':[{'families':[c[k]['component']]} for k in ('primary','donor')], 'ratio_db':c['pair']['requested_ratio_db'],'candidate_valid':legal,'candidate_rejection':None if legal else {'invalid_pcm':True},'renderer':score_outputs(out,*t),'acoustic':acoustic_metrics(f,d,*t)})
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError('Renderer exit')
    return {'rows':rows,'summary':summarize_mixed(rows),'max_complement_error':complement,'terms':scalar(v)}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ('new-root','new-manifest','preflight','teacher-preflight','renderer-dll','renderer-profile','output'):ap.add_argument('--'+k,type=Path,required=True)
    ap.add_argument('--dotnet',required=True);ap.add_argument('--mode',choices=('preflight','optimize'),required=True)
    ap.add_argument('--gradient-preflight',type=Path);ap.add_argument('--gradient-preflight-sha256');a=ap.parse_args()
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if a.output.exists() or a.output.resolve().is_relative_to(a.new_root.resolve()):raise ValueError('Fresh output outside inputs')
    with tempfile.TemporaryDirectory(prefix='hb-q99-quiet-',dir=a.output.parent) as tmp:
        cases,targets,renderer,receipts,clean,base,prob=load(a,Path(tmp))
    initial,ga,go=gradients(prob,prob.init);ta=tangent(prob.init,ga);to=tangent(prob.init,go)
    na,no=norm(ta),norm(to);lam=na/no
    # Same initial trial step for both arms, at most .05 max coordinate
    # feasible descent on initial pooled gradients, then deterministic Armijo.
    gc=tuple(x+lam*y for x,y in zip(ga,go));tc=tangent(prob.init,gc)
    eta=.05/max(float(x.abs().max()) for x in (*ta,*tc))
    if not all(math.isfinite(x) and x>0 for x in (na,no,lam,eta)):raise ValueError('Invalid calibration')
    info={'source_sha256':digest(Path(__file__).read_bytes()),'preflight_sha256':EXPECTED_PREFLIGHT,'teacher_preflight_sha256':TEACHER_SHA,'manifest_sha256':EXPECTED_MANIFEST,'renderer':renderer_identity(renderer),'cases':[{'target_sha256':c['target_sha256'],'quiet_indices':torch.where(prob.quiet[i])[0].tolist()} for i,c in enumerate(cases)],'source_receipts':receipts,'quiet_count':37,'scales':prob.scale_detail,'parity':prob.parity,'initial_terms':initial,'gradient_tangent_norms':{'acoustic':na,'quiet_observation':no,'combined':norm(tc)},'lambda':lam,'initial_eta':eta,'projected_mappings':{'acoustic':mapping(prob.init,ga,eta),'combined':mapping(prob.init,gc,eta)},'max_updates':STEPS,'bounds':BOUNDS,'test_audio_accessed':0,'dev_audio_accessed':0,'learned_model_updates':0}
    if a.mode=='preflight':
        info['mask_updates']=0
        with a.output.open('xb') as f:f.write(canonical(info))
        return
    ready=unique_json(exact_bytes(a.gradient_preflight,expected_sha=a.gradient_preflight_sha256))
    if canonical(ready)!=canonical({**info,'mask_updates':0}):raise ValueError('Frozen reviewed preflight changed')
    results={'initial':render(prob,prob.init,cases,targets,renderer,clean,base)}
    if results['initial']['summary']['candidate']['strict_retained_active_blocks'] !=188:raise ValueError('Frozen q99 oracle parity changed')
    for arm,l in [('acoustic',0.),('quiet_observation',lam)]:
        p,h=optimize(prob,l,eta);results[arm]=render(prob,p,cases,targets,renderer,clean,base);results[arm]['history']=h
    out={'preflight_sha256':a.gradient_preflight_sha256,'config':info,'results':results,'mask_updates':2*STEPS}
    with a.output.open('xb') as f:f.write(canonical(out))
if __name__=='__main__':main()
