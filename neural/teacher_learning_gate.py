"""Exploratory offline teacher learnability metrics. Original strict production
metrics remain intact. Define the relaxed diagnostic before transfer evaluation.
A relaxed event requires meaningful paired contrast, timing, shape and bounded
off-event output, so merely increasing vibration cannot qualify.
"""
import argparse,json
from pathlib import Path
from local_guard import atomic,read
import numpy as np

def summarize(r):
    def stats(rows):
        if not rows:return dict(n=0,strict=0,relaxed=0,coarse_event=0,attenuation_db=None)
        def relaxed(x):
            return (.5<=x['amp']<=1.5 and x['cosine']>=.65 and x['lag_ms'] is not None and abs(x['lag_ms'])<=20 and x['off_ratio']<=1)
        def coarse(x):
            return (.25<=x['amp']<=2 and x['cosine']>=.5 and x['lag_ms'] is not None and abs(x['lag_ms'])<=30 and x['off_ratio']<=1)
        return dict(n=len(rows),strict=sum(x['kept'] for x in rows),relaxed=sum(relaxed(x) for x in rows),coarse_event=sum(coarse(x) for x in rows),
            attenuation_db=float(10*np.log10(max(1e-18,sum(x['baseline_background_energy'] for x in rows))/max(1e-18,sum(x['background_energy'] for x in rows)))),
            median_amp=float(np.median([x['amp'] for x in rows])))
    a=r['rows']
    return {k:stats(v) for k,v in [('all',a),('normal',[x for x in a if x['level']==.5]),('quiet',[x for x in a if x['level']==.1])]}

def compare(old,new):
    if old['cases']!=new['cases']:raise ValueError('incomparable case identity')
    a,b=map(summarize,(old,new))
    if any(a[k]['n']!=b[k]['n'] for k in a):raise ValueError('measurability changed')
    all_old=a['all'];all_new=b['all'];quiet=b['quiet'];n=all_new['n']
    # An illustrative early gate, not production qualification. Needs
    # relative improvement and substantial quiet event retention.
    credible=(n>0 and all_new['relaxed']>=all_old['relaxed']+max(2,.15*n)
              and quiet['n']>0 and quiet['relaxed']>=max(2,.3*quiet['n'])
              and all_new['attenuation_db']>=6)
    return dict(v2=a,candidate=b,credible_learnability=bool(credible),production_qualified=False)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('baseline',type=Path);p.add_argument('candidate',type=Path);p.add_argument('--report',type=Path);a=p.parse_args()
    r=compare(read(a.baseline),read(a.candidate));print(json.dumps(r,indent=2));a.report and atomic(a.report,r)
