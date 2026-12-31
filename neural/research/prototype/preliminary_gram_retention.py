"""Single train-only source-relative joint Gram retention/rejection loss.
Clean FX and DX are simultaneous basis vectors in each 20 ms stereo window;
joint solve avoids treating their correlation as physical gain or nuisance.
No output gain, new architecture, or differentiable renderer claim.
"""
import torch
from train_preliminary import CONTEXT,SCORE


def gram_retention(pred,target):
    # pred role2 is actual N1 residual on DX+FX training. Exact clean
    # sources already aligned, no privileged features enter inference.
    def windows(a):return a[...,CONTEXT:CONTEXT+SCORE].reshape(a.shape[0],2,-1,960).transpose(1,2).flatten(2)
    p=windows(pred[:,2]);f=windows(target[:,2]);d=windows(target[:,0])
    ff=f.square().mean(-1);dd=d.square().mean(-1);fd=(f*d).mean(-1)
    pf=(p*f).mean(-1);pd=(p*d).mean(-1)
    det=(ff*dd-fd.square()).clamp_min(0)
    condition=det/(ff*dd).clamp_min(1e-20)
    # Both sources measured within relevant clean physical/nuisance floors;
    # condition fraction >= .05 means |correlation| <= sqrt(.95). Invalid,
    # weak/absent or ill-conditioned windows fall back to existing loss.
    valid=(ff>=10**(-70/10))&(dd>=1e-6)&(condition>=.05)
    safe=torch.where(valid,det,torch.ones_like(det))
    alpha=torch.where(valid,(dd*pf-fd*pd)/safe,torch.ones_like(det))
    beta=torch.where(valid,(ff*pd-fd*pf)/safe,torch.zeros_like(det))
    unexplained=p-alpha[...,None]*f-beta[...,None]*d
    floor=torch.maximum(ff.sqrt(),.03*(ff+dd).sqrt()).clamp_min(1e-4)
    alpha_err=(alpha-1).abs()*ff.sqrt()/floor
    beta_err=beta.abs()*dd.sqrt()/floor
    orth=(unexplained.square().mean(-1)+1e-12).sqrt().sub(1e-6)/floor
    terms=(alpha_err+beta_err+orth)*valid
    # Normalize each actual paired example, not all loud windows together.
    # Unobserved clean support contributes no Gram term (prior waveform/phase
    # objective still applies). Equal α, β, residual target weights; no
    # enhancement beyond exact αFX=1.
    loss=(terms.sum(-1)/valid.sum(-1).clamp_min(1)).mean()
    stats={'valid_windows':int(valid.sum()),'total_windows':valid.numel(),
        'valid_per_example':valid.sum(-1).tolist(),
        'mean_alpha':float(alpha[valid].detach().mean()) if valid.any() else None,
        'mean_abs_beta':float(beta[valid].detach().abs().mean()) if valid.any() else None,
        'mean_alpha_error':float(alpha_err[valid].detach().mean()) if valid.any() else None,
        'mean_beta_relative_error':float(beta_err[valid].detach().mean()) if valid.any() else None,
        'mean_unexplained_relative_error':float(orth[valid].detach().mean()) if valid.any() else None,
        'min_valid_condition':float(condition[valid].min()) if valid.any() else None}
    return loss,stats
