"""Last bounded PMA joint static/current-hop attenuation oracle; no training.

48 preregistered global policies, at most 96 candidate actual renderer runs
across both fixed voltage references. No per-event target used by the policy,
no future frames, no replay of equivalent static or byte-identical evidence.
"""
import argparse,itertools,json,tempfile,hashlib
from pathlib import Path
import numpy as np
import n3_pma_renderer_reachability as previous
from n3_pma_renderer_reachability import event_plan,measure,guard,gain_evidence,GRID,MARGIN
from n3_pma_synchronized_preflight import series,resample,time_probe,SENSITIVITY,REFERENCES,HOP,sha
from train_n3_measured_texture import cli_identity,bridge,canonical
PRE='994688f4c8673ca157f28d981d70a41862744cf01e7d665a99a4bdf3e61c87e8'
GROUPS={'low':(0,),'body':(1,),'actual_detail':tuple(range(10,18))}
NAMES=tuple(GROUPS)
def apply(e,factors,gate):
    out=e.copy();b=out[:,:126].reshape(-1,18,7)
    for k,g in zip(NAMES,factors,strict=True):
        if g==1:continue
        for i in GROUPS[k]:
            b[gate,i,:4]*=g;b[gate,i,6]*=g
    return out
def policies():
    r=[]
    for f in itertools.product((1.,.95,.9),repeat=3):
        if sum(g!=1. for g in f)>=2:r.append({'mode':'static','factors':list(f)})
    for bits in itertools.product((False,True),repeat=3):
        if not any(bits):continue
        for g in GRID:
            for mode in ('impact_flux','other_flux'):
                r.append({'mode':mode,'factors':[g if x else 1. for x in bits]})
    if len(r)!=48:raise ValueError('Frozen search count')
    return r
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','preflight','prior','n3-dll','renderer-dll','profile','output'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dotnet',required=True);a=p.parse_args()
    if a.output.exists() or sha(a.prior.read_bytes())!=PRE:raise ValueError('Exact fresh output/prior receipt')
    prior=json.loads(a.prior.read_bytes());before=json.loads(a.preflight.read_bytes())
    if sha(a.preflight.read_bytes())!=prior['preflight_sha256'] or prior['selected'] is not None or prior['script_sha256']!=sha(Path(previous.__file__).read_bytes()):raise ValueError('Prior frozen result mismatch')
    v,_=series(a.source);all_active,raw,intervals=event_plan(v);train=intervals[:6];end=prior['train_prefix_end_hop']
    if train!=[tuple(x) for x in prior['train_intervals_hops']] or end>intervals[6][0]:raise ValueError('Frozen train prefix drift')
    v=v[:end*50];active=all_active[:end];acc=v[:,2];pin=cli_identity(a)
    if pin!=prior['renderer_identity'] or pin!=before['renderer_identity'] or time_probe()!=before['resample_timing_probe']:raise ValueError('Renderer/resampler identity')
    plan=policies();result={}
    plan_sha=sha(canonical(plan))
    with tempfile.TemporaryDirectory(dir=a.output.parent) as tmp:
        folder=Path(tmp)
        for ref in REFERENCES:
            x=resample(v[:,1]*SENSITIVITY/ref)
            if len(x)!=end*HOP or not np.isfinite(x).all() or x.max()>32767/32768 or x.min()<-1:raise ValueError('Invalid PCM')
            pcm=np.repeat(np.rint(x*32768).astype('<i2')[:,None],2,axis=1)
            ev=bridge(a,'--continuous-observe',pcm,folder)
            y=bridge(a,'reference',pcm,folder)
            if not np.array_equal(y,bridge(a,'--continuous-render',ev,folder)):raise ValueError('Identity mismatch')
            base=measure(y,acc,active,train)
            old=prior['results'][str(ref)]
            if canonical(base)!=canonical(old['baseline']):raise ValueError('Actual prior baseline not reproduced')
            # Gate is only current-hop original broad flux proxy for impact,
            # not a fabricated source classifier or acceleration label.
            broad_flux=ev[:,:28].reshape(-1,4,7)[:,:,6].max(1)
            impact=broad_flux>.012;allh=np.ones(len(ev),dtype=bool)
            # Dedup against original known outcome settings by exact evidence hash.
            cache={}
            cache[sha(ev.tobytes())]=('identity',base)
            oldgroups={'uniform':tuple(range(18)),'low':(0,),'body':(1,),'presence':(2,),'air':(3,),'actual_detail':tuple(range(10,18))}
            if canonical(oldgroups)!=canonical(prior['groups']):raise ValueError('Previous group mapping drift')
            for z in old['trials']:
                q=gain_evidence(ev,oldgroups[z['group']],z['gain'])
                cache.setdefault(sha(q.tobytes()),('prior:'+z['group']+':'+str(z['gain']),z['metrics']))
            rows=[];rendered=0
            for i,z in enumerate(plan):
                gate=allh if z['mode']=='static' else impact if z['mode']=='impact_flux' else ~impact
                q=apply(ev,z['factors'],gate);key=sha(q.tobytes())
                reused=None
                if key in cache:reused,val=cache[key]
                else:
                    out=bridge(a,'--continuous-render',q,folder)
                    val=measure(out,acc,active,train);rendered+=1;cache[key]=(f'joint:{i}',val)
                reasons,changes=guard(base,val,train)
                rows.append({'index':i,**z,'gated_hops':int(gate.sum()),'projected_sha256':key,'reused':reused,'metrics':val,'changes':changes,
                    'macro_improvement':float(np.mean(changes)),'reject':reasons})
            result[str(ref)]={'baseline':base,'impact_flux_hops':int(impact.sum()),'total_prefix_hops':len(impact),'rendered_candidates':rendered,'trials':rows}
    qualified=[]
    for l,r in zip(result['1.0']['trials'],result['10.0']['trials'],strict=True):
        if l['index']!=r['index']:raise ValueError('Policy order')
        if not l['reject'] and not r['reject']:qualified.append({'index':l['index'],'mode':l['mode'],'factors':l['factors'],'min_macro_gain':min(l['macro_improvement'],r['macro_improvement'])})
    selected=sorted(qualified,key=lambda z:(-z['min_macro_gain'],z['index']))[0] if qualified else None
    out={'scope':'distinct joint static and causal original current-hop flux attenuation; same six-event prefix, no training or reserved scoring',
      'prior_sha256':PRE,'source_sha256':sha(a.source.read_bytes()),'plan_sha256':plan_sha,'source_script_sha256':sha(Path(__file__).read_bytes()),'policy_count':48,
      'policies':plan,'groups':GROUPS,'impact_flux_threshold':.012,'margin':MARGIN,'results':result,'selected':selected,'optimizer_updates':0,'reserved_renderer_evaluations':0,
      'renderer_identity':pin,'train_prefix_end_hop':end}
    if cli_identity(a)!=pin:raise ValueError('Renderer drift')
    with a.output.open('xb') as f:f.write(canonical(out))
if __name__=='__main__':main()
