"""Train-only privileged signed-mask feasibility for the exact easy fixed panel.

No fitting; exact existing projected spectral mask and WOLA synthesis. This is
an unattainable-in-practice privileged mask reference, not a learned or causal
classification score. Projection minimizes per-bin spectral error within the
mask closure (except numerical tiny-bin guard); synthesized waveform is only
a feasible point, not asserted globally optimal in the waveform/renderer metric.
"""
import argparse
import hashlib
import math
from pathlib import Path
import tempfile

import numpy as np
import torch

from mask_panel import project,spectrum,synth
from train_dnr_prototype import exact_bytes,unique_json
from train_n1_gain_diversity import bank_from_selection,canonical,digest
from train_n1_mixture_fork import parent_artifacts,recover_target,stft,SCORE_START,SCORE_STOP,CONTEXT,SCORE
from train_n1_easy_objective_fork import SCHEMA,easy_source_hash
from train_preliminary import renderer_identity
from n1_mixture_renderer import valid_pcm,mixed_renderer_metrics
from poc4_renderer_diagnostic import hash_json

R=.5/math.sqrt(2)


def role_error(p,t):
    den=t.abs().double().square().sum()
    if not bool(den>0):raise ValueError('Expected both audible clean targets')
    return float((p-t).abs().double().square().sum()/den)


def measure(target):
    d,f=torch.from_numpy(target)[None].unbind(1);x=d+f
    # Exact legacy scored STFT frame geometry (for the objective counterpart).
    z,y,w=stft(x),stft(d),stft(f)
    m=project(z,y,imag=R,extra=R);pd=z*m;pf=z-pd
    cut=slice(SCORE_START,SCORE_STOP)
    spectral=[role_error(pr[:,cut],ref[:,cut]) for pr,ref in ((pd,y),(pf,w))]
    # Full padded inference analysis/WOLA, with Nyquist/DC constraints present
    # in actual Head. Solve each spectral bin against true dialogue, then take
    # the exact complement as N1 residual. No model inference is needed.
    z,y=spectrum(x),spectrum(d);m=project(z,y,imag=R,extra=R)
    dhat=synth(z*m,x.shape[-1]);fhat=synth(z*(1-m),x.shape[-1])
    s=slice(CONTEXT,CONTEXT+SCORE)
    waveform=[role_error(pr[...,s],ref[...,s]) for pr,ref in ((dhat,d),(fhat,f))]
    comp=float((dhat+fhat-x).abs().max())
    if comp>3e-6:raise ValueError('Projected WOLA complement identity failed')
    if (float(m.real.min())<-R-1e-6 or float(m.real.max())>1+R+1e-6 or
        float(m.imag.abs().max())>R+1e-6 or bool((m.imag[...,0]!=0).any()) or
        bool((m.imag[...,-1]!=0).any()) or not torch.equal(m.real[...,-2],m.real[...,-1])):
        raise ValueError('Projection escaped Head mask closure')
    a,b=dhat[0].numpy(),fhat[0].numpy()
    return {'projected_spectral_role_error_ratio':spectral,'projected_wola_role_error_ratio':waveform,
        'peak_dialogue':float(dhat.abs().max()),'peak_residual':float(fhat.abs().max()),
        'pcm_legal_dialogue':valid_pcm(a),'pcm_legal_residual':valid_pcm(b),
        'wola_complement_max_abs':comp,'mask_real_range':[float(m.real.min()),float(m.real.max())],
        'mask_imag_abs_max':float(m.imag.abs().max())},b


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','manifest','selection','parent-folder','census','easy-preflight','output'):
        p.add_argument('--'+k,type=Path,required=True)
    for k in ('parent-checkpoint-sha256','census-sha256','easy-preflight-sha256'):
        p.add_argument('--'+k,required=True)
    p.add_argument('--renderer-dll',type=Path);p.add_argument('--renderer-profile',type=Path);p.add_argument('--dotnet')
    a=p.parse_args();a.threads=4
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if a.output.exists() or a.output.resolve().is_relative_to(a.parent_folder.resolve()):
        raise ValueError('Fresh output required')
    _,selected,_,prior,_,_,head,_,binding=parent_artifacts(a)
    ready=unique_json(exact_bytes(a.easy_preflight,expected_sha=a.easy_preflight_sha256))
    b=ready['binding'];plan=ready['plan']
    if (ready['schema']!=SCHEMA or b['easy_source_sha256']!=easy_source_hash()
        or any(b.get(k)!=v for k,v in binding.items() if k!='updates')
        or b['easy_plan_sha256']!=digest(canonical(plan)) or ready['optimizer_updates']!=0
        or ready['test_audio_accessed']!=0 or ready['validation_audio_accessed']!=0):
        raise ValueError('Exact train-only easy preflight mismatch')
    pairs=plan['fixed_pairs'];ids={c[k]['id'] for c in pairs for k in ('primary','donor')}
    if (len(pairs)!=16 or len(ids)!=16 or
        {c['easy_pair'] for c in pairs}!=set(range(8)) or
        any(sorted(c['pair']['requested_ratio_db'] for c in pairs if c['easy_pair']==i)!=[-6,0] for i in range(8))):
        raise ValueError('Unexpected fixed pairs')
    subset={k:[r for r in rows if r['id'] in ids] for k,rows in selected.items() if k in (('train','dx'),('train','fx'))}
    bank,decoded=bank_from_selection(a.root,subset)
    if set(bank)!=ids or decoded!={i:prior[i] for i in ids}:raise ValueError('Exact train source receipt mismatch')
    renderer=None;pin=None
    if any((a.renderer_dll,a.renderer_profile,a.dotnet)):
        if not all((a.renderer_dll,a.renderer_profile,a.dotnet)):raise ValueError('Incomplete renderer identity')
        renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
        pin=renderer_identity(renderer)
        if pin!={'dll':'f82824987f91d283bf38a6e7102e5900f3ab30b7a80f8cbb2bba60e93f171dc1',
                 'core':'4783bcba8e314f34b65f4c6977d5f44083434560283d9e75a5e175dbb6d1d9d1',
                 'profile':'dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672'}:
            raise ValueError('Unexpected exact reference renderer')
    rows=[]
    with torch.inference_mode(),tempfile.TemporaryDirectory(prefix='hb-easy-mask-ceiling-') as tmp:
        for c in pairs:
            target=recover_target(bank,c);d,f=target;x=target.sum(0);m,estimated=measure(target)
            row={'pair':c['easy_pair'],'ratio_db':c['pair']['requested_ratio_db'],'target_sha256':c['target_sha256'],**m}
            if renderer is not None:
                good,metrics,reject=mixed_renderer_metrics(estimated,x,d,f,renderer,Path(tmp))
                row.update({'candidate_valid':good,'renderer':metrics,'rejection':reject})
            rows.append(row)
            print(c['easy_pair'],c['pair']['requested_ratio_db'],flush=True)
    if renderer is not None and renderer_identity(renderer)!=pin:raise ValueError('Renderer changed during audit')
    report={'scope':'train-only privileged signed mask projection; exact spectral bound within closure, feasible WOLA, not learned or qualified',
            'easy_preflight_sha256':a.easy_preflight_sha256,'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'mask_panel_sha256':hashlib.sha256((Path(__file__).resolve().parent/'mask_panel.py').read_bytes()).hexdigest(),
            'decoded_training_source_count':len(bank),'optimizer_updates':0,'test_audio_accessed':0,
            'validation_audio_accessed':0,'external_audio_accessed':0,'renderer_identity':pin,'rows':rows}
    with a.output.open('xb') as out:out.write(canonical(report))


if __name__=='__main__':main()
