"""Bounded DEV-only DX+FX learning diagnostic with a frozen isolated parent.
No music-overlap/full mixture training or final test. Evaluation repeats same
underlying development source pairs across explicit SNR strata; correlated
crops/strata are not independent observations. No shipping/POC qualification.
"""
import argparse, hashlib, io, json, math, time
from pathlib import Path
import numpy as np
import torch

from train_preliminary import (load_bank,mixture,tensors,objective,full_sequence,make_model,
    evaluate_row,actual_renderer,rms,ROLES,CONTEXT,SCORE,SPAN,parity)
from preliminary_isolated_diagnostic import isolated_ce, isolated_metrics, augment_isolated

SNR_LEVELS=(-18.,-12.,-6.,0.)


def dialogue_pair(bank,split,index,snr,seed=17021):
    # even index => DX+FX only. For predeclared dev, source rotation
    # covers all 12 physical recordings (and six dialogue families).
    x,y,meta=mixture(bank,split,'pairs',2*index,seed,replay=False,channel_mode='matched_mono')
    if tuple(meta['active'])!=('dx','fx'):raise ValueError('Not a dialogue+physical pair')
    if snr is not None:
        d=rms(y[0,:,CONTEXT:CONTEXT+SCORE]);f=rms(y[2,:,CONTEXT:CONTEXT+SCORE])
        if d<=0 or f<=0:raise ValueError('Pair missing active target')
        desired=10**(snr/20)
        gains=(min(1.,f/(desired*d)),min(1.,desired*d/f))
        y[0]*=gains[0];y[2]*=gains[1];x=y.sum(0)
        for src in meta['sources']:
            src['pair_snr_only_gain']=gains[0 if src['role']=='dx' else 1]
    actual=20*math.log10(rms(y[2,:,CONTEXT:CONTEXT+SCORE])/rms(y[0,:,CONTEXT:CONTEXT+SCORE]))
    if snr is not None and abs(actual-snr)>1e-4:raise ValueError('Actual SNR mismatch')
    if np.max(np.abs(x))>1 or np.any(y[1]!=0):raise ValueError('Invalid dialogue pair')
    return x,y,dict(meta,requested_snr=snr,actual_snr=actual)


def pair_loss(pred,target):
    wave,_=objective(pred,target)
    y=target[...,CONTEXT:CONTEXT+SCORE]
    p=pred[...,CONTEXT:CONTEXT+SCORE]
    # Direct N1 physical-reference supervision, in addition to final FX.
    # Relative active loss, with mixture-relative floor as existing objective.
    den=torch.maximum(y[:,2].abs().mean((1,2)),.03*y.abs().mean((2,3)).sum(1)).clamp_min(.0001)
    residual=(p[:,1:].sum(1)-y[:,2]).abs().mean((1,2))/den
    return wave+.5*residual.mean(),wave,residual.mean()


@torch.no_grad()
def network_pair_metrics(model,examples,renderer=None,folder=None):
    model.eval();rows=[]
    for i,ex in enumerate(examples):
        x,_=tensors([ex]);p=full_sequence(model,x)[0].numpy()
        row=evaluate_row(p,ex[1],ex[0],ex[2])
        fx=ex[1][2,:,CONTEXT:CONTEXT+SCORE];res=(p[1]+p[2])[:,CONTEXT:CONTEXT+SCORE]
        row['n1_residual_fx_relative_wave_error']=rms(res-fx)/max(rms(fx),1e-12)
        row['n1_residual_fx_rms_ratio']=rms(res)/max(rms(fx),1e-12)
        # Actual renderer only for first 3 paired identities per stratum (12
        # correlated cases). Full acoustic panel includes 48 cases.
        if renderer is not None and i%12<3:
            row['actual_renderer']=actual_renderer(p,ex[1],ex[0],folder,i,renderer)
        rows.append(row)
    by_snr={}
    for level in SNR_LEVELS:
        selected=[r for r in rows if r['requested_snr']==level]
        v={'rows':len(selected),'fx_relative_wave_error_mean':float(np.mean([r['fx_relative_error'] for r in selected])),
            'passthrough_relative_wave_error_mean':float(np.mean([r['fx_pass_through_relative_error'] for r in selected])),
            'silence_relative_wave_error':1.,'mean_n1_residual_fx_relative_wave_error':float(np.mean([r['n1_residual_fx_relative_wave_error'] for r in selected]))}
        for key in ('physical','quiet','nuisance_only'):
            v[key]={k:sum(r[key][k] for r in selected) for k in selected[0][key]}
        rr=[r['actual_renderer'] for r in selected if 'actual_renderer' in r]
        if rr:v['actual_renderer']={k:sum(r[k] for r in rr) for k in rr[0]}
        by_snr[str(level)]=v
    return {'strata':by_snr,'rows':rows}


