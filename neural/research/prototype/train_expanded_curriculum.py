"""Research-only ordinary Adam on actual expanded variable-duration source banks.

Phase 1 standalone N1 or N2 recognition. Uses existing signed stereo Head and
exact previous optimizer, unchanged causal WOLA, checkpoint-level independent
development gates. Does not claim Phase 3 or production qualification.
"""
import argparse,hashlib,json,math,os,random,subprocess,time
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
import torch
from torch.nn import functional as F
from on_demand_curriculum import SourceBank,OnDemandGenerator,GeneratorConfig
from causal_separator import FRAME,HOP,PREFIX,_analyse,_window,_synthesise,full_sequence,pcm16_checked
from n1_n2_poc import SoloStage
from subband import Head
from n1_mixture_objective_audit import clean_mean_role_errors
from digital_replay import Renderer
from train_preliminary import renderer_identity

PARENT_N1='71f26da8aebdb044f33377169c723db3a3619c70afa9197a91a6fc16f57926f8'
PARENT_N2='5d5a113d643f207fc07573d7f4332dc8d29c78b31f7685fc36810db99e91ae0e'
PCM_MIN=-1.;PCM_MAX=32767/32768
# Existing representative master gates are unchanged; isolated-stage gate
# is deliberately full physical/quiet fidelity, not a production claim.
ROLE_INDEX={'speech':0,'music':1,'effects':2}
SEED=20270101
QUIET_RMS=10**(-35/20) # isolated absolute quiet diagnostic, fixed prior to dev.
def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def canonical(o):return (json.dumps(o,sort_keys=True,allow_nan=False,indent=2)+'\n').encode()
def digest(b):return hashlib.sha256(b).hexdigest()
def save_json(p,o):
    t=p.with_suffix(p.suffix+'.partial');t.write_bytes(canonical(o));t.replace(p)
def stages_roles(stage,bank,split):
    roles=('speech','effects','music') if stage=='n1' else ('music','effects')
    chosen=[r for r in roles if bank.groups.get((split,r))]
    required={'speech','effects'} if stage=='n1' else {'music','effects'}
    if not required.issubset(chosen):raise ValueError('Missing stage role in split '+split)
    return chosen
def init_parent(stage,path):
    expected=PARENT_N1 if stage=='n1' else PARENT_N2
    if sha(path)!=expected:raise ValueError('Exact parent checkpoint mismatch')
    z=torch.load(path,map_location='cpu',weights_only=True)
    head=Head(48,1,phase=True,signed=True,frequency_layout='ordered')
    if stage=='n1':
        if z['global_step']!=720:raise ValueError('Parent global step')
        head.load_state_dict(z['model'],strict=True);state=z['optimizer'];step=720
    else:
        if z['cursor']!=200:raise ValueError('Parent global step')
        head.load_state_dict({k.removeprefix('n2.'):v for k,v in z['model'].items() if k.startswith('n2.')},strict=True);state=z['optimizers']['n2'];step=200
    opt=torch.optim.Adam(head.parameters(),lr=state['param_groups'][0]['lr'])
    opt.load_state_dict(state);verify_opt(head,opt,step)
    return head,opt,step
def verify_opt(head,opt,step):
    params=list(head.parameters())
    if set(opt.state)!=set(params):raise ValueError('Optimizer parameter mismatch')
    for p in params:
        st=opt.state[p]
        if int(st['step'])!=step or any(st[k].shape!=p.shape or not torch.isfinite(st[k]).all() for k in ('exp_avg','exp_avg_sq')):raise ValueError('Optimizer lineage drift')
def analyse(x):
    n=x.shape[-1];padding=(-n)%HOP+PREFIX
    frames=F.pad(x,(PREFIX,padding)).unfold(-1,FRAME,HOP).transpose(1,2)
    return _analyse(frames,_window(x))
def synthesise(y,x):
    weighted=_synthesise(y,_window(x));batch,count,roles,channels,_=weighted.shape
    span=FRAME+HOP*(count-1)
    columns=weighted.permute(0,2,3,4,1).reshape(batch,roles*channels*FRAME,count)
    combined=F.fold(columns,(1,span),(1,FRAME),stride=(1,HOP)).reshape(batch,roles,channels,span)
    den=F.fold(_window(x).square().reshape(1,FRAME,1).expand(1,FRAME,count),(1,span),(1,FRAME),stride=(1,HOP)).reshape(span)
    return combined[...,PREFIX:PREFIX+x.shape[-1]]/den[PREFIX:PREFIX+x.shape[-1]]
