"""Inference-only diagnostic. No labels, clean controls, or corpus required."""
import mixed as m
import argparse
from pathlib import Path
import numpy as np
import torch


def predict(checkpoint, pcm, observed, output, hops=160, roles=None):
    """Fresh state per clip, one frame per 240 stereo samples.

    pcm: signed 16-bit LE interleaved stereo 48 kHz, bandlimited <=8 kHz.
    observed: NeuralLab observer on that PCM with the same clip resets, 128 f64 LE/frame.
    output: 128 f64 LE/frame for semantic-render (160) or tactile-render (100).
    roles: optional f32 LE [clip,hop,side,physical/dialogue/music].
    """
    if not 1<=hops<=160 or not pcm.stat().st_size or pcm.stat().st_size%(960*hops):
        raise ValueError('incomplete 5 ms stereo clips')
    count = pcm.stat().st_size//(960*hops)
    if observed.stat().st_size!=count*hops*1024:
        raise ValueError('wrong observer length')
    model = torch.load(checkpoint,map_location='cpu',weights_only=True)
    if model['pin']!=m.PIN or model['step'] not in (1500,1950):
        raise ValueError('unexpected checkpoint')
    torch.set_num_threads(1)
    net = m.Predictor()
    net.load_state_dict(model['net'])
    net.eval()
    audio = np.memmap(pcm,'<i2','r',shape=(count,hops*240,2))
    obs = np.memmap(observed,'<f8','r',shape=(count,hops,128))
    prediction = []
    scores = []
    for i in range(0,count,32):
        raw = np.pad(audio[i:i+32],((0,0),(0,240*(160-hops)),(0,0)))
        evidence = np.pad(obs[i:i+32],((0,0),(0,160-hops),(0,0)))
        prob,direct,_ = m.infer(net,raw,evidence)
        prediction.append(direct[:,:hops])
        scores.append(prob[:,:,:hops].transpose(0,2,1,3))
    if roles is not None and (roles.exists() or roles.resolve()==output.resolve()):
        raise ValueError('supply new distinct output paths')
    with output.open('xb') as f:
        np.concatenate(prediction).astype('<f8').tofile(f)
    if roles is not None:
        with roles.open('xb') as f:
            np.concatenate(scores).astype('<f4').tofile(f)
    print(count,hops,'checkpoint',m.digest(checkpoint),'prediction',m.digest(output))


if __name__=='__main__':
    p = argparse.ArgumentParser()
    for name in ('checkpoint','pcm','observed','output'):
        p.add_argument(name,type=Path)
    p.add_argument('--hops',type=int,default=160)
    p.add_argument('--roles',type=Path)
    predict(**vars(p.parse_args()))

