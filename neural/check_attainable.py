"""Verify the derived rows, onset denominators and source-cluster counts."""

import numpy as np

from attainable import INDEX, LAB, METHODS, MODES, summary
from evaluate import summarize
from local_guard import digest, read


def audit():
    fixture = read(INDEX/'fixture.json')
    cases = fixture['cases']
    recordings = {s['sha256']:s for s in read(INDEX/'sources.json')}
    if (fixture['split']!='validation' or fixture['profile']!=digest(LAB/'static.json') or
            fixture['sources']!=digest(INDEX/'sources.json')):
        raise ValueError('identity mismatch')
    for i,c in enumerate(cases):
        if c['start']!=200*i or c['control']!=200*i+100:
            raise ValueError('control mismatch')
        for field,label in (('fx','effect'),('voice','dialogue')):
            r = recordings[c[field]]
            if r['split']!='validation' or r['label']!=label or not r['eligible'] or r['reasons']:
                raise ValueError('unexpected source')
    for name in ('original','matched','same'):
        reset = read(INDEX.parent/'grip'/name/'reset.json')
        if summarize(reset['rows'])!=reset['summary']:
            raise ValueError('reset summary mismatch')
    reports = read(INDEX/'summary.json')
    rows = read(INDEX/'rows.json')
    runs = read(INDEX/'render.json')
    conf = runs['confidence']['clip_confidence']
    if (len(conf)!=len(cases) or not all(0<=v<=1 for v in conf) or
            any(runs[k]['clipped'] for k in METHODS) or runs['v2']['pcm']!=fixture['pcm'][0]):
        raise ValueError('invalid render evidence')
    clusters = {}
    for mode in MODES:
        if summary(rows[mode])!=reports[mode]:
            raise ValueError('invalid report')
        ids = [i for i,s in enumerate(cases) if s['mode']==mode]
        valid = [i for i in ids if 'excluded' not in cases[i]]
        for key in ('clean',*METHODS):
            clips = [r for r in rows[mode] if r['path']==key and r['label']!='dialogue']
            controls = [r['source'] for r in rows[mode] if r['path']==key and r['label']=='dialogue']
            if [r['source'] for r in clips]!=ids or controls!=valid:
                raise ValueError('missing or repeated clip')
            counts = {}
            for r in clips:
                s = cases[r['source']]
                if s.get('excluded')!=r.get('excluded'):
                    raise ValueError('changed exclusion')
                if 'excluded' in s:
                    continue
                if s['ratio']<2 or s['onsets']!=[e['onset'] for e in r['events']]:
                    raise ValueError('reference mismatch')
                fx = counts.setdefault(s['fx'],[0,0])
                for e in r['events']:
                    if e['detected'] and (e['lag_ms'] is None or abs(e['lag_ms'])>5):
                        raise ValueError('inconsistent lag')
                    fx[0] += e['detected']
                    fx[1] += 1
            if counts and mode in ('same','opposite'):
                a = np.array(list(counts.values()))
                draws = np.random.default_rng(491).integers(len(a),size=(10000,len(a)))
                samples = a[draws].sum(1)
                clusters.setdefault(mode,{})[key] = dict(by_file=counts,
                    p025_p975=np.percentile(samples[:,0]/samples[:,1],[2.5,97.5]).tolist())
    return clusters


if __name__=='__main__':
    clusters = audit()
    if clusters!=read(INDEX/'clusters.json'):
        raise ValueError('source count mismatch')
    print('Reset and independent validation evidence consistent. No production qualification.')
