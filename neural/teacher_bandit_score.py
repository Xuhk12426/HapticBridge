"""Evaluate a private BandIt v2 SFX estimate using the unchanged production observer, guard, renderer and independent scorer."""
import argparse
from pathlib import Path
import time
import numpy as np
from final_mixture_eval import assess
from local_guard import read,atomic,digest
from semantic_render import PROFILE,DLL,run
from evaluate import envelope


def stats(rows):
    if not rows:
        return dict(n=0)
    attenuation = lambda a,b:float(10*np.log10(max(1e-18,a)/max(1e-18,b)))
    lags = [r['lag_ms'] for r in rows if r['lag_ms'] is not None]
    return dict(n=len(rows),retained=sum(r['kept'] for r in rows),
        amplitude_within_ten_percent=sum(.9<=r['amp']<=1.1 for r in rows),
        aligned=sum(abs(x)<=5 for x in lags),missing=len(rows)-len(lags),
        cosine_pass=sum(r['cosine']>=.8 for r in rows),off_pass=sum(r['off_ratio']<=.5 for r in rows),
        amplitude_p05_p50_p95=np.percentile([r['amp'] for r in rows],[5,50,95]).tolist(),
        lag_ms_p05_p50_p95=np.percentile(lags,[5,50,95]).tolist() if lags else None,
        attenuation_db=attenuation(sum(r['baseline_background_energy'] for r in rows),
                                   sum(r['background_energy'] for r in rows)),
        worst_attenuation_db=min(attenuation(r['baseline_background_energy'],r['background_energy']) for r in rows))


def main(panel,out,subset):
    timing = read(out/'inference.json')
    if timing['inputs']!=digest(panel/'mixed.pcm') or timing['sfx']!=digest(out/'sfx.pcm'):
        raise ValueError('input mismatch')
    obs = panel/'observed.ev'
    if digest(obs)!='5f7e6f6cb021de42a482d71bcfb9f863549e3f005263ec4100ee74cbdf8a3c74':
        raise ValueError('frozen observer mismatch')
    ev,raw = out/'bandit.ev',out/'bandit.raw'
    started = time.monotonic()
    run('semantic-observe',out/'sfx.pcm',ev,PROFILE)
    mid = time.monotonic()
    run('semantic-render',ev,obs,raw,PROFILE)
    done = time.monotonic()
    report = assess(panel,raw)
    report.update(teacher='BandIt v2 multi',inference=timing,profile=digest(PROFILE),
        neural_lab=digest(DLL),core=digest(DLL.parent/'HapticBridge.Core.dll'),
        scorer=digest(Path(__file__)),observation_seconds=mid-started,render_seconds=done-mid,
        mixture_observed=digest(obs),prediction=digest(ev))
    cases = read(panel/'cases.json')['cases']
    panels = {'all':list(range(len(cases)))}
    if subset:
        sel = read(subset/'cases.json')
        if sel['parent']!=report['cases'] or [cases[i] for i in sel['selected_ids']]!=sel['cases']:
            raise ValueError('wrong subset')
        panels['teacher_subset'] = sel['selected_ids']
    index = lambda c:(c['effect'],c['level'],c['band'])
    ids = {index(c):i for i,c in enumerate(cases)}
    assert len(ids)==len(cases)
    report['comparison'] = {}
    for tag,ix in panels.items():
        scores = {}
        for source in ['bandit','oracle','v2','prior-semantic','paired-direct']:
            candidate = report if source=='bandit' else read(panel/(source+'.json'))
            if candidate['cases']!=report['cases']:
                raise ValueError('panel mismatch')
            rows = [r for r in candidate['rows'] if ids[index(r)] in ix]
            scores[source] = dict(all=stats(rows),quiet=stats([r for r in rows if r['level']==.1]),
                normal=stats([r for r in rows if r['level']==.5]),
                by_panel={name:stats([r for r in rows if str(r['level'])+'/'+r['band']==name])
                          for name in report['summary']})
        report['comparison'][tag] = scores
    print(report['summary'])
    print(report['comparison']['all']['bandit']['all'])
    atomic(out/'bandit.json',report)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('panel',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--subset',type=Path)
    main(**vars(p.parse_args()))