def make_targets(s,stage):
    t=torch.from_numpy(s.targets[None])
    if stage=='n1':return torch.stack((t[:,0],t[:,1]+t[:,2]),1)
    if bool(t[:,0].abs().max()>0):raise ValueError('N2 independent diagnostic: dialogue must be absent')
    return torch.stack((t[:,1],t[:,2]),1)
def predict(head,x):
    z=analyse(x);a,_=head(z);out=torch.stack((a[:,:,0],z-a[:,:,0]),2)
    return z,out,synthesise(out,x)
def terms(head,s,stage):
    x=torch.from_numpy(s.mixture[None]);t=make_targets(s,stage)
    start,stop=s.score_start,s.score_stop
    if start%240 or stop%240 or x.shape[-1]-stop<511 or not start<stop:raise ValueError('Our score geometry requires aligned true scene context and lookahead')
    if not torch.allclose(x,t.sum(1),rtol=0,atol=1e-7):raise ValueError('Targets do not sum')
    z,sp,w=predict(head,x)
    tz=torch.stack([analyse(t[:,i]) for i in (0,1)],2)
    frame_start=torch.arange(z.shape[1])*HOP-PREFIX
    # Score partial edge overlap using real input support, not flush or
    # role-specific padding; sparse transients at either score edge count.
    overlap=(torch.minimum(frame_start+FRAME,torch.tensor(stop))-torch.maximum(frame_start,torch.tensor(start))).clamp(0,FRAME)
    use=(overlap>0)&(frame_start>=0)&(frame_start+FRAME<=x.shape[-1])
    if not bool(use.any()):raise ValueError('No scored frames with real context')
    weights=(overlap[use].to(z.real.dtype)/FRAME).sqrt()
    a=sp[:,use]*weights[None,:,None,None,None];b=tz[:,use]*weights[None,:,None,None,None]
    mz=z[:,use]*weights[None,:,None,None]
    spec=clean_mean_role_errors(a.transpose(1,2),b.transpose(1,2),mz.abs().square().sum((1,2,3)),(2,3,4)).mean()
    wave=clean_mean_role_errors(w[...,start:stop],t[...,start:stop],x[...,start:stop].square().sum((1,2)),(2,3)).mean()
    # Same residual rail penalty, applied across real scored/past samples.
    over=(F.relu(w[:,1,:,:stop]-PCM_MAX)+F.relu(PCM_MIN-w[:,1,:,:stop])).square().flatten(1)
    pcm=(over.amax(1)+over.topk(min(64,over.shape[1]),dim=1).values.mean(1)+over.mean(1)).mean()
    return spec,wave,pcm
def valid_pcm(x):return bool(x.ndim==2 and x.shape[0]==2 and np.isfinite(x).all() and x.min()>=PCM_MIN and x.max()<=PCM_MAX)
def digital(pipe,w,start,stop):
    if not valid_pcm(w):raise ValueError('Invalid PCM, no clamp')
    pcm=pcm16_checked(torch.from_numpy(w[None,:,:stop])).numpy().transpose(0,2,1).astype('<i2').tobytes()
    raw=b''.join(pipe.exchange(pcm[i:i+960],i==0) for i in range(0,len(pcm),960))
    arr=np.frombuffer(raw,'<i2').reshape(-1,2).astype(np.float64)
    return np.sqrt(np.mean(arr[start:stop].reshape(-1,240,2)**2,axis=1))
