"""Privileged true-target complex-ratio representation audit on exact train32.

No model, no optimization, no new audio. Existing bounded signed projection
was already evaluated on these cases; compare physically required ideal
complex correction magnitudes, tied vs independent real Nyquist, and
source-only weighted bound quantiles. The ideal ratio may be huge where real
sources cancel; it is unavailable in real inference. It is not permission
to amplify audio, nor a claim of global WOLA/digital optimality.
"""
import argparse
import hashlib
import math
from pathlib import Path
import statistics
import subprocess
import tempfile

import numpy as np
import torch

from causal_separator import HOP,PREFIX
from mask_panel import spectrum,synth
from n1_easy_mask_ceiling import R,role_error
from n1_moderate_mask_ceiling import EXPECTED_PREFLIGHT,EXPECTED_MANIFEST,pcm,pipe_render,rms,direct_render
from n1_mixture_renderer import valid_pcm,score_outputs,summarize_mixed
from digital_replay import Renderer
from train_n1_mixture_fork import recover_target,stft,CONTEXT,SCORE,SCORE_START,SCORE_STOP
from train_n1_gain_diversity import canonical,digest
from train_preliminary import decode,renderer_identity,families
from train_n1_moderate_diversity import source_hash,source_manifest,SCHEMA
from train_dnr_prototype import exact_bytes,unique_json

OLD_RECEIPT_SHA='481720e329a8e9835fed9dee4158757ea4b0a8e5262332b137388da85e3b80d3'
# Predeclared effect-energy quantiles for *diagnostic* correction bounds.
# These are distribution probes, not qualification criteria or selected
# architecture limits. Digital acceptance remains unchanged and separately
# measured through the real renderer.
BOUND_QUANTILES=(.975,.99)
REPORT_QUANTILES=(0.,.5,.9,.95,.975,.99,.999,1.)


def ideal_ratio(x,y,tie):
    """Exact nonzero-bin complex solution. No numerical inverse floor; use
    safe denominators only at exact mathematical zeros. The tied real pair
    is its least-squares projection when no finite bound applies.
    """
    nonzero=x.abs()>0
    m=torch.where(nonzero,y*torch.conj(x)/torch.where(nonzero,x.abs().square(),1.),torch.zeros_like(x))
    re=m.real.clone();im=m.imag.clone()
    im[...,0]=0;im[...,-1]=0
    if tie:
        xx=x[...,-2:];yy=y[...,-2:]
        den=xx.abs().square().sum(-1,keepdim=True)
        top=(yy*xx.conj()).real.sum(-1,keepdim=True)
        re[...,-2:]=torch.where(den>0,top/torch.where(den>0,den,1.),0.)
    return torch.complex(re,im)


def correction(m):
    """Per-bin minimum expansion of the original [-r, 1+r] real, ±r imag
    box sufficient to include this ideal ratio jointly."""
    return torch.maximum(torch.maximum((-m.real).clamp_min(0),(m.real-1).clamp_min(0)),m.imag.abs())


def bounded(m,r,tie):
    re=m.real.clamp(-r,1+r);im=m.imag.clamp(-r,r)
    if float(re.min())<-r-1e-12 or float(re.max())>1+r+1e-12 or float(im.abs().max())>r+1e-12:raise ValueError('Mask clamp escaped exact uniform box')
    if tie and not torch.equal(re[...,-2],re[...,-1]):raise ValueError('Tied pair lost under projection')
    if bool((im[...,0]!=0).any()) or bool((im[...,-1]!=0).any()):raise ValueError('Real-input imaginary edge escaped')
    return torch.complex(re,im)


def weighted_quantiles(v,w,quantiles):
    v=np.asarray(v,dtype=np.float64).reshape(-1)
    w=np.asarray(w,dtype=np.float64).reshape(-1)
    if len(v)!=len(w) or not np.isfinite(v).all() or not np.isfinite(w).all() or np.any(w<0):raise ValueError('Invalid quantile samples')
    ok=w>0
    if not np.any(ok):return {str(q):None for q in quantiles}
    v=v[ok];w=w[ok];o=np.argsort(v,kind='stable');v=v[o];cs=np.cumsum(w[o])
    idx=np.searchsorted(cs,np.asarray(quantiles)*cs[-1],side='left').clip(0,len(cs)-1)
    return {str(q):float(v[i]) for q,i in zip(quantiles,idx)}


