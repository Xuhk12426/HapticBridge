"""Bounded DEV-only phase-sensitive N1 correction experiment.
Warm start exact conditioned Cascade parent; no heldout test. Paired steps
supervise only N1 against actual aligned training FX. Isolated replay retains
DX/MX/FX responsibilities. No clean reference is an inference input.
"""
import argparse,copy,hashlib,io,json,math,time
from pathlib import Path
from collections import Counter
import numpy as np
import torch
from torch.nn import functional as F
from causal_separator import _analyse,_window,FRAME,HOP,PREFIX,full_sequence
from train_preliminary import (load_bank,mixture,tensors,objective,parity,make_model,
    CONTEXT,SCORE,rms)
from preliminary_complex_n1 import ComplexConditionedCascade,N1Only,BOX,load_exact_parent
from preliminary_isolated_diagnostic import isolated_ce,isolated_metrics,augment_isolated
from preliminary_tactile_active_pairs import fixed_fx_pair
from preliminary_oracle_pairs import render,acoustic_metrics,digital_metrics


def phase_targets(model,x,target):
    def spec(v):
        tail=(-v.shape[-1])%HOP+PREFIX
        return _analyse(F.pad(v,(PREFIX,tail)).unfold(-1,FRAME,HOP).transpose(1,2),_window(v))
    X=spec(x);FX=spec(target[:,2]);den=X.abs().square()
    observed=den>1e-20
    ratio=torch.where(observed,FX*X.conj()/den.clamp_min(1e-20),torch.zeros_like(X))
    fx_base=ratio.real.clamp(0,1)
    dx_target=1-fx_base
    delta=-(ratio-fx_base)
    ideal_real=delta.real.clamp(-BOX,BOX)
    ideal_imag=delta.imag.clamp(-BOX,BOX).clone();ideal_imag[...,0]=0;ideal_imag[...,-1]=0
    ideal=torch.complex(ideal_real,ideal_imag)
    _,_,logits,corr=model.dialogue.separate(X)
    centers=torch.arange(X.shape[1])*HOP-PREFIX+FRAME//2
    valid=observed & ((centers>=CONTEXT)&(centers<CONTEXT+SCORE))[None,:,None,None]
    # Shared mixture energy and true physical-source energy balanced
    # separately per example; no tiny/impossible bins and no per-inference
    # waveform normalization. Prevent loud DX-only bins dominating all loss.
    def weights(power):
        w=power*valid;return w/w.sum((1,2,3),keepdim=True).clamp_min(1e-12)
    w=.5*weights(den)+.5*weights(FX.abs().square())
    bce=(F.binary_cross_entropy_with_logits(logits,dx_target,reduction='none')*w).sum((1,2,3)).mean()
    c=((corr-ideal).abs()*w/BOX).sum((1,2,3)).mean()
    return bce,c


def carry_optimizer(parent,opt,model,new):
    old=dict(parent.named_parameters());cur=dict(model.named_parameters())
    for name,p in old.items():
        if name not in cur or cur[name].shape!=p.shape:raise ValueError('Old optimizer parameter mismatch')
        if p in opt.state:new.state[cur[name]]=copy.deepcopy(opt.state[p])
    if len(opt.param_groups)!=1 or len(new.param_groups)!=1:raise ValueError('Optimizer group mismatch')
    for k,v in opt.param_groups[0].items():
        if k!='params':new.param_groups[0][k]=copy.deepcopy(v)
    return len(new.state)


