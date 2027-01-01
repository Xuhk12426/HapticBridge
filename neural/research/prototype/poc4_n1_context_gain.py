"""Frozen N1 counterfactual: same real validation crop, differing real history/gain.

Diagnostic only. No optimizer, no test data, no inferred production change.
"""
import argparse
import hashlib
import json
from pathlib import Path
import random
import numpy as np
import torch
from causal_separator import full_sequence, HOP
from n1_n2_poc import SoloStage
from stream_model import load_stream_model
from train_dnr_prototype import exact_bytes, unique_json
from train_preliminary import SCORE, RIGHT, CONTEXT, rms
from poc4_residual_diagnostic import prepare_panel, decode_validation, model_hash

LONG_CONTEXT = CONTEXT + ((19200 - CONTEXT) // HOP)*HOP
# ~399 ms real PCM, and exactly the same STFT frame phase as short history.


def choose_score(samples, seed, source_id):
    """Prefer full real history; short events retain genuine maximal history."""
    end = samples.shape[-1] - SCORE - RIGHT
    if end < CONTEXT:
        raise ValueError('Not enough real 100ms warmup, score and suffix')
    candidates = list(range(CONTEXT, end+1, HOP))
    active = [i for i in candidates if rms(samples[:,i:i+SCORE]) >= 10**(-65/20)]
    if not active:
        raise ValueError('No active genuine score window')
    long = [i for i in active if i >= LONG_CONTEXT]
    if long:
        rng = random.Random(f'{seed}/{source_id}/n1-context-v1')
        start = rng.choice(long)
    else:
        start = max(active)
    history = min(LONG_CONTEXT,start)
    history = CONTEXT + ((history - CONTEXT)//HOP)*HOP
    return start, history


def measure_n1(head, samples, role, start, history, gain):
    clip = samples[:,start-history:start+SCORE+RIGHT] * gain
    if not np.isfinite(clip).all() or float(np.max(np.abs(clip)))>1:
        raise ValueError('Counterfactual input overrange')
    x=torch.from_numpy(np.ascontiguousarray(clip[None],dtype=np.float32))
    with torch.inference_mode():
        y=full_sequence(SoloStage(head,'n1').eval(),x)[0].numpy()
    score=slice(history,history+SCORE)
    ref=clip[:,score].astype(np.float64);dx=y[0,:,score].astype(np.float64);residual=y[1,:,score].astype(np.float64)
    den=float(np.square(ref).sum())
    target=ref if role=='dx' else np.zeros_like(ref)
    residual_target=ref-target
    return dict(input_energy=den,dialogue_error_power=float(np.square(dx-target).sum())/den,
                residual_error_power=float(np.square(residual-residual_target).sum())/den,
                output_residual_power_ratio=float(np.square(residual).sum())/den,
                dialogue_output_power_ratio=float(np.square(dx).sum())/den,
                mixture_consistency_error=float(np.max(np.abs(dx+residual-ref))))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True);p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--run-folder',type=Path,required=True);p.add_argument('--checkpoint-sha256',required=True)
    p.add_argument('--variant',choices=('poc4-baseline','poc4-multiscale'),required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--threads',type=int,default=4)
    a=p.parse_args(); run=unique_json(exact_bytes(a.run_folder/'run.json'))
    buckets=prepare_panel(exact_bytes(a.manifest),exact_bytes(a.run_folder/'training_panel.json'),run)
    if a.output.exists() or not 1 <= a.threads <= 16:raise ValueError('New output path and bounded threads required')
    torch.set_num_threads(a.threads);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    model,digest=load_stream_model(a.run_folder,a.variant,a.checkpoint_sha256,expected_run=run)
    before=model_hash(model)
    bank,receipts=decode_validation(a.root,buckets)
    clips=[]
    for key,rows in sorted(bank.items()):
        for row,x in rows:
            # Matched mono intentionally mirrors POC4 semantics, not stereo qualification.
            x=np.repeat(x.mean(0,keepdims=True),2,axis=0)
            start,history=choose_score(x,run['seed']+1,row['id'])
            peak=float(np.max(np.abs(x[:,start-history:start+SCORE+RIGHT])))
            headroom=min(1.,.95/max(peak,1e-12))
            native_rms=rms(x[:,start:start+SCORE])*headroom
            clips.append((row,x,start,history,headroom,native_rms))
    # Shared diagnostic reference uses only preselected clip levels, not model predictions.
    target_level=min(x[-1] for x in clips)
    results=[]
    for row,x,start,history,headroom,level in clips:
        gains={'native':headroom,'matched':headroom*target_level/level,'matched_minus6db':headroom*target_level/level*10**(-6/20)}
        for name,gain in gains.items():
            for mode,context in [('short',CONTEXT),('long',history)]:
                results.append({'source':row['id'],'role':row['role'],'families':row.get('families',[row.get('family')]),
                                'score_start':start,'context':mode,'history_samples':context,
                                'full_long_history':context>=LONG_CONTEXT,'gain_stratum':name,'gain':gain,
                                'native_score_rms':level,'actual_score_rms':level*gain/headroom,
                                **measure_n1(model.n1,x,row['role'],start,context,gain)})
    if model_hash(model)!=before:raise RuntimeError('Frozen state changed')
    result={'scope':'matched real validation crops; no training, final test, renderer or qualification',
            'checkpoint_sha256':digest,'model_sha256':before,'seed':run['seed']+1,'matched_target_rms':target_level,
            'manifest_sha256':run['manifest_sha256'],'training_panel_sha256':run['training_panel_sha256'],
            'diagnostic_script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'long_context_samples':LONG_CONTEXT,'short_context_samples':CONTEXT,'stft_hop_samples':HOP,
            'decoded_validation_sources':len(receipts),'private_decode_receipts':receipts,'rows':results}
    with a.output.open('x') as f:json.dump(result,f,indent=2,allow_nan=False);f.write('\n')

if __name__=='__main__':main()
