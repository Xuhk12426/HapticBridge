"""Independent count and source-cluster uncertainty check for frozen pilot rows."""
import json
from pathlib import Path
import numpy as np


def report(folder):
    def load(name):
        return json.loads((folder/name).read_text())
    fixture = load('fixture-validation-8-pilot.json')
    table = {}
    for path in ('rows.json','probes/rows.json','probes/hop-rows.json','probes/estimated-rows.json'):
        rows = load(path)
        table.update(cluster(fixture,rows))
    return table


def cluster(fixture,rows):
    segments = {s['start']:s for s in fixture['segments'] if s['label']=='quiet'}
    families = sorted({s['fx'] for s in segments.values() if 'excluded' not in s})
    draws = np.random.default_rng(237).integers(len(families),size=(10000,len(families)))
    table = {}
    for name in sorted({r['path'] for r in rows}):
        selected = [r for r in rows if r['path']==name and r['label']=='quiet']
        if len(selected)!=len(segments) or {r['start'] for r in selected}!=segments.keys():
            raise ValueError('missing or duplicate quiet clip')
        counts = np.zeros((len(families),3),dtype=int)
        for row in selected:
            seg = segments[row['start']]
            if row.get('excluded')!=seg.get('excluded'):
                raise ValueError('exclusion mismatch')
            if 'excluded' in seg:
                continue
            events = row['events']
            if [e['onset'] for e in events]!=seg['onsets']:
                raise ValueError('onset mismatch')
            for event in events:
                lag = event['lag_ms']
                if event['detected'] and (lag is None or abs(lag)>5):
                    raise ValueError('invalid detection')
                counts[families.index(seg['fx'])] += [1,event['detected'],lag is None]
        total,hits,missing = map(int,counts.sum(0))
        samples = counts[draws].sum(1)
        table[name] = dict(events=total,hits=hits,missed=total-hits,missing=missing,
            recall=hits/total,clips=len(selected),excluded=sum('excluded' in r for r in selected),
            sources=len(families),by_source=counts.tolist(),
            bootstrap_p025_p975=np.percentile(samples[:,1]/samples[:,0],[2.5,97.5]).tolist())
    return table


if __name__=='__main__':
    print(json.dumps(report(Path(__file__).parent/'evidence'/'replay'),indent=2,sort_keys=True))
