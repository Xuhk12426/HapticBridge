"""Validate private pilot states against their public summaries, without training."""
import argparse
import json
import math
from pathlib import Path
from statistics import mean

import torch

from train_preliminary import sha, make_model, restore


def audit(path):
    report=json.loads(path.read_bytes())
    config=report['config']
    weights=path.with_suffix('.pt').read_bytes()
    if sha(weights)!=report['checkpoint']:
        raise ValueError('checkpoint mismatch')
    model=make_model(config['model'],config['hidden'])
    opt=torch.optim.Adam(model.parameters(),lr=config['lr'])
    cursor,history=restore(model,opt,weights,config)
    if cursor!=config['steps'] or cursor!=len(history):
        raise ValueError('wrong update count')
    if not all(int(opt.state[p]['step'])==cursor for p in model.parameters()):
        raise ValueError('Adam step count')
    for row in history:
        for key in ('grad','update'):
            if not all(map(math.isfinite,row[key].values())) or max(row[key].values())<=0:
                raise ValueError('invalid optimization')
    if report['loss']!=[history[0]['loss'],history[-1]['loss']]:
        raise ValueError('loss mismatch')
    trained=report['trained']
    metrics=report['gate']['metrics']
    expected=[trained['fx']['strict_retained_bins']/trained['fx']['eligible_bins'],
              trained['fx']['mean_relative_wave_error'],
              trained['dx']['mean_output_ratios'][2],trained['mx']['mean_output_ratios'][2]]
    for name,value in zip(('retention','wave_error','dx_leak','mx_leak'),expected):
        if not math.isclose(metrics['isolated/'+name],value,abs_tol=1e-7):
            raise ValueError('independent aggregate mismatch')
    rows=report['renderer']
    if [r['index'] for r in rows]!=[0,1,2,5,8,11]:
        raise ValueError('different renderer panel')
    if any(r['baseline_abs_error_sum']!=0 for r in rows[2:]):
        raise ValueError('isolated passthrough reference mismatch')
    return dict(model=config['model'],correct=sum(t['correct_dominant'] for t in trained.values()),
                strict=sum(r['candidate_strict_retained_active_blocks'] for r in rows),
                eligible=sum(r['clean_threshold_active_blocks'] for r in rows),
                mean_loss_by_20=[mean(r['loss'] for r in history[i:i+20])
                                 for i in range(0,cursor,20)])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('reports',nargs='+',type=Path)
    torch.set_num_threads(1)
    print(json.dumps([audit(p) for p in parser.parse_args().reports],indent=2))
