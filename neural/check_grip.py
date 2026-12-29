"""Recompute summaries from derived pilot data, optionally bind to retained PCM and ONNX."""
import argparse
from pathlib import Path

from evaluate import envelope, metrics, quality_gates, summarize
from grip import EVIDENCE, LAB
from grip_providers import VARIANTS, fixture, pairs, summarize_packets
from local_guard import digest, read
from replay_report import cluster


def check(root=None):
    experiment = read(EVIDENCE/'experiment.json')
    if (experiment['qualified'] is not False or experiment['max_error']>1e-5 or
            experiment['identity']['manifest']!=read(EVIDENCE.parent/'replay/reproduction.json')['manifest']):
        raise ValueError('invalid export record')
    if root and digest(root/'grip/experiment.onnx')!=experiment['sha256']:
        raise ValueError('wrong experiment')
    if (fixture('same')['segments']!=fixture('matched')['segments'] or
            fixture('same')['reference']!=fixture('matched')['reference'] or
            fixture('same')['pcm'][1]!=fixture('matched')['pcm'][1]):
        raise ValueError('unmatched controls')
    for name in VARIANTS:
        d = EVIDENCE/name
        data = fixture(name)
        if data['split']!='validation' or data['profile']!=digest(LAB/'static.json'):
            raise ValueError('invalid fixture')
        keys = ('source','side','fx','voice','level')
        if any(a[k]!=b[k] for a,b in zip(pairs('original'),pairs(name)) for k in keys):
            raise ValueError('wrong pairs')
        n = read(d/'timing.json')['n']
        if n!=(22500 if name=='original' else 8400):
            raise ValueError('incomplete inference')
        if root:
            work = root/'grip'/name
            src = root/'balanced/gru/render' if name=='original' else work
            if (data['pcm']!=[digest(src/(k+'-input.pcm')) for k in ('mixed','clean')] or
                    digest(src/'v2.raw')!=read(EVIDENCE/'pins.json')[name] or
                    digest(src/'clean.raw')!=data['reference']):
                raise ValueError('source mismatch')
            env = {key:envelope(src/(key+'.raw'),n) for key in ('clean','v2')}
            if name!='original' and summarize(metrics(env,data['segments']))!=read(d/'controls.json'):
                raise ValueError('control changed')
        for kind in ('oracle','learned'):
            record = read(d/(kind+'-result.json'))
            rows = read(d/(kind+'-rows.json'))
            if [(r['label'],r['start']) for r in rows]!=[(s['label'],s['start']) for s in data['segments']]:
                raise ValueError('missing or incorrect segment')
            if root:
                path = work/(kind+'.raw')
                if (digest(path)!=record['output'] or
                        digest(work/(kind+'.pcm'))!=record['filtered']):
                    raise ValueError('wrong output')
                actual = metrics(dict(env,**{kind:envelope(path,n)}),data['segments'])
                if [r for r in actual if r['path']==kind]!=rows:
                    raise ValueError('changed rows')
            summary = summarize(rows)[kind]
            if (record['inputs']!=data['pcm'] or summary!=read(d/(kind+'-summary.json')) or
                    not record['failures'] or quality_gates(summary)!=record['failures']):
                raise ValueError('wrong summary or disposition')
            results = cluster(data,rows)[kind]
            if results!=read(d/(kind+'-cluster.json')):
                raise ValueError('cluster mismatch')
    report = summarize_packets((EVIDENCE/'providers.csv').read_text())
    if report!=read(EVIDENCE/'providers.json'):
        raise ValueError('packet summary mismatch')
    print('Grip results consistent. Experiment rejected.')


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--root',type=Path)
    check(p.parse_args().root)
