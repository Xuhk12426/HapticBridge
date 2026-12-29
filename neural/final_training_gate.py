"""Fail-closed learnability decision for the latest bounded source-conditioned
candidate. This gate does not qualify a production model or start training.
The development panel cannot become the locked production evaluation.
"""
import argparse,json,math
from pathlib import Path
from local_guard import digest,read,atomic

def evaluate(candidate,prior_normal,prior_quiet,independent,prior_mixed,checkpoint):
    reports=[candidate,independent]
    h=digest(checkpoint)
    if any(r.get('checkpoint')!=h for r in reports):raise ValueError('candidate checkpoint mismatch')
    if independent['cases']!=prior_mixed['cases']:raise ValueError('independent mixed cases changed')
    isolated={}
    for name,old in [('normal',prior_normal),('quiet',prior_quiet)]:
        q=candidate[name]
        if q['inputs']!=old['inputs']:raise ValueError('isolated case identity changed')
        if [r['sha'] for r in q['meta']]!=old['ids']:raise ValueError('isolated recording identity changed')
        a=old['reports']['hard']['summary']['physical']
        b=q['reports']['direct']['summary']['physical']
        if a['n']!=b['n'] or a['excluded']!=b['excluded']:raise ValueError('physical measurability changed')
        prev=a['kept']/a['n'];new=b['kept']/b['n']
        isolated[name]=dict(previous=prev,current=new,retention_ok=new>=max(.90,prev-.05))
    suppression={}
    for k in ('dialogue','music'):
        prev=prior_normal['reports']['hard']['summary'][k]['attenuation_db']
        new=candidate['normal']['reports']['direct']['summary'][k]['attenuation_db']
        suppression[k]=dict(previous=prev,current=new,improvement_ok=new-prev>=3)
    # Numerical thresholds are illustrative engineering diagnostics; the
    # owner's instructions still require actual meaningful learning on both
    # speech/music and quiet mixed sources, not merely passing a proxy.
    def quiet(r):
        q=[x for k,x in r['summary'].items() if k.startswith('0.1/')]
        return sum(x['retained'] for x in q),sum(x['measurable'] for x in q)
    p,pn=quiet(prior_mixed);a,n=quiet(independent)
    if n!=pn or not n:raise ValueError('mixed measurability changed')
    common=independent['summary']['0.1/common']
    mixed=dict(prior_quiet=p,retained_quiet=a,measurable=n,common_quiet=common['retained'],
               demonstrated=(a>p and a/n>=.30 and common['retained']>0))
    credible=all(x['retention_ok'] for x in isolated.values()) and all(x['improvement_ok'] for x in suppression.values()) and mixed['demonstrated']
    return dict(checkpoint=h,isolated=isolated,suppression=suppression,mixed=mixed,
                credible_learnability=credible,production_qualified=False,production_started=False)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('candidate','prior_normal','prior_quiet','independent','prior_mixed','checkpoint','report'):p.add_argument(n,type=Path)
    a=p.parse_args();r=evaluate(*(read(x) for x in (a.candidate,a.prior_normal,a.prior_quiet,a.independent,a.prior_mixed)),a.checkpoint)
    atomic(a.report,r);print(json.dumps(r,indent=2))