def build_case(target):
    raw=torch.from_numpy(target)[None]
    # Preserve actual routed float32 mixture before privileged float64 FFT.
    x=raw.sum(1).double();d=raw[:,0].double();f=raw[:,1].double()
    z=spectrum(x);y=spectrum(d);zfx=spectrum(f)
    orig=stft(x);offset=PREFIX//HOP
    if PREFIX%HOP or not torch.allclose(orig,z[:,offset:offset+orig.shape[1]],rtol=0,atol=1e-12):
        raise ValueError('Exact WOLA scored-frame geometry drift')
    s=slice(SCORE_START+offset,SCORE_STOP+offset)
    a=ideal_ratio(z,y,True);b=ideal_ratio(z,y,False)
    if not torch.equal(a.real[...,-2],a.real[...,-1]) or not bool(torch.isfinite(a).all() and torch.isfinite(b).all()):
        raise ValueError('Invalid ideal representation')
    return x,d,f,z,y,zfx,a,b,s


def distribution(cases):
    values={'independent':[],'tied':[]};wfx=[];wdx=[];wmix=[];allz=[];canc=[];freq=[]
    for x,d,f,z,y,fx,a,b,s in cases:
        zg,yg,fg=z[:,s],y[:,s],fx[:,s]
        den=yg.abs()+fg.abs()
        ratio=torch.where(den>0,zg.abs()/torch.where(den>0,den,1),torch.ones_like(den))
        canc.append(ratio.numpy().reshape(-1));allz.append(zg.abs().numpy().reshape(-1))
        wfx.append(fg.abs().square().numpy().reshape(-1));wdx.append(yg.abs().square().numpy().reshape(-1));wmix.append(zg.abs().square().numpy().reshape(-1))
        freq.append(np.broadcast_to(np.arange(z.shape[-1],dtype=np.float64)*(48000/(2*(z.shape[-1]-1))),zg.shape).reshape(-1))
        for k,m in [('tied',a[:,s]),('independent',b[:,s])]:
            values[k].append(np.stack((m.real.abs().numpy().reshape(-1),m.imag.abs().numpy().reshape(-1),correction(m).numpy().reshape(-1))))
    fx=np.concatenate(wfx);dx=np.concatenate(wdx);mix=np.concatenate(wmix);z=np.concatenate(allz);cancel=np.concatenate(canc);freq=np.concatenate(freq)
    nz=z>0;total=float(fx.sum())
    if total<=0 or not np.any(nz):raise ValueError('Empty clean scored source')
    payload={'scored_complex_bins_including_channel_pairs':len(z),'exact_zero_mix_bins':int((~nz).sum()),
             'exact_zero_mix_nonzero_effect_bins':int(((~nz)&(fx>0)).sum()),
             'effect_energy_fraction_at_exact_zero_mix':float(fx[~nz].sum()/total),
             'dialogue_energy_fraction_at_exact_zero_mix':float(dx[~nz].sum()/dx.sum()),
             'tiny_nonzero_mix_bins_at_magnitude_le_1e_minus20':int((nz&(z<=1e-20)).sum()),
             'effect_energy_fraction_at_tiny_nonzero_mix':float(fx[nz&(z<=1e-20)].sum()/total),
             'dialogue_energy_fraction_at_tiny_nonzero_mix':float(dx[nz&(z<=1e-20)].sum()/dx.sum()),
             'scored_effect_power':total,'scored_mix_power':float(mix.sum()),'cancellation':{},'masks':{}}
    for level in (0.,.01,.1,.5):
        below=cancel<=level
        payload['cancellation'][str(level)]={'bins':int(below.sum()),'fraction_clean_effect_power':float(fx[below].sum()/total)}
    for variant,raw in values.items():
        data=np.concatenate(raw,axis=1);fields={}
        for i,name in enumerate(('absolute_real','absolute_imag','required_box_expansion')):
            w=data[i];fields[name]={'per_bin_nonzero_quantiles':weighted_quantiles(w,nz.astype(float),REPORT_QUANTILES),
                'effect_energy_weighted_quantiles':weighted_quantiles(w,fx*nz,REPORT_QUANTILES),
                'mixture_energy_weighted_quantiles':weighted_quantiles(w,mix*nz,REPORT_QUANTILES),
                'dialogue_energy_weighted_quantiles':weighted_quantiles(w,dx*nz,REPORT_QUANTILES)}
        required=data[-1];outside=(required>R)&nz
        payload['masks'][variant]={**fields,'fraction_nonzero_bins_outside_current_box':float(outside.sum()/nz.sum()),
            'fraction_clean_effect_power_outside_current_box':float(fx[outside].sum()/total),
            'low_frequency_evidence':{}}
        for label,scope in [('0-375Hz',freq<375),('375-820Hz',(freq>=375)&(freq<820)),('820Hz+',freq>=820)]:
            part=scope&nz;weight=fx*part
            payload['masks'][variant]['low_frequency_evidence'][label]={
                'effect_power':float(weight.sum()),
                'effect_power_fraction_outside_original_box':float(fx[outside&scope].sum()/weight.sum()) if weight.sum()>0 else None,
                'effect_power_weighted_required_expansion':weighted_quantiles(required,weight,REPORT_QUANTILES)}
    return payload


