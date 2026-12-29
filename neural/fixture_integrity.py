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


def panel_sources(meta):
    """Identities across all roles, not merely the same role in two panels.
    Native captures are grouped by game, in addition to capture digests.
    Source hashes alone cannot prove uploader/book/game independence.
    """
    groups=set(); hashes=set()
    for row in meta['cases']:
        if row.get('game'):
            if not row.get('capture'):
                raise ValueError('native panel lacks capture identity')
            groups.add('game:'+row['game']); hashes.add(row['capture'])
        else:
            for role in ('effect','speech','music'):
                h=row.get(role); group=row.get(role+'_group')
                if h:
                    if not group:raise ValueError('panel lacks source family: '+role)
                    hashes.add(h); groups.add(group)
            if not row.get('effect'):
                raise ValueError('panel lacks physical source identity')
    if not groups or not hashes:raise ValueError('empty panel source identity')
    return dict(groups=sorted(groups),hashes=sorted(hashes))


def require_disjoint_sources(a,b):
    for k in ('groups','hashes'):
        overlap=set(a[k])&set(b[k])
        if overlap:raise ValueError('source-family leakage: '+k+' '+str(sorted(overlap)[:3]))

def cross_role_assignment(by,roles,used,wide,rng=None):
    """One distinct family per role, excluding all earlier pair families.
    Scarce-role-first backtracking avoids a physical selection consuming
    the only available dialogue uploader. No IDs are inference features.
    """
    pools={role:eligible_groups(by[role],used,wide) for role in roles}
    order=sorted(roles,key=lambda role:(len(pools[role]),role))
    def visit(i,selected):
        if i==len(order):return selected
        role=order[i];keys=sorted(pools[role])
        if rng is not None:keys=list(rng.permutation(keys))
        for group in keys:
            if group in selected.values():continue
            found=visit(i+1,dict(selected,**{role:group}))
            if found is not None:return found
        return None
    return visit(0,{})


def zero_shift(x,offset):
    """Finite clip translation. Do not circularly wrap tail audio into the
    opposite boundary when centering an active short recording."""
    a=np.asarray(x);out=np.zeros_like(a)
    if offset>=len(a) or offset<=-len(a):return out
    if offset>=0:out[offset:]=a[:len(a)-offset]
    else:out[:offset]=a[-offset:]
    return out


def fade_discontinuous_splice(x,maximum=48,ratio=5.):
    """Research-mixture boundary correction, not a DSP preprocessor.
    A finite cropped recording inserted into silence can contain an artificial
    step independent of its real physical event. For a detected edge jump,
    use at most 1ms at 48k of raised-cosine taper. Interior samples stay exact.
    The same operation applies to physical and nuisance sources.
    """
    a=np.asarray(x)
    if a.ndim!=1 or not np.issubdtype(a.dtype,np.floating) or not np.isfinite(a).all() or maximum<1 or ratio<=0:
        raise ValueError('invalid splice audio or policy')
    out=a.copy();n=min(maximum,len(a)//4)
    if n<2:return out,(False,False)
    ramp=(.5-.5*np.cos(np.linspace(0,np.pi,n))).astype(a.dtype)
    applied=[]
    for v in (out,out[::-1]):
        local=v[:min(len(v),max(128,2*n))]
        rms=float(np.sqrt(np.mean(np.square(np.diff(local),dtype=np.float64)))) if len(local)>1 else 0
        flag=bool(abs(float(v[0]))>max(1e-8,ratio*rms))
        if flag:v[:n]*=ramp
        applied.append(flag)
    return out,tuple(applied)
