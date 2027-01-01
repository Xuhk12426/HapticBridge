"""Frozen train-only objective competition diagnostic, never updates parameters.
Reuses exact first two matched continuation updates and independently fixed
train-q10 attenuation (no boost). This is local gradient evidence, not an
optimizer step, classifier qualification or an alternative deployed model.
"""
import argparse, hashlib, io, json, math
from pathlib import Path
import numpy as np
import torch
from torch.nn import functional as F
from causal_separator import full_sequence
from n1_n2_poc import SoloStage
from subband import Head
from train_dnr_prototype import exact_bytes, unique_json
from train_n1_gain_diversity import (SCORE_START,SCORE_STOP,bank_from_selection,canonical,
    exact_source_hash,model_hash,scored_objective)
from train_n1_waveform_fork import (CONTEXT,SCORE,PCM_MAX,PCM_MIN,PCM_TOP_K,
    class_mean,waveform_pcm_terms,parent_artifacts,parent_binding,prepare_batch,
    restore_fork,fork_source_sha256)

TERMS=('spectral','waveform','pcm')


def per_example(head,z,pcm,labels):
    _,_,mask=head(z,None,return_mask=True)
    z,mask=z[:,SCORE_START:SCORE_STOP],mask[:,SCORE_START:SCORE_STOP]
    flags=torch.as_tensor(labels,device=z.device,dtype=torch.bool)
    target=flags.to(z.real.dtype)[:,None,None,None,None]
    weight=z.abs().square().unsqueeze(2)
    denominator=weight.sum((1,2,3,4))
    if bool((denominator<=0).any()):raise ValueError('Unmeasurable spectral example')
    spectral=(weight*(mask-target).abs().square()).sum((1,2,3,4))/denominator
    residual=full_sequence(SoloStage(head,'n1'),pcm)[:,1]
    clean=pcm*(~flags)[:,None,None]; score=slice(CONTEXT,CONTEXT+SCORE)
    energy=pcm[...,score].square().sum((1,2))
    error=(residual[...,score]-clean[...,score]).square().sum((1,2))
    wave=error/torch.where(energy>0,energy,torch.ones_like(energy))
    routed=residual[...,:CONTEXT+SCORE]
    excess=(F.relu(routed-PCM_MAX)+F.relu(PCM_MIN-routed)).square().flatten(1)
    safety=excess.amax(1)+excess.topk(PCM_TOP_K,dim=1).values.mean(1)+excess.mean(1)
    return (spectral,wave,safety),residual


def combine(*weighted):
    return tuple(sum(w*g[i] for w,g in weighted) for i in range(len(weighted[0][1])))


def stats(a,b):
    dot=sum(float((x.double()*y.double()).sum()) for x,y in zip(a,b))
    aa=math.sqrt(sum(float(x.double().square().sum()) for x in a))
    bb=math.sqrt(sum(float(y.double().square().sum()) for y in b))
    return {'dot':dot,'norm_a':aa,'norm_b':bb,'cosine':dot/(aa*bb) if aa*bb else None,
            'first_order_derivative_along_negative_b':-dot}


def layer_stats(named,a,b):
    out={'all':stats(a,b)}
    for prefix in sorted({n.rsplit('.',1)[0] for n,_ in named}):
        ix=[i for i,(n,_) in enumerate(named) if n.rsplit('.',1)[0]==prefix]
        out[prefix]=stats([a[i] for i in ix],[b[i] for i in ix])
    ix=[i for i,(n,_) in enumerate(named) if n.startswith('out.')]
    for j,label in enumerate(('sigmoid','signed_real','imag')):
        out['out/'+label]=stats([a[i].chunk(3,0)[j] for i in ix],[b[i].chunk(3,0)[j] for i in ix])
    return out