def summary_guard(before,after):
    bi,ai=before['isolated'],after['isolated'];bs,ds=before['pairs']['strata'],after['pairs']['strata']
    b_fx=np.mean([v['fx_relative_wave_error_mean'] for v in bs.values()]);a_fx=np.mean([v['fx_relative_wave_error_mean'] for v in ds.values()])
    strict_retained_fraction=ai['fx']['strict_retained_bins']/max(ai['fx']['eligible_bins'],1)
    before_strict=bi['fx']['strict_retained_bins']/max(bi['fx']['eligible_bins'],1)
    before_nuisance=(bi['dx']['mean_output_ratios'][2]+bi['mx']['mean_output_ratios'][2])/2
    after_nuisance=(ai['dx']['mean_output_ratios'][2]+ai['mx']['mean_output_ratios'][2])/2
    # Exploratory rollback criteria, not substituted for acceptance threshold.
    # Count-based 10 percentage-point loss (edge included), nuisance regression,
    # and any material quiet/active digital regression on available clean support.
    b_bins=bi['fx']['strict_retained_bins'];a_bins=ai['fx']['strict_retained_bins']
    isolated_regression=b_bins-a_bins>=max(1,math.ceil(.10*bi['fx']['eligible_bins']))
    quiet_adjudication={}
    digital_regression=False
    for level in SNR_LEVELS:
        key=str(level);old=bs[key];new=ds[key];o=old.get('actual_renderer');n=new.get('actual_renderer')
        q={'before_wave_error':old['fx_relative_wave_error_mean'],'after_wave_error':new['fx_relative_wave_error_mean']}
        if level<=-12. and q['after_wave_error']>q['before_wave_error']+max(.05,.1*q['before_wave_error']):
            q['quiet_wave_regression']=True;digital_regression=True
        if o and n:
            for kind,den in [('active','clean_threshold_active_blocks' if 'clean_threshold_active_blocks' in o else 'clean_active_blocks'),('quiet','quiet_clean_active_blocks')]:
                support=o[den]
                if support!=n[den]:raise ValueError('Clean renderer support changed across checkpoints')
                before_count=o['candidate_strict_retained_'+kind+'_blocks']
                after_count=n['candidate_strict_retained_'+kind+'_blocks']
                loss=before_count-after_count
                regression=bool(support and loss>=max(1,math.ceil(.10*support)))
                q[kind]={'support':support,'before':before_count,'after':after_count,'regression':regression,
                    'scope':'available digital support' if support else 'unavailable zero clean support'}
                digital_regression|=regression
        quiet_adjudication[key]=q
    rollback=bool(a_fx>=b_fx or isolated_regression or after_nuisance>before_nuisance+.05 or digital_regression)
    return {'before_pair_fx_wave_error':float(b_fx),'after_pair_fx_wave_error':float(a_fx),
        'before_isolated_strict_fraction':before_strict,'after_isolated_strict_fraction':strict_retained_fraction,
        'before_mean_isolated_nuisance_fx_ratio':before_nuisance,'after_mean_isolated_nuisance_fx_ratio':after_nuisance,
        'rollback_exploratory_arm':rollback,'production_qualified':False,'isolated_regression':isolated_regression,'quiet_and_active_adjudication':quiet_adjudication}


