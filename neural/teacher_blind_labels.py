"""Eight local 2 s mixtures, one blind pass. Answer key separate. No test data."""
import os, sys
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
import soundfile as sf
from local_guard import read,atomic,digest
from semantic_train import corpus,decode,ROLES


def prepare(root,folder):
    rng = np.random.default_rng(190131)
    rows = corpus(root)
    bank = {k:[r for r in rows if r['split']=='validation' and r['label']==k and
               not r.get('ambiguous_isolated') and (k!='music' or r['license']=='CC0-1.0')]
            for k in ROLES}
    for pool in bank.values():
        rng.shuffle(pool)
    folder.mkdir()
    answers=[]
    # Two of each pair and two triples shuffled in advance. All recordings unique.
    combinations = [(0,1),(0,2),(1,2),(0,1,2)]*2
    rng.shuffle(combinations)
    for i,combo in enumerate(combinations,1):
        mix = np.zeros(32000)
        answer = {}
        for k in combo:
            role = ROLES[k]
            r = bank[role].pop()
            x = decode(r)
            size = min(len(x),int([.6,1.2,1.3][k]*16000))
            offsets = rng.integers(0,len(x)-size+1,12)
            crop = max((x[j:j+size] for j in offsets),key=lambda z:np.mean(z*z))
            fraction = float(np.max(np.abs(crop)))
            assert fraction>0
            crop = crop * float(rng.uniform(.32,.5)/fraction)
            start = int(rng.integers(2,100 if k==0 else 65))*160
            v = np.zeros_like(mix)
            v[start:start+size] = crop
            level = np.sqrt(np.mean(v.reshape(-1,160)**2,axis=1))
            ix = np.flatnonzero(level>.1*level.max())
            answer[role] = dict(sha=r['sha256'],source=r['source'],start=int(ix[0])*10,
                                end=int(ix[-1]+1)*10)
            mix += v
        mix /= max(1,float(np.max(abs(mix))/.95))
        clip = folder/f'{i}.wav'
        sf.write(clip,mix,16000,subtype='PCM_16')
        answers.append(dict(sha=digest(clip),truth=answer))
    atomic(folder/'key.json',answers)
    print('key commitment',digest(folder/'key.json'))


def assess(folder):
    pred = read(folder/'prediction.json')
    actual = read(folder/'key.json')
    assert len(pred)==len(actual)==8
    results = {}
    for role in ROLES:
        tp=fp=fn=0
        delta=[]
        for i,(p,row) in enumerate(zip(pred,actual),1):
            assert digest(folder/f'{i}.wav')==row['sha']
            y = row['truth']
            if role in p and role in y:
                tp += 1
                delta.append(p[role]-y[role]['start'])
            elif role in p:
                fp += 1
            elif role in y:
                fn += 1
        results[role] = dict(tp=tp,fp=fp,fn=fn,onset_error_ms=delta,
                             within_100ms=sum(abs(v)<=100 for v in delta),
                             within_5ms=sum(abs(v)<=5 for v in delta))
    result = dict(summary=results,predictions=pred,reference=actual,
                  exact_sets=sum(set(p)==set(y['truth']) for p,y in zip(pred,actual)))
    atomic(folder/'score.json',result)
    print(results,result['exact_sets'])


if __name__=='__main__':
    if sys.argv[1]=='prepare':
        prepare(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        assess(Path(sys.argv[2]))