def measure_variant(case,m):
    x,d,f,z,y,zfx,_,_,s=case
    if m is None:
        md=y;mf=zfx
    else:
        if not bool(torch.isfinite(m).all()):raise ValueError('Nonfinite ideal mask')
        md=z*m;mf=z-md
    sd=role_error(md[:,s],y[:,s]);sf=role_error(mf[:,s],zfx[:,s])
    dh=synth(md,x.shape[-1]);fh=synth(mf,x.shape[-1])
    comp=float((dh+fh-x).abs().max())
    if comp>3e-6:raise ValueError('Exact WOLA complement changed')
    t=slice(CONTEXT,CONTEXT+SCORE)
    return dh[0].float().numpy(),fh[0].float().numpy(),{
        'spectral_dx_error_ratio':sd,'spectral_fx_error_ratio':sf,
        'wola_dx_error_ratio':role_error(dh[...,t],d[...,t]),
        'wola_fx_error_ratio':role_error(fh[...,t],f[...,t]),
        'wola_fx_output_power_ratio':float(fh[...,t].square().sum()/f[...,t].square().sum()),
        'wola_max_abs_complement_error':comp,'mask_max_real_abs':float(m.real.abs().max()) if m is not None else None,'mask_max_imag_abs':float(m.imag.abs().max()) if m is not None else None,
        'minimum_uniform_box_expansion_full_span':float(correction(m).max()) if m is not None else None}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('new-root','new-manifest','preflight','prior-ceiling','renderer-dll','renderer-profile','output'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dotnet',required=True);a=p.parse_args()
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if a.output.exists() or a.output.resolve().is_relative_to(a.new_root.resolve()):raise ValueError('Fresh output required')
    planned=a.output.with_name(a.output.stem+'-bound-plan.json')
    if planned.exists():raise ValueError('Fresh input-only bound plan required')
    old=unique_json(exact_bytes(a.prior_ceiling,expected_sha=OLD_RECEIPT_SHA))
    pf=unique_json(exact_bytes(a.preflight,expected_sha=EXPECTED_PREFLIGHT));cfg=pf['config']
    if (cfg['schema']!=SCHEMA or cfg['source_sha256']!=source_hash() or cfg['new_manifest_sha256']!=EXPECTED_MANIFEST or cfg['plan_sha256']!=digest(canonical(pf['plan']))
        or any(pf[k]!=0 for k in ('optimizer_updates','dev_audio_accessed','test_audio_accessed')) or old['preflight_sha256']!=EXPECTED_PREFLIGHT or old['manifest_sha256']!=EXPECTED_MANIFEST):
        raise ValueError('Exact train preflight or prior bounded evidence drift')
    panel=pf['plan']['novel_fixed_cases'];ids={c[k]['id'] for c in panel for k in ('primary','donor')}
    if len(panel)!=32 or len(ids)!=16 or [r['target_sha256'] for r in old['rows']]!=[c['target_sha256'] for c in panel]:raise ValueError('Case correspondence changed')
    bank={};receipts={}
    for r in source_manifest(exact_bytes(a.new_manifest,expected_sha=EXPECTED_MANIFEST)):
        if r['id'] not in ids:continue
        if r['split']!='train' or r['reserve']:raise ValueError('Train-only scope')
        v,receipt=decode(a.new_root,r)
        if receipt!=pf['decoded_train_receipts'][r['id']] or receipt['decoded_sha256']!=r['expected_decoded_sha256']:raise ValueError('Exact reviewed media changed')
        bank[r['id']]=(r,v);receipts[r['id']]=receipt
    if set(bank)!=ids:raise ValueError('Train source coverage mismatch')
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet);pin=renderer_identity(renderer)
    if pin!=cfg['renderer_identity'] or pin!=old['renderer_identity']:raise ValueError('Exact actual renderer changed')
    with torch.inference_mode():
        targets=[recover_target(bank,c) for c in panel]
        if not all(valid_pcm(t[0]) and valid_pcm(t[1]) and valid_pcm(t.sum(0)) for t in targets):raise ValueError('Unrepresentable frozen source')
        geometries=[build_case(t) for t in targets]
        dist=distribution(geometries)
        family_dist={str(i):distribution(geometries[i*4:i*4+4]) for i in range(8)}
        # Input-only rule: find common tied-constraint required correction
        # magnitude at each effect-energy weighted quantile. Report exact
        # magnitudes, not arbitrary powers, and compare to existing R. Do not
        # change selection according to renderer results.
        q=dist['masks']['tied']['required_box_expansion']['effect_energy_weighted_quantiles']
        bounds={}
        for level in BOUND_QUANTILES:
            v=q[str(level)]
            if v is not None and v>R and v not in bounds.values():bounds['tied_effect_power_q'+str(level)]=v
        design={'scope':'source-only empirical bound candidates from clean target spectral energy; no renderer output used to choose bounds',
                 'preflight_sha256':EXPECTED_PREFLIGHT,'manifest_sha256':EXPECTED_MANIFEST,'prior_bounded_receipt_sha256':OLD_RECEIPT_SHA,
                 'source_sha256':digest(Path(__file__).read_bytes()),'renderer_identity':pin,'case_target_hashes':[c['target_sha256'] for c in panel],
                 'initial_existing_bound':R,'retained_bound_candidates':bounds,
                 'unbounded_variants':['ideal_tied_real_nyquist','ideal_independent_real_nyquist','direct_clean_spectrum'],
                 'distribution':dist,'distribution_by_family_ordinal':family_dist,'derived_before_renderer_scores':True,'optimizer_updates':0,'dev_audio_accessed':0,'test_audio_accessed':0}
        with planned.open('xb') as o:o.write(canonical(design))
        rr={k:[] for k in [*bounds,'ideal_tied_real_nyquist','ideal_independent_real_nyquist','direct_clean_spectrum']}
        parity=0;dll,profile,dotnet=renderer
        with tempfile.TemporaryDirectory(prefix='hb-ideal-mask-render-',dir=a.output.parent) as temp,subprocess.Popen([dotnet,str(dll),'reference-pipe',str(profile)],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            pipe=Renderer(proc);tmp=Path(temp)
            for i,(target,case,c) in enumerate(zip(targets,geometries,panel)):
                d,f=target;raw_f=pcm(f);base=pcm(d+f)
                clean_out=pipe_render(pipe,raw_f);base_out=pipe_render(pipe,base)
                if i in (0,31):
                    for bv,out in [(raw_f,clean_out),(base,base_out)]:
                        if out!=direct_render(bv,renderer,tmp):raise ValueError('Reference pipe/file parity failure')
                        parity+=1
                cy,bx=rms(clean_out),rms(base_out)
                a0,b0=case[6],case[7]
                variants={k:bounded(a0,r,True) for k,r in bounds.items()}
                variants['ideal_tied_real_nyquist']=a0;variants['ideal_independent_real_nyquist']=b0;variants['direct_clean_spectrum']=None
                for name,m in variants.items():
                    dh,fh,acoustic=measure_variant(case,m);good=valid_pcm(fh)
                    outputs={'clean':cy,'baseline':bx}
                    if good:
                        b=pcm(fh);raw=pipe_render(pipe,b)
                        if i in (0,31):
                            if raw!=direct_render(b,renderer,tmp):raise ValueError('Reference pipe/file mask parity failure')
                            parity+=1
                        outputs['candidate']=rms(raw)
                    digital=score_outputs(outputs,d,f)
                    if (digital['clean_threshold_active_blocks']!=c['clean_digital']['active'] or digital['quiet_clean_active_blocks']!=c['clean_digital']['quiet'] or digital['clean_energy']!=c['clean_digital']['energy']):raise ValueError('Frozen clean renderer mismatch')
                    rr[name].append({'index':i,'pair':i//4,'ratio_db':c['pair']['requested_ratio_db'],'target_sha256':c['target_sha256'],
                        'sources':[{'families':families(bank[c[k]['id']][0])} for k in ('primary','donor')],
                        'candidate_valid':good,'dx_valid_pcm':valid_pcm(dh),'renderer':digital,**acoustic})
                print({'case':i,'variants':len(variants)},flush=True)
            proc.stdin.close()
            if proc.wait(timeout=30):raise ValueError('Reference pipe failed')
    if renderer_identity(renderer)!=pin:raise ValueError('Renderer drift')
    result={'scope':'Actual target-informed ideal complex mask feasibility; no constrained/global optimization, network or inference/generalization qualification',
            'bound_plan_sha256':digest(planned.read_bytes()),'design':design,'decoded_training_source_receipts':receipts,
            'reference_file_pipe_byte_parity_streams':parity,'optimizer_updates':0,'dev_audio_accessed':0,'test_audio_accessed':0,
            'summary':{k:summarize_mixed(v) for k,v in rr.items()},'rows':rr,'prior_existing_bounded_summary':old['summary']}
    with a.output.open('xb') as o:o.write(canonical(result))


if __name__=='__main__':main()