def model_eval(model,ex,pairs,renderer,parent):
    with torch.no_grad():
        model.eval();out=[]
        for item,old in pairs:
            x,_=tensors([item]);p=full_sequence(model,x)[0].numpy();ref=render(item[1][2],renderer,parent)
            active=ref.max(1)>=max(1.,float(ref.max())*.05)
            def ar(a):return np.sqrt(np.mean(a[...,CONTEXT:CONTEXT+SCORE].reshape(2,-1,240).astype(np.float64)**2,axis=(0,2)))
            f,d=ar(item[1][2]),ar(item[1][0]);quiet=active&(f>=10**(-70/20))&(d>=.001)&(f<=d*10**(-6/20))
            if int(quiet.sum())!=old['quiet_clean_active']:raise ValueError('Frozen clean support changed')
            row={'index':old['index'],'snr':old['snr'],'quiet_clean_active':int(quiet.sum()),
                'quiet_clean_energy':float(np.sum(ref[quiet]**2)),'before':old['acoustic']['before_full'],
                'before_digital':old['digital']['before_full']}
            for name,v in [('full',p[2]),('n1_only',p[1]+p[2])]:
                row[name]={'acoustic':acoustic_metrics(v,item[1][2],item[1][0])}
                try:row[name]['digital']=digital_metrics(render(v,renderer,parent),ref,quiet)
                except ValueError as e:row[name]['digital']={'unavailable':str(e)}
            out.append(row)
        return {'isolated':isolated_metrics(model,ex),'pairs':out}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','manifest','parent-manifest','parent','oracle-receipt','renderer-dll','renderer-profile','output'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--parent-sha256',required=True);p.add_argument('--steps',type=int,default=120);p.add_argument('--dotnet',default='dotnet')
    a=p.parse_args()
    if not 1<=a.steps<=180 or a.output.exists():raise ValueError('Bounded fresh diagnostic required')
    torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.manual_seed(17021);torch.use_deterministic_algorithms(True)
    raw=a.manifest.read_bytes();parent_raw=a.parent_manifest.read_bytes();data=a.parent.read_bytes()
    if hashlib.sha256(data).hexdigest()!=a.parent_sha256:raise ValueError('Parent hash mismatch')
    cp=torch.load(io.BytesIO(data),weights_only=True,map_location='cpu')
    if cp['manifest_sha256']!=hashlib.sha256(parent_raw).hexdigest() or cp['kind']!='cascade_asinh_magnitude':
        raise ValueError('Parent kind or manifest mismatch')
    old={r['id']:r for r in json.loads(parent_raw)['sources']};new={r['id']:r for r in json.loads(raw)['sources']}
    if not old.keys()<=new.keys() or any(new[k]!=v for k,v in old.items()) or any(new[k]['split']!='train' or new[k]['role']!='fx' for k in new.keys()-old.keys()):raise ValueError('Train-only expansion mismatch')
    bank,_=load_bank(a.root,raw,decode_splits=('train','val'))
    prior=make_model(cp['kind'],16);prior.load_state_dict(cp['model']);old_opt=torch.optim.Adam(prior.parameters(),lr=.003);old_opt.load_state_dict(cp['optimizer'])
    model=ComplexConditionedCascade(16);load_exact_parent(model,cp['model']);opt=torch.optim.Adam(model.parameters(),lr=.003)
    carried=carry_optimizer(prior,old_opt,model,opt)
    dev_isolated=[mixture(bank,'val','isolated',i,17021,False,channel_mode='matched_mono') for i in range(36)]
    with torch.no_grad():
        x,_=tensors([dev_isolated[0]]);zero_parity=float((full_sequence(prior,x)-full_sequence(model,x)).abs().max())
    if zero_parity>2e-6:raise ValueError('Zero correction parent mismatch')
    receipt_raw=a.oracle_receipt.read_bytes();receipt=json.loads(receipt_raw)
    if receipt['before_sha256']!=a.parent_sha256 or receipt['manifest_sha256']!=hashlib.sha256(raw).hexdigest():raise ValueError('Exact oracle development panel mismatch')
    pairs=[]
    for row in receipt['rows']:
        ex,error=fixed_fx_pair(bank,row['index'],row['snr'])
        if error or ex[2]!=row['metadata']:raise ValueError('Frozen pair changed')
        pairs.append((ex,row))
    before_iso=isolated_metrics(prior,dev_isolated);renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    losses=[];counts=Counter();skips=0;start=time.perf_counter()
    for i in range(a.steps):
        cursor=cp['steps']+i;model.train();opt.zero_grad(set_to_none=True)
        if i%2==0:
            examples=[augment_isolated(mixture(bank,'train','isolated',cursor*3+j,17021,channel_mode='matched_mono'),cursor//2,j) for j in range(3)]
            x,y=tensors(examples);p=full_sequence(model,x);wave,_=objective(p,y);ce=isolated_ce(model,x,y);loss=wave+ce;aux={'isolated_ce':float(ce.detach())}
            kind='isolated_replay'
        else:
            snr=(-18.,-12.,-6.,0.)[(i//2)%4]
            examples=[]
            for j in range(2):
                for attempt in range(48):
                    ex,why=fixed_fx_pair(bank,cursor*101+j*49+attempt,snr,split='train')
                    if ex is not None:examples.append(ex);break
                    skips+=1
                else:raise ValueError('No feasible bounded training pair for requested SNR')
            counts[str(snr)]+=2
            x,y=tensors(examples);p=full_sequence(N1Only(model.dialogue),x);wave,_=objective(p,y)
            mask,corr=phase_targets(model,x,y);loss=wave+mask+corr;aux={'mask_bce':float(mask.detach()),'complex_correction_loss':float(corr.detach())}
            kind='phase_sensitive_n1_only'
            n2_before={k:v.detach().clone() for k,v in model.music.named_parameters()}
        if not bool(torch.isfinite(loss)):raise ValueError('Nonfinite loss')
        loss.backward()
        grad={k:float(v.grad.norm()) for k,v in model.named_parameters() if v.grad is not None}
        if not grad or any(not math.isfinite(g) for g in grad.values()):raise ValueError('Nonfinite gradients')
        if i%2 and any(k.startswith('music.') for k in grad):raise ValueError('N2 gradient during isolated N1 pair optimization')
        old_corr={k:v.detach().clone() for k,v in model.dialogue.named_parameters() if k.startswith('correction_')}
        torch.nn.utils.clip_grad_norm_(model.parameters(),10.);opt.step()
        if i%2 and any(not torch.equal(v,n2_before[k]) for k,v in model.music.named_parameters()):raise ValueError('N2 parameter changed in N1 pair update')
        delta={k:float((v.detach()-old_corr[k]).norm()) for k,v in model.dialogue.named_parameters() if k.startswith('correction_')}
        if i%2 and (not any(v>0 for v in delta.values()) or not any(v>0 for k,v in grad.items() if 'correction_' in k)):
            raise ValueError('Complex correction received no real gradient/update')
        if i<2 or (i+1)%30==0:losses.append({'step':i+1,'kind':kind,'loss':float(loss.detach()),'wave':float(wave.detach()),'aux':aux,'correction_parameter_delta':delta,'correction_gradient':{k:v for k,v in grad.items() if 'correction_' in k}})
    actual=model_eval(model,dev_isolated,pairs,renderer,a.output.parent);summary={}
    for level in (-18.,-12.,-6.):
        rr=[r for r in actual['pairs'] if r['snr']==level];v={'feasible':len(rr),'quiet_clean_active_blocks':sum(r['quiet_clean_active'] for r in rr),'quiet_clean_energy':sum(r['quiet_clean_energy'] for r in rr)}
        for name in ('full','n1_only'):
            av=[q[name]['acoustic'] for q in rr];dig=[q[name]['digital'] for q in rr if 'unavailable' not in q[name]['digital']]
            v[name]={'mean_fx_error':float(np.mean([x['relative_wave_error'] for x in av])),'renderer_count':len(dig),'unavailable':len(rr)-len(dig)}
            if dig:v[name].update({k:sum(x[k] for x in dig) for k in dig[0]})
        v['parent_mean_fx_error']=float(np.mean([q['before']['relative_wave_error'] for q in rr]))
        v['parent_strict_quiet']=sum(q['before_digital']['strict_quiet'] for q in rr)
        summary[str(level)]=v
    pre_fx=before_iso['fx'];post_fx=actual['isolated']['fx']
    isolated_drop=pre_fx['strict_retained_bins']-post_fx['strict_retained_bins']
    isolated_nuisance_before=(before_iso['dx']['mean_output_ratios'][2]+before_iso['mx']['mean_output_ratios'][2])/2
    isolated_nuisance_after=(actual['isolated']['dx']['mean_output_ratios'][2]+actual['isolated']['mx']['mean_output_ratios'][2])/2
    paired_improvement=all(v['full']['mean_fx_error']<v['parent_mean_fx_error'] and
        v['full'].get('strict_quiet',0)>=v['parent_strict_quiet'] and v['full']['unavailable']==0 for v in summary.values())
    rollback=bool(not paired_improvement or isolated_drop>=max(1,math.ceil(.1*pre_fx['eligible_bins'])) or
        isolated_nuisance_after>isolated_nuisance_before+.05)
    diagnostic_ex=mixture(bank,'val','isolated',2,17021,False,channel_mode='controlled_stereo')
    with torch.no_grad():
        model.eval();sx,_=tensors([diagnostic_ex]);sp=full_sequence(model,sx)
        swap=float((full_sequence(model,sx.flip(1))-sp.flip(2)).abs().max())
        polarity=float((full_sequence(model,-sx)+sp).abs().max())
        mix_error=float((sp.sum(1)-sx).abs().max())
    result={'scope':'bounded DEV-only complex N1 comparison, no test or qualification','parent_sha256':a.parent_sha256,
        'manifest_sha256':hashlib.sha256(raw).hexdigest(),'oracle_receipt_sha256':hashlib.sha256(receipt_raw).hexdigest(),
        'zero_correction_parent_parity':zero_parity,'carried_adam_parameter_states':carried,'steps':a.steps,
        'accepted_training_pair_snr_counts':dict(counts),'gain_infeasible_training_attempts':skips,'loss_trace':losses,
        'before_isolated':before_iso,'after_isolated':actual['isolated'],'paired_summary':summary,'paired_rows':actual['pairs'],
        'seconds':time.perf_counter()-start,'streaming':parity(model,pairs[0][0]),'test_evaluated':False,
        'controlled_stereo_swap_max_abs_error':swap,'controlled_polarity_max_abs_error':polarity,
        'controlled_mixture_consistency_max_abs':mix_error,'exploratory_rollback':rollback,'production_qualified':False}
    weights=a.output.with_suffix('.pt');torch.save({'model':model.state_dict(),'optimizer':opt.state_dict(),'kind':'complex_conditioned_cascade',
        'steps':cp['steps']+a.steps,'manifest_sha256':hashlib.sha256(raw).hexdigest(),'scope':'private dev-only'},weights);weights.chmod(0o600)
    result['private_checkpoint_sha256']=hashlib.sha256(weights.read_bytes()).hexdigest()
    a.output.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n');a.output.chmod(0o600)
    print(json.dumps({'summary':summary,'isolated':actual['isolated'],'streaming':result['streaming']},allow_nan=False))
if __name__=='__main__':main()
