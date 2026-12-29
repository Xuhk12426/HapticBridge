"""Check committed derived measurements without access to recordings or weights."""
import csv
from pathlib import Path

from evaluate import gates, summarize
from local_guard import read
from replay_report import report


def check(folder):
    for prefix in ('','probes/','probes/estimated-','probes/hop-'):
        rows = read(folder/(prefix+'rows.json'))
        if summarize(rows)!=read(folder/(prefix+'summary.json')):
            raise ValueError('summary differs from raw rows '+prefix)
    summary,bench = read(folder/'summary.json'),read(folder/'benchmark.json')
    failures = [name+'.'+error for name in ('neural','combined')
                for error in gates(summary[name],bench[name])]
    if not failures or failures!=read(folder/'failures.json'):
        raise ValueError('unexpected gate disposition')
    if report(folder)!=read(folder/'cluster.json'):
        raise ValueError('quiet count mismatch')
    with (folder/'providers.csv').open(newline='') as stream:
        rows = list(csv.DictReader(stream))
    identities = {(r['fixture'],r['provider']) for r in rows}
    encoders = {r['provider'] for r in rows}
    expected = {(f'scene-{name}-{i}',encoder) for name in summary
                for i in range(15) for encoder in encoders}
    if len(encoders)!=14 or len(rows)!=1470 or identities!=expected:
        raise ValueError('incomplete provider replay')
    model = read(folder/'identity.json')['model']
    if not (model==read(folder/'reexport.json')['export']['fp32']['sha256']
            ==read(folder/'probes/estimated-identity.json')['model']):
        raise ValueError('model mismatch')
    print('Replay evidence consistent. Candidate rejected.')


if __name__=='__main__':
    check(Path(__file__).parent/'evidence'/'replay')
