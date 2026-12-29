"""Independent evaluation of Astra's frozen trained fit, not additional training.
Verifies the archived training fixture before permitting a new source-family
panel. Reports cross-host digest differences; does not weaken replay checks.
"""
import argparse
from pathlib import Path
import numpy as np
import torch
import teacher_fit_astra as a
from local_guard import atomic,digest,read
from teacher_learning_gate import summarize,compare
from semantic_render import run,PROFILE

@torch.no_grad()
def evaluate(training,root,checkpoint,out,transfer=False,ungated_ablation=False):
    torch.set_num_threads(2)
    s=torch.load(checkpoint,map_location='cpu',weights_only=True)
    if a.identity(training)!=s['panel']:raise ValueError('archived fit fixture identity mismatch')
    if transfer:
        used={r['group'] for c in a.sources() for r in c}
        # Transfer panel is locked and includes only original validation
        # families. Prove none overlaps the exact archived training families.
        import gzip,json
        corpus={r['sha256']:r for r in map(json.loads,gzip.open(a.EVIDENCE/'teacher/corpus.jsonl.gz','rt')) if r['eligible'] and not r['reasons'] and r['split']=='validation'}
        case=read(root/'cases.json')
        for c in case['cases']:
            for k in ('effect','speech','music'):
                r=corpus[c[k]]
                if r['split']!='validation' or r['group'] in used:raise ValueError('source-family leak')
        if any(digest(root/(n+'.pcm'))!=case[n] for n in ('mixed','clean')):raise ValueError('transfer panel changed')
    else:
        if a.identity(root)!=s['panel']:raise ValueError('expected exact archived training panel')
    x,o,t=a.data(root,s['mode']);net=a.Physical(x.shape[-1])
    if 'detail.0.weight' in s['model']:net.detail=a.detail_head(x.shape[-1])
    net.load_state_dict(s['model']);net.eval()
    gate=a.suppression(x.shape[-1]);gate.load_state_dict(s['gate']);gate.eval()
    out.mkdir(exist_ok=False,parents=True)
    p=a.predict(net,x,o,gate)
    wave=np.fromfile(root/'mixed.pcm','<i2').reshape(-1,a.CLIP,2)
    if (wave==-32768).any():raise ValueError('saturated polarity')
    (-wave).tofile(out/'inverted.pcm');run('semantic-observe',out/'inverted.pcm',out/'inverted.ev',PROFILE)
    if not np.array_equal(np.fromfile(out/'inverted.ev','<f8'),np.fromfile(root/'observed.ev','<f8')):raise ValueError('observer changed under polarity')
    z=a.features(torch.from_numpy((-wave[...,0]).astype('f')/32768),s['mode'])
    q=a.predict(net,z,o,gate)
    both=a.symmetric(p,q);flipped=a.symmetric(q,p)
    if not torch.equal(both,flipped):raise ValueError('asymmetric ensemble')
    ret={}
    for tag,pred in [('single',p),('inverted',q),('symmetric',both),('symmetric-inverted',flipped)]:
        ret[tag]=a.render(root,out,tag,pred,t)
    if ret['symmetric']['output']!=ret['symmetric-inverted']['output']:raise ValueError('renderer broke symmetry')
    row=dict(checkpoint=digest(checkpoint),training_panel=s['panel'],transfer=transfer,
        expected_original_hash=s['output'],cross_host_bit_exact=ret['single']['output']==s['output'] if not transfer else None,
        oracle=summarize(read(root/'oracle.json')),v2=summarize(read(root/'v2.json')),results=ret)
    if ungated_ablation:
        # Explicit post-hoc diagnostic, not another qualification candidate.
        u=a.predict(net,x,o);v=a.predict(net,z,o)
        row['ungated_diagnostic']=a.render(root,out,'ungated-symmetric',a.symmetric(u,v),t)
        g=gate(a.pooled(x,u)).sigmoid().flatten()
        row['gate_distribution']=dict(positive=g[::2].tolist(),control=g[1::2].tolist())
    if transfer:row['gate']=compare(read(root/'v2.json'),read(out/'symmetric.json'))
    atomic(out/'independent.json',row)
    print({k:v['paired'] for k,v in ret.items()},flush=True)
    print('symmetric hash',ret['symmetric']['output'],'cross-host exact',row['cross_host_bit_exact'],flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('training',type=Path);p.add_argument('panel',type=Path)
    p.add_argument('checkpoint',type=Path);p.add_argument('out',type=Path);p.add_argument('--transfer',action='store_true');p.add_argument('--ungated-ablation',action='store_true')
    s=p.parse_args();evaluate(s.training.resolve(),s.panel.resolve(),s.checkpoint.resolve(),s.out.resolve(),s.transfer,s.ungated_ablation)
