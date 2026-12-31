"""Development-only gates. The representative launcher owns all DnR advancement."""
import math
from statistics import mean

ORDER = ('isolated', 'pairs')


def decision(stage, development):
    failures = []
    metrics = {}
    for name in ORDER[:ORDER.index(stage)+1]:
        rows = development[name]['rows']
        fx = [r for r in rows if 'fx' in r['active']]
        bins = sum(r['physical']['count'] for r in fx)
        kept = sum(r['physical']['strict_retained_bins'] for r in fx)
        if not bins or not fx:
            raise ValueError('No active effect evidence')
        checks = {'retention': (kept/bins, .7 if name == 'isolated' else .5, True),
                  'wave_error': (mean(r['fx_relative_error'] for r in fx),
                                 .35 if name == 'isolated' else .6, False)}
        for role in ('dx', 'mx'):
            subset = [r for r in rows if role in r['active']]
            if not subset:
                raise ValueError('Missing nuisance class')
            if name == 'isolated':
                checks[role+'_leak'] = (mean(r['fx_output_rms']/r['mix_rms']
                                              for r in subset), .2, False)
            else:
                checks[role+'_pair_error'] = (mean(r['fx_relative_error']
                                                    for r in subset), .6, False)
        for key, (value, threshold, minimum) in checks.items():
            label = name + '/' + key
            metrics[label] = value
            if not math.isfinite(value) or (value < threshold if minimum else value > threshold):
                failures.append(label)
    return dict(stage=stage, metrics=metrics, failed=failures,
                advance=None if failures or stage=='pairs' else 'pairs')


def current(history, interval):
    stage = 'isolated'
    for row in history:
        if row['stage'] != stage:
            raise ValueError('Invalid progression')
        if row['step'] % interval == 0:
            verdict = decision(stage, row['development'])
            if verdict != row['decision']:
                raise ValueError('Development verdict mismatch')
            stage = verdict['advance']
    return stage
