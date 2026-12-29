"""Necessary isolated-to-overlap curriculum gate. Never deploys a model."""
import argparse,json,math
from pathlib import Path
from semantic_train import group_gate
from local_guard import read

def check(assessment,normal,quiet):
    # Compare results belonging to the same immutable learned checkpoint and
    # corpus. Old reports without all role-frame metrics cannot pass.
    for key in ('manifest','step','checkpoint'):
        if not assessment.get(key) or len({assessment.get(key),normal.get(key),quiet.get(key)})!=1:
            raise ValueError('assessment/render mismatch: '+key)
    if normal.get('scale',1)!=1 or quiet.get('scale')!=.1:
        raise ValueError('incorrect quiet/normal evaluation panels')
    if normal.get('ids')!=quiet.get('ids') or normal.get('roles')!=quiet.get('roles'):
        raise ValueError('different evaluation corpus')
    semantic=group_gate(assessment['metrics'])
    def condition(summary):
        p=summary['physical'];d=summary['dialogue'];m=summary['music']
        ratio=p['kept']/p['n'] if p['n'] else 0
        return dict(physical_clip_retention=ratio,physical_measurable=p['n'],physical_excluded=p['excluded'],
            mean_amplitude=p['mean_retention'],dialogue_db=d['attenuation_db'],music_db=m['attenuation_db'])
    modes={}
    for mode in ('hard','soft'):
        n=condition(normal['reports'][mode]['summary']);q=condition(quiet['reports'][mode]['summary'])
        passed=all(math.isfinite(v) and v>=target for v,target in [
            (n['physical_clip_retention'],.9),(q['physical_clip_retention'],.9),
            (n['mean_amplitude'] or 0,.9),(q['mean_amplitude'] or 0,.9),
            (n['dialogue_db'] if n['dialogue_db'] is not None else -math.inf,15),
            (n['music_db'] if n['music_db'] is not None else -math.inf,15)])
        modes[mode]=dict(normal=n,quiet=q,isolated_render_gate=passed)
    # Necessary only: overlap-specific acceptance and independent evaluation
    # remain mandatory; this cannot authorize training or installation.
    return dict(semantic_gate=semantic,modes=modes,
                isolated_gate=semantic and any(m['isolated_render_gate'] for m in modes.values()),
                production_qualified=False)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('assessment',type=Path);p.add_argument('normal',type=Path);p.add_argument('quiet',type=Path)
    a=p.parse_args();print(json.dumps(check(read(a.assessment),read(a.normal),read(a.quiet)),allow_nan=False,indent=2))