def metric(ref,base,cand,t,start,stop,role):
    active=ref.max(1)>=max(1.,float(ref.max())*.05)
    ac=np.sqrt(np.mean(t[:,start:stop].astype(np.float64).reshape(2,-1,240)**2,axis=(0,2)))
    quiet=active&(ac>=10**(-70/20))&(ac<=QUIET_RMS)
    onsets=np.flatnonzero(active[1:]&~active[:-1])+1
    out={'active':int(active.sum()),'quiet':int(quiet.sum()),'onsets':len(onsets),'baseline_energy':float(np.sum(base**2)),
         'clean_energy':float(np.sum(ref**2)),'invalid':cand is None}
    if cand is None:
        return out|{'strict':0,'quiet_retained':0,'onsets_retained':0,'candidate_energy':None,'nuisance_positive':None,'inactive_excess':None,'new_active_blocks':None,'unsupported_active_blocks':None}
    rel=np.linalg.norm(cand-ref,axis=1)/np.maximum(np.linalg.norm(ref,axis=1),1e-9)
    kept=active&(rel<=.1)
    obs=cand.max(1)>=max(1.,float(ref.max())*.05)
    oo=np.flatnonzero(obs[1:]&~obs[:-1])+1
    direction=lambda z:(z[:,1]-z[:,0])/np.maximum(z.sum(1),1e-9)
    dr=direction(ref);dc=direction(cand);di=active&(np.abs(dr)>.1)
    near=active.copy()
    near[1:] |= active[:-1];near[:-1] |= active[1:]
    unsupported=obs&(ref.max(1)==0)&~near
    return out|{'strict':int(kept.sum()),'quiet_retained':int((kept&quiet).sum()),
        'onsets_retained':sum(int(np.any(np.abs(oo-i)<=1)) for i in onsets),'candidate_energy':float(np.sum(cand**2)),
        'nuisance_positive':int(np.sum(cand.max(1)>0)) if role=='nuisance' else None,
        'inactive_excess':float(np.maximum(cand[~active]**2-ref[~active]**2,0).sum()),'new_active_blocks':int((obs&~active).sum()),'unsupported_active_blocks':int(unsupported.sum()),
        'directional_blocks':int(di.sum()),'direction_reversed':int((di&(dc*dr<0)).sum()),
        'direction_retained':int((di&kept&(np.abs(dc-dr)<=.1)).sum())}
def summarize(rows,stage):
    out={}
    for role,rr in [(r,[x for x in rows if x['role']==r]) for r in sorted({x['role'] for x in rows})]:
        a=sum(x['digital']['active'] for x in rr);q=sum(x['digital']['quiet'] for x in rr)
        k=sum(x['digital']['strict'] for x in rr);qk=sum(x['digital']['quiet_retained'] for x in rr)
        invalid=sum(x['digital']['invalid'] for x in rr)
        def ratio(n,d):return n/d if d else None
        base=sum(x['digital']['baseline_energy'] for x in rr)
        cand=sum(x['digital']['candidate_energy'] or 0 for x in rr)
        valid_att=None if invalid or base<=0 else (None if cand==0 else 10*math.log10(base/cand))
        families=defaultdict(list)
        for x in rr:families[x['leakage_family']].append(x['digital'])
        ratios=[ratio(sum(x['strict'] for x in rr),sum(x['active'] for x in rr)) for rr in families.values()]
        qr=[ratio(sum(x['quiet_retained'] for x in rr),sum(x['quiet'] for x in rr)) for rr in families.values()]
        support_pos=sum(sum(z['baseline_energy'] for z in rr)>0 for rr in families.values())
        directional_atten=[]
        for fs in families.values():
            e=sum(z['baseline_energy'] for z in fs);v=sum(z['candidate_energy'] or 0 for z in fs)
            if e>0 and not any(z['invalid'] for z in fs):directional_atten.append(10*math.log10(e/max(v,1e-20)))
        out[role]={'examples':len(rr),'sampling_families':len({x['family'] for x in rr}),'independent_leakage_components':len(families),'supported_families':sum(v is not None for v in ratios),
            'quiet_supported_families':sum(v is not None for v in qr),'strict':[k,a],'quiet':[qk,q],
            'strict_recall':ratio(k,a),'quiet_recall':ratio(qk,q),
            'family_macro_strict':float(np.mean([x for x in ratios if x is not None])) if any(x is not None for x in ratios) else None,
            'family_macro_quiet':float(np.mean([x for x in qr if x is not None])) if any(x is not None for x in qr) else None,
            'invalid':invalid,'digital_attenuation_db':valid_att,'zero_candidate_with_positive_baseline':bool(not invalid and cand==0 and base>0),'baseline_energy':base,'candidate_energy':cand,
            'acoustic_nuisance_attenuation_db_median':float(np.median([-10*math.log10(max(x['waveform_error'],1e-20)) for x in rr])) if (stage=='n1' and role=='speech') or (stage=='n2' and role=='music') else None,
            'independent_family_nuisance_attenuation_db':[{ 'component':f,'baseline_energy':sum(z['baseline_energy'] for z in rr),'candidate_energy':sum(z['candidate_energy'] or 0 for z in rr),'invalid':sum(z['invalid'] for z in rr)} for f,rr in families.items()] if (stage=='n1' and role=='speech') or (stage=='n2' and role=='music') else None,
            'new_active_blocks':sum(x['digital']['new_active_blocks'] or 0 for x in rr),
            'unsupported_active_blocks':sum(x['digital']['unsupported_active_blocks'] or 0 for x in rr),
            'positive_baseline_components':support_pos,'positive_baseline_family_median_attenuation_db':float(np.median(directional_atten)) if directional_atten else None,
            'silent_baseline_examples':sum(x['digital']['baseline_energy']==0 for x in rr),
            'silent_baseline_false_active_blocks':sum(x['digital']['unsupported_active_blocks'] or 0 for x in rr if x['digital']['baseline_energy']==0),
            'directional_blocks':sum(x['digital'].get('directional_blocks',0) for x in rr),'direction_retained':sum(x['digital'].get('direction_retained',0) for x in rr),'direction_reversed':sum(x['digital'].get('direction_reversed',0) for x in rr),
            'onsets':[sum(x['digital']['onsets_retained'] for x in rr),sum(x['digital']['onsets'] for x in rr)],
            'unwanted_positive_blocks':sum(x['digital']['nuisance_positive'] or 0 for x in rr),
            'mean_waveform_relative_error':float(np.mean([x['waveform_error'] for x in rr])),
            'inactive_excess':sum(x['digital']['inactive_excess'] or 0 for x in rr)}
    return out
