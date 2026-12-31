"""Training-only diagnostic of affine hidden-width bottleneck in target
preactivations. Not a global WOLA/renderer capacity bound. Tanh/logit clipping,
shared observed columns, and column weights are explicit; correlated gains
from one source pair are not independent observations.
"""
import argparse,json,hashlib
from pathlib import Path
import torch
from torch.nn import functional as F
from causal_separator import FRAME,HOP,PREFIX,_analyse,_window
from train_preliminary import load_bank,tensors,CONTEXT,SCORE
from preliminary_tactile_active_pairs import fixed_fx_pair
from preliminary_complex_n1 import BOX


def rank_diagnostic(values,mix,fx,observed,saturated,transform):
    shape=values.shape;values=values.reshape(-1,shape[-1]);mix=mix.reshape_as(values);fx=fx.reshape_as(values)
    valid=observed.reshape_as(values);sat=saturated.reshape_as(values)
    common=valid.all(0);interior=(valid&~sat).all(0)
    out={'frames':values.shape[0],'target_columns':values.shape[1],'tiny_or_invalid_bin_fraction':float((~valid).float().mean()),
        'saturated_fraction_of_observed':float((sat&valid).sum()/valid.sum().clamp_min(1)),
        'shared_observed_columns':int(common.sum()),'shared_unsaturated_observed_columns':int(interior.sum())}
    for key,cols in [('shared_clipped',common),('shared_unsaturated',interior)]:
        if not bool(cols.any()):out[key]='No shared columns';continue
        z=transform(values[:,cols]);z=z-z.mean(0)
        # Column-constant weights preserve affine rank; separately normalize
        # average mixture and physical powers, no framewise imputation.
        mw=mix[:,cols].mean(0);fw=fx[:,cols].mean(0)
        w=.5*mw/mw.sum().clamp_min(1e-12)+.5*fw/fw.sum().clamp_min(1e-12)
        vals={}
        for kind,m in [('unweighted',z),('mix_and_physical_column_weighted',z*torch.sqrt(w)[None])]:
            sig=torch.linalg.svdvals(m);e=sig.square();total=float(e.sum())
            vals[kind]={'residual_energy_fraction':{str(k):float(e[k:].sum())/max(total,1e-30) for k in (8,16,32,64)},
                'relative_rank_1e-5':int((sig>sig[0]*1e-5).sum()) if len(sig) else 0}
        out[key]=vals
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','manifest','overfit-receipt','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    torch.set_num_threads(1)
    raw=a.manifest.read_bytes();receipt_raw=a.overfit_receipt.read_bytes();receipt=json.loads(receipt_raw)
    bank,_=load_bank(a.root,raw,decode_splits=('train',))
    examples=[]
    for row in receipt['selection']:
        if 'sources' not in row:continue
        ex,error=fixed_fx_pair(bank,row['index'],row['snr'],split='train')
        if error or ex[2]!=row['sources']:raise ValueError('Fixed train pair changed')
        examples.append(ex)
    x,y=tensors(examples)
    def spec(v):
        tail=(-v.shape[-1])%HOP+PREFIX
        return _analyse(F.pad(v,(PREFIX,tail)).unfold(-1,FRAME,HOP).transpose(1,2),_window(v))
    X=spec(x);FX=spec(y[:,2]);power=X.abs().square();fp=FX.abs().square()
    r=FX*X.conj()/power.clamp_min(1e-20);base=r.real.clamp(0,1);delta=-(r-base)
    center=torch.arange(X.shape[1])*HOP-PREFIX+FRAME//2;keep=(center>=CONTEXT)&(center<CONTEXT+SCORE)
    valid=power>1e-10
    def combine(a,b):return torch.cat((a.flatten(2),b[...,1:-1].flatten(2)),dim=2)[:,keep]
    dx=(1-base).flatten(2)[:,keep];mp=power.flatten(2)[:,keep];fpb=fp.flatten(2)[:,keep];vb=valid.flatten(2)[:,keep]
    corr=combine(delta.real,delta.imag);m=combine(power,power);f=combine(fp,fp);v=combine(valid,valid)
    report={'scope':__doc__,'overfit_receipt_sha256':hashlib.sha256(receipt_raw).hexdigest(),
        'base_dx_target':rank_diagnostic(dx,mp,fpb,vb,(dx<=1e-4)|(dx>=1-1e-4),lambda z:torch.logit(z.clamp(1e-4,1-1e-4))),
        'complex_correction_target':rank_diagnostic(corr,m,f,v,corr.abs()>=BOX*.999,lambda z:torch.atanh((z/BOX).clamp(-.999,.999)))}
    a.output.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps(report,allow_nan=False))
if __name__=='__main__':main()
