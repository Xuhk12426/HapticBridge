"""Freeze a disjoint development split from the supplemental training pool.
The acquired validation families remain a separate, untouched evaluation set.
No source samples are inspected or selected by renderer/model scores.
"""
import argparse,collections,hashlib,json
from pathlib import Path
from data import write_manifest
from local_guard import atomic,digest

def prepare(source,out):
    out.mkdir(exist_ok=False,parents=True)
    rows=[json.loads(l) for l in (source/'manifest.jsonl').open()]
    train=[r for r in rows if r['split']=='train' and r['eligible'] is True and not r.get('reasons')]
    held=[r for r in rows if r['split']=='validation' and r['eligible'] is True and not r.get('reasons')]
    if {r['group'] for r in train}&{r['group'] for r in held}:raise ValueError('original group leakage')
    chosen=set()
    for role in ('physical','dialogue'):
        for wide,count in ((False,3),(True,5)):
            groups={r['group'] for r in train if r['label']==role and (r['bandwidth_hz']>8000)==wide}
            candidates=sorted(groups-chosen,key=lambda g:hashlib.sha256(('hb-alignment-probe-20261229:'+g).encode()).hexdigest())
            if len(candidates)<count:raise ValueError('insufficient training-only independent groups')
            chosen.update(candidates[:count])
    a=[dict(r,split='validation' if r['group'] in chosen else 'train') for r in train]
    for name,recs in [('train-and-development',a),('reserved-evaluation',held)]:
        p=out/name;p.mkdir();write_manifest(p,recs)
    report=dict(source=digest(source/'manifest.jsonl'),development_groups=sorted(chosen),
                train_groups=len({r['group'] for r in a if r['split']=='train'}),
                development_groups_count=len(chosen),reserved_evaluation_groups=len({r['group'] for r in held}),
                probe='Research-only matched early/terminal activation scale comparison. Reserve evaluation until arm selection on development.')
    atomic(out/'split.json',report);print(report,flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('out',type=Path);a=p.parse_args();prepare(a.source,a.out)