def freeze_dev(gen,bank,stage):
    panel=[]
    for role in stages_roles(stage,bank,'dev'):
        for i,(family,_) in enumerate(bank.groups[('dev',role)]):
            # One predeclared ordinary placement and a second independent draw,
            # no sampling based on model/renderer outcomes.
            for n in range(2):
                idx=i*2+n
                try:s=gen.sample(1,'dev',idx,roles=(role,),family=family)
                except ValueError as e:
                    panel.append({'role':role,'family':family,'index':idx,'unavailable':str(e)});continue
                panel.append({'role':role,'family':family,'index':idx,
                    'mixture_sha256':digest(s.mixture.tobytes()),'target_sha256':digest(s.targets.tobytes()),
                    'score_start':s.score_start,'score_stop':s.score_stop,'metadata':s.metadata})
    return panel
def evaluate(head,gen,panel,stage,renderer):
    rows=[];head.eval();dll,profile,dotnet=renderer
    with subprocess.Popen([dotnet,str(dll),'reference-pipe',str(profile)],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc)
        with torch.inference_mode():
            for r in panel:
                if 'unavailable' in r:continue
                s=gen.sample(1,'dev',r['index'],roles=(r['role'],),family=r['family'])
                if digest(s.mixture.tobytes())!=r['mixture_sha256'] or digest(s.targets.tobytes())!=r['target_sha256']:raise ValueError('Frozen dev draw drift')
                x=torch.from_numpy(s.mixture[None]);_,_,w=predict(head,x);out=w[0,1].numpy()
                # N1 must preserve music intermediate; N2 independently rejects music.
                target=make_targets(s,stage)[0,1].numpy()
                lo,hi=s.score_start,s.score_stop
                ref=digital(pipe,target,lo,hi);base=digital(pipe,s.mixture,lo,hi)
                cand=digital(pipe,out,lo,hi) if valid_pcm(out) and valid_pcm(w[0,0].numpy()) else None
                err=float(np.sum((out[:,lo:hi].astype(np.float64)-target[:,lo:hi])**2)/max(np.sum(s.mixture[:,lo:hi].astype(np.float64)**2),1e-30))
                rows.append({'role':r['role'],'family':r['family'],'leakage_family':s.metadata['sources'][0]['leakage_component'],'index':r['index'],'digital':metric(ref,base,cand,target,lo,hi,'nuisance' if (stage=='n1' and r['role']=='speech') or (stage=='n2' and r['role']=='music') else 'retained'),
                    'waveform_error':err})
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError('Actual renderer failed')
    summary=summarize(rows,stage);missing=[r for r in panel if 'unavailable' in r]
    fx=summary['effects'];n=summary['speech' if stage=='n1' else 'music']
    checks={'independent_support':fx['supported_families']>=30 and fx['quiet_supported_families']>=20 and n['positive_baseline_components']>=30,
      'physical_retention':all(fx[k] is not None and fx[k]>=.9 for k in ('strict_recall','family_macro_strict')),
      'quiet_retention':all(fx[k] is not None and fx[k]>=.9 for k in ('quiet_recall','family_macro_quiet')),
      'nuisance_attenuation':(n['zero_candidate_with_positive_baseline'] or (n['digital_attenuation_db'] is not None and n['digital_attenuation_db']>=15)) and n['positive_baseline_family_median_attenuation_db'] is not None and n['positive_baseline_family_median_attenuation_db']>=15,
      'no_invented_output':n['silent_baseline_false_active_blocks']==0 and fx['unsupported_active_blocks']==0,
      'onsets':fx['onsets'][1]>0 and fx['onsets'][0]/fx['onsets'][1]>=.9,
      'direction_if_supported':fx['direction_reversed']==0 and (fx['directional_blocks']==0 or fx['direction_retained']/fx['directional_blocks']>=.9),
      'no_invalid_or_missing':not missing and all(v['invalid']==0 for v in summary.values())}
    return {'summary':summary,'rows':rows,'unavailable':missing,'phase1_component_checks':checks,'phase1_component_pass':all(checks.values())}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--index',type=Path,action='append',required=True)
    p.add_argument('--stage',choices=('n1','n2'),required=True)
    p.add_argument('--parent',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--updates',type=int,required=True);p.add_argument('--check-every',type=int,default=200)
    p.add_argument('--threads',type=int,default=2);p.add_argument('--resume-sha256')
    p.add_argument('--renderer-dll',type=Path,required=True);p.add_argument('--renderer-profile',type=Path,required=True);p.add_argument('--dotnet',required=True)
    a=p.parse_args()
    torch.set_num_threads(a.threads);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    random.seed(SEED);torch.manual_seed(SEED)
    bank=SourceBank.from_indexes(a.index,cache_bytes=256*1024*1024)
    roles=stages_roles(a.stage,bank,'train')
    # Variable scored context 0.5--1.5s retains the requested range. Actual
    # duration, unique source family coverage and throughput are recorded.
    gen=OnDemandGenerator(bank,seed=SEED,config=GeneratorConfig())
    dev=OnDemandGenerator(bank,seed=SEED+79,config=GeneratorConfig())
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    pin=renderer_identity(renderer);head,opt,parent_step=init_parent(a.stage,a.parent)
    config={'scope':'preliminary phase 1 expanded ordinary learning; not representative official DnR or deployed model',
      'stage':a.stage,'phase':1,'parent_checkpoint_sha256':sha(a.parent),'parent_step':parent_step,
      'index_sha256':[sha(x) for x in a.index],'bank_census':bank.census(),'roles':roles,
      'seed':SEED,'dev_seed':SEED+79,'renderer':pin,'check_every':a.check_every,'threads':a.threads,'lr':opt.param_groups[0]['lr'],
      'quiet_rms':QUIET_RMS,'loss':'existing clean-relative spectral+WOLA waveform+PCM20, real score-overlap spectral weights, clip5; no per-step monotonic gate','music_replay_every':4 if a.stage=='n1' else 1,
      'source_files':{n:sha(Path(__file__).with_name(n)) for n in ('train_expanded_curriculum.py','on_demand_curriculum.py','causal_separator.py','subband.py')}}
    if a.resume_sha256:
        cp=a.output/'current.pt'
        if sha(cp)!=a.resume_sha256:raise ValueError('Exact resume SHA')
        state=torch.load(cp,map_location='cpu',weights_only=True)
        if state['config']!=config:raise ValueError('Resume changed data/config')
        head.load_state_dict(state['model']);opt.load_state_dict(state['optimizer']);step=state['step'];verify_opt(head,opt,parent_step+step)
        panel=json.loads((a.output/'dev-plan.json').read_bytes())
        if digest(canonical(panel))!=state['panel_sha256']:raise ValueError('Resume panel drift')
        history=state['history'];evals=state['evaluations'];attempts=state['attempts']
        if sum('step' in h for h in history)!=step or len(history)!=attempts:raise ValueError('Resume history mismatch')
        torch.set_rng_state(state['torch_rng']);random.setstate(state['python_rng'])
    else:
        a.output.mkdir(mode=0o700,parents=True,exist_ok=False)
        panel=freeze_dev(dev,bank,a.stage)
        save_json(a.output/'config.json',config);save_json(a.output/'dev-plan.json',panel)
        step=0;history=[];evals=[];attempts=0
        # Independent parity using actual train draw, not a held-out tuning label.
        s=gen.sample(1,'train',0,roles=(roles[0],))
        x=torch.from_numpy(s.mixture[None])
        with torch.inference_mode():
            _,_,v=predict(head,x);legacy=full_sequence(SoloStage(head,a.stage),x)
            y=legacy[:,:2] if a.stage=='n1' else legacy[:,1:]
            if not torch.equal(v,y) and (v-y).abs().max()>2e-6:raise ValueError('Actual WOLA parity')
        save_json(a.output/'preflight.json',{'full_wola_max_abs':float((v-y).abs().max()),'legal_input':valid_pcm(s.mixture),'dev_panel_sha256':digest(canonical(panel))})
        ev=evaluate(head,dev,panel,a.stage,renderer);evals.append({'step':0,'evaluation':ev});print('baseline',json.dumps(ev['summary']),flush=True)
    def checkpoint():
        verify_opt(head,opt,parent_step+step)
        z={'config':config,'panel_sha256':digest(canonical(panel)),'step':step,'attempts':attempts,'model':head.state_dict(),'optimizer':opt.state_dict(),'history':history,'evaluations':evals,'torch_rng':torch.get_rng_state(),'python_rng':random.getstate()}
        tmp=a.output/'current.pt.partial';torch.save(z,tmp);tmp.chmod(0o600);tmp.replace(a.output/'current.pt')
        return sha(a.output/'current.pt')
    def finish_eval():
        nonlocal evals
        ev=evaluate(head,dev,panel,a.stage,renderer)
        evals.append({'step':step,'evaluation':ev})
        cp_sha=checkpoint()
        snap=a.output/f'evaluated-{step:06d}.pt'
        if not snap.exists():
            import shutil;shutil.copyfile(a.output/'current.pt',snap);snap.chmod(0o600)
        save_json(a.output/'metrics.json',{'config':config,'verified_updates':step,'attempts':attempts,'evaluations':[{'step':v['step'],'summary':v['evaluation']['summary'],'unavailable':len(v['evaluation']['unavailable']),'phase1_component_checks':v['evaluation']['phase1_component_checks'],'phase1_component_pass':v['evaluation']['phase1_component_pass']} for v in evals],'checkpoint_sha256':cp_sha})
        print('evaluated',step,json.dumps(ev['summary']),cp_sha,flush=True)
    checkpoint()
    if step and (step%a.check_every==0 or step==a.updates):
        if not any(v['step']==step for v in evals):finish_eval()
        elif not (a.output/f'evaluated-{step:06d}.pt').exists():
            import shutil
            shutil.copyfile(a.output/'current.pt',a.output/f'evaluated-{step:06d}.pt')
    start_time=time.monotonic()
    while step<a.updates:
        head.train();opt.zero_grad(set_to_none=True);attempts+=1
        # Do not silently replace failed source identities. Record failures;
        # exclude whole optimizer draw, remain on same exposure sequence.
        examples=[];bad=[]
        active_roles=[r for r in roles if not (a.stage=='n1' and r=='music' and (attempts-1)%4)]
        for role in active_roles:
            draw=(attempts-1)//4 if a.stage=='n1' and role=='music' else attempts-1
            try:s=gen.sample(1,'train',draw,roles=(role,));examples.append((role,s))
            except ValueError as e:bad.append({'role':role,'error':str(e)})
        if bad:
            history.append({'attempt':attempts,'failed':bad})
            if attempts>max(50,a.updates*3):raise ValueError('Too many actual generation failures')
            continue
        vals=np.zeros(3);exposure=[]
        for role,s in examples:
            losses=terms(head,s,a.stage);loss=losses[0]+losses[1]+20*losses[2]
            if not torch.isfinite(loss):raise ValueError('Nonfinite actual loss')
            (loss/len(examples)).backward();vals+=np.array([float(v.detach()) for v in losses])/len(examples)
            exposure.append({'role':role,'score_seconds':(s.score_stop-s.score_start)/48000,'metadata':s.metadata})
        norm=float(torch.nn.utils.clip_grad_norm_(head.parameters(),5.,error_if_nonfinite=True));opt.step();step+=1
        history.append({'attempt':attempts,'step':step,'loss':vals.tolist(),'raw_gradient_norm':norm,'exposure':exposure})
        if step%20==0:print('step',step,'loss',vals.tolist(),'seconds',round(time.monotonic()-start_time,2),flush=True)
        if step%50==0:checkpoint()
        if step%a.check_every==0 or step==a.updates:
            checkpoint();finish_eval()
    save_json(a.output/'result.json',{'config':config,'step':step,'attempts':attempts,'census':bank.census(),'evaluations':evals,'checkpoint_sha256':sha(a.output/'current.pt')})
if __name__=='__main__':main()
