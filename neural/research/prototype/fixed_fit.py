"""Phase zero. Can the context cascade memorize one fixed crop per role?"""
import argparse
import json
from pathlib import Path

import torch
from train_preliminary import (ROLES, atomic, checkpoint_bytes, decode, evaluate_row,
    full_sequence, make_model, mixture, parity, sha, tensors, update, validate_manifest)
from curriculum import decision


@torch.no_grad()
def score(model, samples):
    x,_ = tensors(samples)
    predictions = full_sequence(model.eval(),x).numpy()
    rows = [evaluate_row(p,y,v,meta) for p,(v,y,meta) in zip(predictions,samples)]
    verdict = decision('isolated',{'isolated':{'rows':rows}})
    return dict(metrics=verdict['metrics'], failures=verdict['failed'])


def run(root, output):
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.manual_seed(17021)
    raw = (root/'panel.json').read_bytes()
    groups = validate_manifest(raw)
    bank = {}
    for role in ROLES:
        key = ('train',role)
        row = groups[key][-1]
        bank[key] = [(row,decode(root,row)[0])]
    samples = [mixture(bank,'train','isolated',i,17021,channel_mode='controlled_stereo')
               for i in range(3)]
    config = dict(model='subband_context',hidden=16,lr=.003,seed=17021,
                  manifest=sha(raw),sources=[s[2] for s in samples],
                  torch=str(torch.__version__),implementation=sha(Path(__file__).read_bytes()))
    model = make_model(config['model'],16)
    opt = torch.optim.Adam(model.parameters(),lr=config['lr'])
    history = []
    checks = [dict(step=0, **score(model,samples))]
    # Require two consecutive passing checks. Never authorize progression
    # from a training-only experiment, even if it fits perfectly.
    for step in range(1,121):
        history.append(update(model,opt,samples,recognition=True))
        if step%10 == 0:
            checks.append(dict(step=step,loss=history[-1]['loss'],**score(model,samples)))
            if not checks[-1]['failures'] and not checks[-2]['failures']:
                break
    data = checkpoint_bytes(model,opt,step,history,config)
    if output.exists():
        raise FileExistsError(output)
    atomic(output,data)
    return dict(scope='memorization only, train split, no advancement',config=config,
                checkpoint=sha(data),checks=checks,parity=parity(model,samples[-1]))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.root,args.output),indent=2,allow_nan=False))
