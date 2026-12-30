"""Reconstruct the offline failure summaries from the scored model outputs."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import statistics

import numpy as np
from local_guard import digest, read


def scalar_fit(folder, panel, report):
    def wave(path):
        return np.fromfile(path,'<i2').reshape(-1,38400*2).astype('float64')
    if (digest(panel/'mixed.pcm')!=read(panel/'cases.json')['mixed'] or
            digest(folder/'candidate.raw')!=report['evaluation']['output']):
        raise ValueError('renderer or mixture changed')
    y = wave(folder/'candidate.pcm')
    x = wave(panel/'mixed.pcm')
    estimate = np.sum(x*y,axis=1)/np.maximum(1e-8,np.sum(x*x,axis=1))
    error = np.linalg.norm(y-x*estimate[:,None],axis=1)/np.maximum(1e-8,np.linalg.norm(y,axis=1))
    valid = (np.linalg.norm(x,axis=1)>0)&(np.linalg.norm(y,axis=1)>0)
    obs = np.c_[estimate,error]
    typ = np.arange(len(x))%2
    record = {}
    for condition,subset in [('mixture',typ==0),('control',typ==1)]:
        a = obs[valid&subset]
        record[condition] = dict(nonzero=len(a),scalar_gain_median=float(np.median(a[:,0])) if len(a) else None,
                                 relative_residual_median=float(np.median(a[:,1])) if len(a) else None,
                                 gain_and_residual=obs[subset].tolist())
    return record


def aggregate(rows):
    out = {'n':len(rows)}
    if rows:
        for metric in rows[0]:
            values = [x[metric] for x in rows if x[metric] is not None]
            if values and metric not in ('index','quiet','dialogue'):
                out[metric] = statistics.median(values)
    return out


def summarize_report(report):
    traces = {name:aggregate([x for x in report['trace'] if fn(x)]) for name,fn in [
        ('quiet',lambda x:x['dialogue'] and x['quiet']),
        ('ordinary',lambda x:x['dialogue'] and not x['quiet']),
        ('isolated',lambda x:not x['dialogue'])]}
    failures = Counter()
    for row in report['evaluation']['rows']:
        if row['amp']<.9:failures['low']+=1
        if row['amp']>1.1:failures['high']+=1
        if row['cosine']<.8:failures['shape']+=1
        if row['lag_ms'] is None or abs(row['lag_ms'])>5:failures['onset']+=1
        if row['off_ratio']>.5:failures['leak']+=1
    comparison = report['comparison']
    return dict(summary=comparison['candidate'],gate=comparison['credible_learnability'],
                trace=traces,failures=failures)


def report_all(work,out):
    out.mkdir(parents=True,exist_ok=True)
    def save(name,b):
        (out/(name+'.gz')).write_bytes(gzip.compress(b,mtime=0))
    records, scalar = {}, {}
    for key in ('train','dev','reserved'):
        for suffix in ('v2','oracle','cases','render-identity'):
            f = work/key/(suffix+'.json')
            if f.exists():
                save(key+'-'+f.name,f.read_bytes())
    for path in sorted(work.glob('*-0*/report.json')):
        r = read(path)
        k = path.parent.name
        save(k+'.json',path.read_bytes())
        records[k] = summarize_report(r)
        scalar[k] = scalar_fit(path.parent,work/k.split('-')[-1],r)
    for tag,data in [('summary',records),('constant-fit',scalar)]:
        save(tag+'.json',json.dumps(data,sort_keys=True,allow_nan=False).encode())
    for path in (work/'selection.json',work/'available/clean-informed.json'):
        if path.exists():save(path.name,path.read_bytes())


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    report_all(args.work,args.out)