def main():
    a=argparse.ArgumentParser(description=__doc__)
    for key in ('root','manifest','parent','output'):a.add_argument('--'+key,type=Path,required=True)
    a.add_argument('--parent-sha256',required=True);a.add_argument('--parent-manifest',type=Path);a.add_argument('--steps',type=int,default=120)
    a.add_argument('--renderer-dll',type=Path);a.add_argument('--renderer-profile',type=Path);a.add_argument('--dotnet',default='dotnet')
    args=a.parse_args()
    if not 1<=args.steps<=180 or args.output.exists():raise ValueError('Bounded fresh diagnostic required')
    torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.manual_seed(17021);torch.use_deterministic_algorithms(True)
    raw=args.manifest.read_bytes();data=args.parent.read_bytes()
    if hashlib.sha256(data).hexdigest()!=args.parent_sha256:raise ValueError('Parent checkpoint SHA changed')
    cp=torch.load(io.BytesIO(data),weights_only=True,map_location='cpu')
    parent_raw=args.parent_manifest.read_bytes() if args.parent_manifest else raw
    if cp['manifest_sha256']!=hashlib.sha256(parent_raw).hexdigest() or cp['kind']!='cascade_asinh_magnitude':
        raise ValueError('Parent model/source mismatch')
    if args.parent_manifest:
        old={r['id']:r for r in json.loads(parent_raw)['sources']};new={r['id']:r for r in json.loads(raw)['sources']}
        if not old.keys()<=new.keys() or any(new[k]!=v for k,v in old.items()) or any(new[k]['split']!='train' or new[k]['role']!='fx' for k in new.keys()-old.keys()):
            raise ValueError('Only exact train-FX expansion allowed')
    bank,_=load_bank(args.root,raw,decode_splits=('train','val'))
    model=make_model(cp['kind'],16);opt=torch.optim.Adam(model.parameters(),lr=.003)
    model.load_state_dict(cp['model']);opt.load_state_dict(cp['optimizer'])
    # Same 12 physical identity pair indices, repeated at distinct SNR:
    # finite family count, no frame-IID claim.
    dev_pairs=[dialogue_pair(bank,'val',i,level) for level in SNR_LEVELS for i in range(12)]
    dev_isolated=[mixture(bank,'val','isolated',i,17021,False,channel_mode='matched_mono') for i in range(36)]
    renderer=None
    if args.renderer_dll:renderer=(args.renderer_dll.resolve(strict=True),args.renderer_profile.resolve(strict=True),args.dotnet)
    before={'isolated':isolated_metrics(model,dev_isolated),'pairs':network_pair_metrics(model,dev_pairs,renderer,args.output.parent)}
    losses=[];start=time.perf_counter()
    for i in range(args.steps):
        index=cp['steps']+i;model.train();opt.zero_grad(set_to_none=True)
        if i%2==0:
            examples=[augment_isolated(mixture(bank,'train','isolated',3*index+j,17021,channel_mode='matched_mono'),index//2,j) for j in range(3)]
            x,y=tensors(examples);p=full_sequence(model,x);wave,_=objective(p,y);ce=isolated_ce(model,x,y);loss=wave+ce
            kind='isolated_replay'
        else:
            examples=[dialogue_pair(bank,'train',2*index+j,SNR_LEVELS[(i//2+j)%4] if (i//2)%5!=4 else None) for j in range(2)]
            x,y=tensors(examples);p=full_sequence(model,x);loss,wave,ce=pair_loss(p,y);kind='dialogue_fx'
        if not bool(torch.isfinite(loss)):raise ValueError('Nonfinite pair diagnostic loss')
        loss.backward()
        if any(v.grad is None or not bool(torch.isfinite(v.grad).all()) for v in model.parameters()):raise ValueError('Missing/nonfinite pair gradient')
        torch.nn.utils.clip_grad_norm_(model.parameters(),10.);opt.step()
        if i<2 or (i+1)%30==0:losses.append({'step':i+1,'kind':kind,'loss':float(loss.detach()),'wave':float(wave.detach()),'aux':float(ce.detach())})
    after={'isolated':isolated_metrics(model,dev_isolated),'pairs':network_pair_metrics(model,dev_pairs,renderer,args.output.parent)}
    guard=summary_guard(before,after)
    report={'scope':'bounded dev-only dialogue+FX training, no music-overlap/full mixture/heldout qualification',
        'parent_sha256':args.parent_sha256,'manifest_sha256':hashlib.sha256(raw).hexdigest(),
        'steps':args.steps,'stage_losses':losses,'measured_seconds':time.perf_counter()-start,
        'before':before,'after':after,'rollback_guard':guard,'streaming':parity(model,dev_pairs[0]),'test_evaluated':False}
    # Keep private candidate whether it passes or fails to support diagnosis;
    # never overwrite the parent or automatically activate this arm.
    weights=args.output.with_suffix('.pt');torch.save({'model':model.state_dict(),'optimizer':opt.state_dict(),
        'kind':cp['kind'],'steps':cp['steps']+args.steps,'manifest_sha256':hashlib.sha256(raw).hexdigest(),
        'scope':'dev-only dialogue overlap, rollback decision in paired receipt'},weights);weights.chmod(0o600)
    report['private_checkpoint_sha256']=hashlib.sha256(weights.read_bytes()).hexdigest()
    args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');args.output.chmod(0o600)
    print(json.dumps({'rollback_guard':guard,'streaming':report['streaming'],'private_checkpoint_sha256':report['private_checkpoint_sha256']}))
if __name__=='__main__':main()
