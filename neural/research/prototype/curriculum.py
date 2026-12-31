"""Development-only gates. The representative launcher owns all DnR advancement."""
import math
from statistics import mean

ORDER = ('isolated', 'pairs')


def decision(stage, development):
    """Acoustic diagnostic for prior probes. Cannot authorize advancement."""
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
    return dict(stage=stage, metrics=metrics, failed=failures, advance=None)


def _renderer(row):
    render = row.get('actual_renderer')
    if not isinstance(render, dict):
        raise ValueError('Missing actual renderer evidence')
    counts = [render.get(k) for k in ('scored_blocks', 'clean_threshold_active_blocks',
                                      'candidate_strict_retained_active_blocks')]
    if (any(type(v) is not int for v in counts)
            or counts[0] != 40 or not 0 <= counts[2] <= counts[1] <= counts[0]):
        raise ValueError('Invalid 200 ms renderer counts')
    for field in ('clean_energy', 'baseline_energy', 'candidate_energy'):
        value = render.get(field)
        if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
            raise ValueError('Invalid renderer energy')
    if counts[1] and render['clean_energy'] == 0:
        raise ValueError('Silent reference cannot have active blocks')
    if counts[2] and render['candidate_energy'] == 0:
        raise ValueError('Silent candidate cannot retain active blocks')
    return render


def stage_decision(stage, development):
    """Require acoustic and digital tactile evidence at every boundary.

    Reapply the isolation criteria at pairs. Each pair class must preserve
    clean 5 ms blocks, since an aggregate can hide failure on one nuisance.
    Use the acoustic screen's same retention fractions and nuisance RMS cap
    for the separate renderer screen. These are preliminary thresholds only.
    """
    verdict = decision(stage, development)
    metrics, failures = verdict['metrics'], verdict['failed']

    def retention(label, group, minimum):
        eligible = sum(v['clean_threshold_active_blocks'] for v in group)
        kept = sum(v['candidate_strict_retained_active_blocks'] for v in group)
        metrics[label] = kept / eligible if eligible else None
        if not eligible or metrics[label] < minimum:
            failures.append(label)

    for name in ORDER[:ORDER.index(stage)+1]:
        groups = ({('dx',): [], ('mx',): [], ('fx',): []} if name == 'isolated'
                  else {('dx', 'fx'): [], ('mx', 'fx'): []})
        for row in development[name]['rows']:
            key = tuple(row['active'])
            if key not in groups:
                raise ValueError('Wrong development pattern for stage')
            groups[key].append(_renderer(row))
        if any(not group for group in groups.values()):
            raise ValueError('Incomplete renderer panel')
        if name == 'pairs':
            for (role, _), group in groups.items():
                retention('pairs/'+role+'_tactile_retention', group, .5)
            continue
        retention('isolated/tactile_retention', groups['fx',], .7)
        for role in ('dx', 'mx'):
            group = groups[role,]
            if any(v['clean_energy'] != 0 for v in group):
                raise ValueError('Nuisance-only clean reference must be silent')
            baseline = sum(v['baseline_energy'] for v in group)
            candidate = sum(v['candidate_energy'] for v in group)
            label = 'isolated/'+role+'_tactile_leak'
            metrics[label] = math.sqrt(candidate / baseline) if baseline else None
            if not baseline or metrics[label] > .2:
                failures.append(label)
            # Never let a loud raw response in one crop excuse a newly
            # introduced vibration where raw V2 was completely silent.
            silent = sum(v['candidate_energy'] for v in group if not v['baseline_energy'])
            metrics[label+'_silent_raw_energy'] = silent
            if silent:
                failures.append(label+'_silent_raw_energy')
    if stage == 'isolated' and not failures:
        verdict['advance'] = 'pairs'
    return verdict


def current(history, interval):
    """Replay complete stage decisions, including rejected terminal checks."""
    if type(interval) is not int or interval < 1:
        raise ValueError('Invalid evaluation interval')
    stage = 'isolated'
    for step, row in enumerate(history, 1):
        if stage is None or row['step'] != step or row['stage'] != stage:
            raise ValueError('Invalid progression')
        if step % interval:
            if 'decision' in row or 'development' in row:
                raise ValueError('Unexpected progression between gates')
            continue
        verdict = stage_decision(stage, row['development'])
        if verdict != row['decision']:
            raise ValueError('Development verdict mismatch')
        stage = verdict['advance']
    return stage
