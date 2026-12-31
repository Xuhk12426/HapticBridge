"""Shared hidden-basis representability diagnostic on same fixed training
source pair levels. All-frame joint 1538 preactivation columns. Clipped target
inverse activations, approximate column-weighted rank factorization (not
training, global waveform bound, or actual inference). Decode approximate
rank16/32 through same WOLA and actual renderer before any width decision.
"""
import argparse,hashlib,json,math
from pathlib import Path
import numpy as np
import torch
from torch.nn import functional as F
from causal_separator import FRAME,FREQ,HOP,PREFIX,_analyse,_window
from train_preliminary import load_bank,tensors,CONTEXT,SCORE
from preliminary_tactile_active_pairs import fixed_fx_pair
from preliminary_complex_n1 import BOX
from preliminary_oracle_pairs import oracle,render,acoustic_metrics,digital_metrics


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','manifest','overfit-receipt','renderer-dll','renderer-profile','output'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dotnet',default='dotnet');p.add_argument('--rank-only',action='store_true');a=p.parse_args();torch.set_num_threads(1)
    raw=a.manifest.read_bytes();receipt_raw=a.overfit_receipt.read_bytes();receipt=json.loads(receipt_raw)
    bank,_=load_bank(a.root,raw,decode_splits=('train',))
    examples=[]
    for r in receipt['selection']:
        if 'sources' not in r:continue
        ex,error=fixed_fx_pair(bank,r['index'],r['snr'],split='train')
        if error or ex[2]!=r['sources']:raise ValueError('Fixed training crop changed')
        examples.append(ex)
    x,y=tensors(examples);length=x.shape[-1]
    def spec(v):
        tail=(-length)%HOP+PREFIX
        return _analyse(F.pad(v,(PREFIX,tail)).unfold(-1,FRAME,HOP).transpose(1,2),_window(v))
    X=spec(x);FX=spec(y[:,2]);power=X.abs().square();fp=FX.abs().square();valid=power>1e-10
    ratio=FX*X.conj()/power.clamp_min(1e-20);real=ratio.real.clamp(0,1);dx=1-real;delta=-(ratio-real)
    def joint(a,b,c):return torch.cat((a.flatten(2),b.flatten(2),c[...,1:-1].flatten(2)),dim=2)
    mm=joint(power,power,power);ff=joint(fp,fp,fp);vv=joint(valid,valid,valid)
    # Invalid/tiny bins set preactivation zero and excluded from weights.
    # Columns constant weighting approximates objective-relevant head rank,
    # not exact per-entry weighting.
    m=(mm*vv).reshape(-1,mm.shape[-1]).mean(0);f=(ff*vv).reshape(-1,ff.shape[-1]).mean(0)
    col=.5*m/m.sum().clamp_min(1e-20)+.5*f/f.sum().clamp_min(1e-20)
    weight=torch.sqrt(col.clamp_min(1e-14));batch,frames,cols=mm.shape
    def transform(eps):
        base=torch.logit(dx.clamp(eps,1-eps))
        re=torch.atanh((delta.real/BOX).clamp(-1+eps,1-eps))
        im=torch.atanh((delta.imag/BOX).clamp(-1+eps,1-eps))
        z=joint(base,re,im)
        return torch.where(vv,z,torch.zeros_like(z)).reshape(-1,cols)
    sensitivity={};predictions={};verified_reconstructed_rank={}
    def synth(z):
        zz=z.reshape(batch,frames,cols);n=2*FREQ
        mask=zz[...,:n].reshape(batch,frames,2,FREQ).sigmoid()
        re=zz[...,n:2*n].reshape(batch,frames,2,FREQ).tanh()*BOX
        im=F.pad(zz[...,2*n:].reshape(batch,frames,2,FREQ-2).tanh()*BOX,(1,1))
        fx=X-X*(mask+torch.complex(re,im))
        weighted=torch.fft.irfft(fx,n=FRAME,dim=-1)*_window(x)
        span=FRAME+HOP*(frames-1)
        numerator=F.fold(weighted.permute(0,2,3,1).reshape(batch,2*FRAME,frames),(1,span),(1,FRAME),stride=(1,HOP)).reshape(batch,2,span)
        den=F.fold(_window(x).square().reshape(1,FRAME,1).expand(1,FRAME,frames),(1,span),(1,FRAME),stride=(1,HOP)).reshape(span)
        return numerator[...,PREFIX:PREFIX+length]/den[PREFIX:PREFIX+length]
    for eps in (1e-3,1e-4):
        z=transform(eps);mean=z.mean(0);centered=z-mean
        sensitivity[str(eps)]={}
        for name,columns in [('unweighted',torch.ones_like(weight)),('column_weighted',weight)]:
            weighted=centered*columns;u,s,vh=torch.linalg.svd(weighted,full_matrices=False)
            energy=s.square();total=float(energy.sum())
            sensitivity[str(eps)][name]={str(k):float(energy[k:].sum())/max(total,1e-30) for k in (16,32,64)}
            if eps==1e-3 and name=='column_weighted':
                for k in (16,32):
                    zz=(u[:,:k]*s[:k])@vh[:k]/columns+mean
                    singular=torch.linalg.svdvals(zz-zz.mean(0))
                    verified_reconstructed_rank[str(k)]={'target_rank':k,'relative_1e-5_count':int((singular>singular[0]*1e-5).sum()),
                        'next_relative_singular':float(singular[k]/singular[0])}
                    predictions[f'joint_rank{k}']=synth(zz)
        if eps==1e-3:predictions['clipped_full_rank_target']=synth(z)
    _,cx=oracle(x,y[:,2]);predictions['bounded_complex_oracle']=cx
    def fractions(sat,energy):
        return {'count_fraction':float(sat.float().mean()),'mixture_energy_fraction':float((power*sat).sum()/power.sum().clamp_min(1e-12)),
            'physical_energy_fraction':float((fp*sat).sum()/fp.sum().clamp_min(1e-12))}
    support={'invalid_or_tiny':fractions(~valid,power),'base_saturated':fractions((dx<=1e-3)|(dx>=1-1e-3),power),
        'real_correction_saturated':fractions(delta.real.abs()>=BOX*.999,power),'imag_correction_saturated':fractions(delta.imag.abs()>=BOX*.999,power)}
    if a.rank_only:
        report={'scope':'repeat exact numerical rank check only; no renderer/model repeats','joint_frames':batch*frames,'joint_columns':cols,
            'verified_reconstructed_rank':verified_reconstructed_rank,'rank_residual_sensitivity':sensitivity}
        a.output.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps(report));return
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    rows=[]
    for i,ex in enumerate(examples):
        clean=render(ex[1][2],renderer,a.output.parent);active=clean.max(1)>=max(1.,float(clean.max())*.05)
        def ar(v):return np.sqrt(np.mean(v[...,CONTEXT:CONTEXT+SCORE].reshape(2,-1,240).astype(np.float64)**2,axis=(0,2)))
        f,d=ar(ex[1][2]),ar(ex[1][0]);quiet=active&(f>=10**(-70/20))&(d>=.001)&(f<=d*10**(-6/20))
        row={'snr':ex[2]['requested_snr'],'quiet_clean_active':int(quiet.sum()),'quiet_clean_energy':float(np.sum(clean[quiet]**2)),'candidates':{}}
        for k,pred in predictions.items():
            v=pred[i].numpy();r={'acoustic':acoustic_metrics(v,ex[1][2],ex[1][0])}
            try:r['digital']=digital_metrics(render(v,renderer,a.output.parent),clean,quiet)
            except ValueError as exc:r['digital']={'unavailable':str(exc)}
            row['candidates'][k]=r
        rows.append(row)
    report={'scope':__doc__,'overfit_receipt_sha256':hashlib.sha256(receipt_raw).hexdigest(),
        'joint_frames':batch*frames,'joint_columns':cols,'verified_reconstructed_rank':verified_reconstructed_rank,'support':support,'rank_residual_sensitivity':sensitivity,'actual_train_renderer_rows':rows}
    a.output.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps(report,allow_nan=False))
if __name__=='__main__':main()
