"""Re-score original semantic and 29-attack historical fixture without fitting."""
import mixed as m
from mixed_continue import load, checked, AUDIT, UPDATES
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
import torch

import foundation
from attainable import measure, summary


def legacy(net,folder,scratch):
    frozen = m.read(foundation.ad.INDEX/'fixture.json')
    if (m.read(folder/'fixture.json')!=frozen or
            m.digest(folder/'sources.json')!=frozen['sources'] or
            m.digest(m.lab.PROFILE)!=frozen['profile'] or
            m.digest(folder/'targets.raw')!=frozen['reference'] or
            [m.digest(folder/(k+'.pcm')) for k in ('mixed','clean')]!=frozen['pcm']):
        raise ValueError('legacy fixture changed')
    # Right-pad each scene with silence for the 160-hop observer. Score only
    # the original 100 hops. Verify reference and direct oracle controls.
    cases = frozen['cases']
    idx = [i for i,c in enumerate(cases) if c['mode']=='same']
    cases = [cases[i] for i in idx]
    ids = [j for i in idx for j in (2*i,2*i+1)]
    def padded(name):
        x = np.fromfile(folder/(name+'.pcm'),'<i2').reshape(-1,24000,2)[ids]
        return np.pad(x,((0,0),(0,14400),(0,0)))
    ce,clean = m.observe(padded('clean'),scratch,True)
    ref = m.envelope(folder/'targets.raw',144*100).reshape(144,100,2)[idx]
    np.testing.assert_array_equal(clean[::2,:100],ref)
    _,_,rendered = m.paths(net,padded('mixed'),scratch,ce)
    env = {name:v[:,:100] for name,v in dict(clean=clean,**rendered).items()}
    rows = measure(env,cases,'same')
    score = summary(rows)
    retention = foundation.clip_metrics(env,cases)
    for k,want in [('oracle',29),('v2',6)]:
        if score[k]['quiet']['events']-score[k]['quiet']['missed']!=want:
            raise ValueError('historical control failed')
    print('historical',[(k,29-v['quiet']['missed'],retention[k]['retained'])
                        for k,v in score.items()],flush=True)
    return dict(pcm=frozen['pcm'],reference=frozen['reference'],summary=score,rows=rows,clips=retention)


def extra_music(net,row,scratch):
    meta,y = row
    x,a,_,_ = m.sample(y,np.random.default_rng([m.SEED,int(meta['sha256'][:8],16),0]),'matched')
    if a.sum()<3:
        raise ValueError('no usable activity')
    audio = m.pcm(x[None,:],np.array([-1]))
    _,p,paths = m.paths(net,audio,scratch)
    truth = np.zeros((1,m.FRAMES,3),bool)
    truth[0,:,2] = a
    return dict(sha=meta['sha256'],input=m.sha(audio.tobytes()),frames=m.frames(truth,p[:,0]),
                reports={k:m.lab.measure(v,paths['v2'],[2]) for k,v in paths.items()})


def replay(data,manifest,folder,parent,out):
    base = m.sources(data.resolve())
    full = checked(manifest)
    old = {r['sha256'] for r in base}
    val = [(r,m.decode(r)) for r in base if r['split']=='validation']
    extra = [(r,m.decode(r)) for r in full if r['split']=='validation' and r['sha256'] not in old]
    if len(extra)!=1 or extra[0][0]['source']!='apache-tomcat':
        raise ValueError('unexpected extra validation')
    for path in (parent,out):
        net,state = load(path)
        net.eval()
        if path==out:
            if state['step']!=m.STEPS+UPDATES or state['audit']!=AUDIT:
                raise ValueError('requires completed paired continuation')
            if m.read(out/'train.json')['parent']!=m.digest(parent/'checkpoint.pt'):
                raise ValueError('parent changed')
        result = dict(qualified=False,checkpoint=m.digest(path/'checkpoint.pt'),
                      replay=m.digest(__file__),base=m.digest(m.__file__),audit=AUDIT,
                      profile=m.digest(m.lab.PROFILE),dll=m.digest(m.lab.DLL))
        with TemporaryDirectory(dir=path) as tmp:
            scratch = Path(tmp)
            result['legacy'] = legacy(net,folder,scratch)
            result['additional_music'] = extra_music(net,extra[0],scratch)
            result['causal_silence_nan_checks'] = m.causal_check(net,scratch)
            m.atomic(path/'replay.json',result)
            if path==parent:
                continue
            prior = m.read(parent/'metrics.json')
            assert prior['checkpoint']==m.digest(parent/'checkpoint.pt')
            for panel,scale,tag in [('matched',1.,'normal'),('matched',.1,'quiet'),('varied',1.,'varied')]:
                result[tag] = m.isolated(net,val,panel,scale,scratch)
                assert prior[tag]['inputs']==result[tag]['inputs']
                print(tag,{r:(v['kept'],v['n'],v['attenuation_db']) for r,v in
                       result[tag]['reports']['direct']['summary'].items()},flush=True)
                m.atomic(path/'replay.json',result)
            for quiet,tag in [(True,'overlap_quiet'),(False,'overlap_normal')]:
                result[tag] = m.mixtures(net,val,quiet,scratch)
                for role,q in result[tag].items():
                    assert all(prior[tag][role][k]==q[k] for k in ('inputs','reference','clean'))
                print(tag,{r:v['summary']['direct']['all']['recall']
                           for r,v in result[tag].items()},flush=True)
                m.atomic(path/'replay.json',result)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    for name in ('data','manifest','folder','parent','out'):
        p.add_argument(name,type=Path)
    args = p.parse_args()
    torch.set_num_threads(1)
    replay(**vars(args))