def objective_probe(head,z,pcm,labels):
    if tuple(labels)!=(True,False,True,False):raise ValueError('Exact balanced batch required')
    named=tuple(head.named_parameters());params=tuple(p for _,p in named)
    sums={}; losses={};snapshot=model_hash(head);rng=torch.get_rng_state().clone()
    for offset in (0,2):
        zz,xx,ll=z[offset:offset+2],pcm[offset:offset+2],labels[offset:offset+2]
        v,_=per_example(head,zz,xx,ll)
        # Check exact implementation of loss, independently keeping class contributions.
        torch.testing.assert_close(class_mean(v[0],ll),scored_objective(head,zz,ll))
        for j,t in enumerate(TERMS):
            for k,role in enumerate(('dx','fx')):
                value=v[j][k]
                g=torch.autograd.grad(value,params,retain_graph=(j,k)!=(2,1))
                if not all(bool(torch.isfinite(x).all()) for x in g):raise ValueError('Nonfinite gradient')
                key=(role,t);g=tuple(x.detach()*.5 for x in g)
                sums[key]=combine((1.,sums[key]),(1.,g)) if key in sums else g
                losses[key]=losses.get(key,0.)+.5*float(value.detach())
    raw={role:sums[role,'spectral'] for role in ('dx','fx')}
    total={role:combine((1.,raw[role]),(1.,sums[role,'waveform']),(20.,sums[role,'pcm'])) for role in raw}
    ga=combine((.5,raw['dx']),(.5,raw['fx']));gb=combine((.5,total['dx']),(.5,total['fx']))
    pairs={'dx_vs_fx_spectral':(raw['dx'],raw['fx']),
           'dx_vs_fx_combined':(total['dx'],total['fx']),
           'spectral_vs_waveform_dx':(raw['dx'],sums['dx','waveform']),
           'spectral_vs_waveform_fx':(raw['fx'],sums['fx','waveform']),
           'dx_spectral_vs_control_direction':(raw['dx'],ga),
           'fx_spectral_vs_control_direction':(raw['fx'],ga),
           'dx_spectral_vs_corrected_direction':(raw['dx'],gb),
           'fx_spectral_vs_corrected_direction':(raw['fx'],gb),
           'dx_combined_vs_corrected_direction':(total['dx'],gb),
           'fx_combined_vs_corrected_direction':(total['fx'],gb)}
    if model_hash(head)!=snapshot or any(p.grad is not None for p in params) or not torch.equal(rng,torch.get_rng_state()):
        raise RuntimeError('Frozen gradient probe mutated model/RNG/gradient buffers')
    return {'losses':{role:{t:losses[role,t] for t in TERMS} for role in raw},
            'directions':{k:layer_stats(named,*v) for k,v in pairs.items()}}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('root','manifest','selection','parent-folder','control-folder','corrected-folder','output'):
        p.add_argument('--'+key,type=Path,required=True)
    for key in ('parent-checkpoint-sha256','control-checkpoint-sha256','corrected-checkpoint-sha256'):
        p.add_argument('--'+key,required=True)
    a=p.parse_args();a.threads=4
    if a.output.exists() or any(a.output.resolve().is_relative_to(f.resolve()) for f in (a.parent_folder,a.control_folder,a.corrected_folder)):
        raise ValueError('Fresh output outside historical checkpoints required')
    torch.set_num_threads(a.threads);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    parent,selected,_,prior,_,plan,head,opt=parent_artifacts(a)
    binding=parent_binding(a,parent,plan,head);models={'parent':head};hashes={'parent':a.parent_checkpoint_sha256}
    for name,folder,sha,arm in [('control',a.control_folder,a.control_checkpoint_sha256,'control'),('corrected',a.corrected_folder,a.corrected_checkpoint_sha256,'waveform-pcm')]:
        run=unique_json(exact_bytes(folder/'run.json'))
        if (any(run.get(k)!=v for k,v in binding.items()) or run.get('arm')!=arm
                or run.get('weight_decision',{}).get('weights')!={'waveform':1.,'pcm':20.}):
            raise ValueError('Fork binding or fixed loss weight mismatch')
        h=Head(48,1,phase=True,signed=True,frequency_layout='ordered');o=torch.optim.Adam(h.parameters(),lr=.001)
        state=restore_fork(folder/'current.pt',sha,h,o,run)
        if state['cursor']!=160 or state['global_step']!=560:raise ValueError('Incomplete candidate')
        result=unique_json(exact_bytes(folder/'result.json'))
        receipts=unique_json(exact_bytes(folder/'evaluated_receipts.json'))
        if (result.get('config')!=run or result.get('checkpoint_sha256')!=sha
                or result.get('evaluated_checkpoint_sha256')!=receipts
                or receipts.get('160')!=sha or set(receipts)!={'80','160'}):
            raise ValueError('Frozen fork result or snapshot receipt mismatch')
        for local,digest in receipts.items():
            exact_bytes(folder/f'evaluated-local{int(local):03d}-global{400+int(local):03d}.pt', expected_sha=digest, cap=128*1024**2)
        models[name]=h;hashes[name]=sha
    ids={r['id'] for item in plan['updates'][:2] for r in item['batch']}
    chosen={k:[r for r in rows if r['id'] in ids] for k,rows in selected.items() if k[0]=='train'}
    bank,dec=bank_from_selection(a.root,chosen)
    if set(bank)!=ids or dec!={k:prior[k] for k in ids}:raise ValueError('Train decode/selection mismatch')
    cases=[];q10=parent['train_level_boundaries']['q10']
    for item in plan['updates'][:2]:
        z,pcm,labels,applied=prepare_batch(bank,item)
        rms=torch.tensor([x['input_rms'] for x in applied],dtype=pcm.dtype)
        for cond in ('actual_native_plan','attenuated_at_train_q10'):
            scale=torch.ones_like(rms) if cond=='actual_native_plan' else (q10/rms).clamp(max=1.)
            zz=z*scale[:,None,None,None];xx=pcm*scale[:,None,None]
            cases.append({'step':item['global_step'],'condition':cond,'roles':['dx','fx','dx','fx'],
                'actual_input_rms':(rms*scale).tolist(),'scale':scale.tolist(),
                'models':{name:objective_probe(h,zz,xx,labels) for name,h in models.items()}})
    out={'scope':'frozen train-only local first-order derivatives; no optimizer step, Adam direction, or qualification',
         'parent_binding':binding,'checkpoint_hashes':hashes,'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
         'train_sources':len(bank),'validation_files_accessed':0,'test_files_accessed':0,'cases':cases}
    with a.output.open('x') as f:json.dump(out,f,indent=2,allow_nan=False);f.write('\n')


if __name__=='__main__':main()
