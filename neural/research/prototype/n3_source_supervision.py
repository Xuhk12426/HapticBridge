"""Research-only N3 source-conditioned training loss.

The full and omit runs must each use the same causal model, identical initial
state, timeline and gains. Clean-source counterfactuals supervise training and
evaluation only. No identity or target is an inference input. This is PCM-level
loss, not additive per-source output of the nonlinear HapticBridge renderer.
"""
import torch

def source_time_loss(full, omitted, target_full, target_omitted, *, hop=240, floor=1e-8):
    """Equal-source retention and directional loss, plus aggregate fidelity.

    full: [B,2,T]; omitted: [B,S,2,T], aligned counterfactual predictions.
    Targets have matching shape and fixed physical scale. Source order is
    evaluator provenance, not an inference input. Nonempty reference windows
    determine directional support; silence is penalized by waveform residual.
    """
    if full.ndim!=3 or full.shape[1]!=2 or full.shape!=target_full.shape:
        raise ValueError("invalid full PCM")
    b,c,t=full.shape
    if omitted.ndim!=4 or omitted.shape[0]!=b or omitted.shape[2:]!=(c,t) or omitted.shape!=target_omitted.shape or omitted.shape[1]<1 or hop<=0 or t<hop or t%hop or floor<=0:
        raise ValueError("invalid aligned source PCM")
    if not all(torch.is_floating_point(x) and torch.isfinite(x).all() for x in (full,omitted,target_full,target_omitted)):
        raise ValueError("invalid numeric PCM")
    # Keep faint physical effects individually attributable, not averaged out
    # by a loud opposing effect. The floor avoids undefined exact silence.
    delta=full[:,None]-omitted
    target_delta=target_full[:,None]-target_omitted
    denom=target_delta.square().mean(dim=(-1,-2)).clamp_min(floor)
    source=((delta-target_delta).square().mean(dim=(-1,-2))/denom).mean()
    aggregate=((full-target_full).square().mean(dim=(-1,-2))/target_full.square().mean(dim=(-1,-2)).clamp_min(floor)).mean()
    # Time-local directional evidence is measured per source influence only,
    # rather than forcing output aggregate to preserve the *input* aggregate.
    d=delta.unflatten(-1,(-1,hop)).square().mean(-1)
    r=target_delta.unflatten(-1,(-1,hop)).square().mean(-1)
    total=r.sum(-2)
    supported=total>floor
    dp=(d[:,:,1]-d[:,:,0])/d.sum(-2).clamp_min(floor)
    rp=(r[:,:,1]-r[:,:,0])/total.clamp_min(floor)
    spatial=((dp-rp).square()*supported).sum()/supported.sum().clamp_min(1)
    return {"aggregate":aggregate,"per_source":source,"direction":spatial,
            "loss":aggregate+source+spatial}
