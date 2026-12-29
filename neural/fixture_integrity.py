"""Research fixture integrity helpers independent of model and renderer."""
import numpy as np


def snr_db(physical, nuisance):
    """Measured relative RMS (equal shape) in dB; undefined for silence.

    Signed PCM is cast before squaring. Calling code chooses exact scored
    center or complete context explicitly; these are not interchangeable.
    """
    p=np.asarray(physical,dtype=np.float64); n=np.asarray(nuisance,dtype=np.float64)
    if p.shape!=n.shape or not p.size or not np.isfinite(p).all() or not np.isfinite(n).all():
        raise ValueError('invalid paired source arrays')
    a=float(np.linalg.norm(p)); b=float(np.linalg.norm(n))
    return float(20*np.log10(a/b)) if a>0 and b>0 else None


def eligible_groups(groups, used=(), wide=None):
    """Select only unused uploader/source families with eligible bandwidth.

    Historical panels sampled indices modulo a varying tier pool; this can
    repeat the same source family without warning. New reserved panels can
    request uniqueness explicitly without altering frozen earlier fixtures.
    """
    return {g:[r for r in rows if wide is None or (r['bandwidth_hz']>8000)==wide]
            for g,rows in groups.items() if g not in used and any(wide is None or (r['bandwidth_hz']>8000)==wide for r in rows)}


def feasible_tiers(by, roles, used):
    return [wide for wide in (False,True) if all(eligible_groups(by[role],used.get(role,()),wide) for role in roles)]
