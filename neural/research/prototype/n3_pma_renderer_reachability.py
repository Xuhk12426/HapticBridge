"""Training-prefix measured PMA actual renderer reachability; no model updates.

Physical acceleration relative shape is only a diagnostic texture target,
not calibrated actuator ground truth. Freeze all candidates, two voltage ref
scales and chronological split before rendering individual events.
"""
import argparse,hashlib,tempfile,json
from pathlib import Path
import numpy as np
from train_n3_measured_texture import bridge,cli_identity,canonical
from n3_pma_synchronized_preflight import series,to_pcm,bandshape,REFERENCES,HOP,sha
PRE='bbbddbab6302bb13f53b679927c78eed36a55e512f7accbe9ed5d4d586284cdc'
GROUPS={'uniform':tuple(range(18)),'low':(0,),'body':(1,),'presence':(2,),'air':(3,),'actual_detail':tuple(range(10,18))}
GRID=(.95,.90)
MARGIN=.01 # predeclared relative shape L1 effect size; not a release gate
def event_plan(v):
    r=np.sqrt((v[:,2].reshape(-1,50)**2).mean(1))
    med=np.median(r[:100]);mad=np.median(np.abs(r[:100]-med));th=med+10*1.4826*mad
    idx=np.flatnonzero(r>th)
    groups=np.split(idx,np.flatnonzero(np.diff(idx)>60)+1) # 300ms closure, documented impact decay
    if len(groups)!=10:raise ValueError('Expected ten descriptive impact events')
    # 50ms-aligned fixed event intervals, 50ms pre/post padding.
    intervals=[(max(0,(int(g[0])//10-1)*10),(int(g[-1])//10+2)*10) for g in groups]
    if any(x[1]>=y[0] for x,y in zip(intervals,intervals[1:])):raise ValueError('Event overlap')
    return r>th,[(int(g[0]),int(g[-1])) for g in groups],intervals

def gain_evidence(e,group,gain):
    a=e.copy();b=a[:,:126].reshape(-1,18,7)
    for k in group:
        b[:,k,:4]*=gain;b[:,k,6]*=gain
    return a

def measure(y,acc,active,intervals):
    power,shape=bandshape(y[:,0].astype(np.float64),48000,2400)
    ae,ash=bandshape(acc,10000,500)
    nonzero=power.sum(1)>0;meaning=active.reshape(-1,10).any(1)&(ae.sum(1)>0)
    loss=np.where(nonzero,np.abs(shape-ash).sum(1),2.)
    hop=np.any(y.reshape(-1,HOP,2)!=0,axis=(1,2));rows=[]
    for start,end in intervals:
        q=slice(start//10,end//10);valid=meaning[q];xx=y[start*HOP:end*HOP].astype(np.float64)
        h=hop[start:end];on=np.flatnonzero(h)
        rows.append({'start_hop':start,'end_hop':end,'target_windows':int(valid.sum()),'missing_shape_windows':int(np.sum(valid&~nonzero[q])),
          'shape_l1_penalized':float(loss[q][valid].mean()) if valid.any() else None,
          'rms':float(np.sqrt(np.mean(xx**2))),'peak':float(np.max(np.abs(xx))),'active_hops':np.flatnonzero(h).tolist(),
          'first_active':int(on[0]+start) if len(on) else None})
    return {'events':rows,'unsupported_accel_active_50ms_windows':int(np.sum(active.reshape(-1,10).any(1)&(ae.sum(1)<=0))),'total_positive_hops':int(hop.sum()),'all_active_hops':np.flatnonzero(hop).tolist(),
        'outside_target_positive_windows':int(np.sum(nonzero&~meaning))}

def guard(base,cand,intervals):
    reasons=[];changes=[]
    for i,(b,c) in enumerate(zip(base['events'],cand['events'],strict=True)):
        if b['target_windows']!=c['target_windows']:raise ValueError('Target denominator drift')
        if b['target_windows']==0:raise ValueError('No measured event windows')
        changes.append(b['shape_l1_penalized']-c['shape_l1_penalized'])
        if not set(b['active_hops']).issubset(c['active_hops']):reasons.append(f'{i}:lost_baseline_hop')
        if b['first_active']!=c['first_active']:reasons.append(f'{i}:onset_changed')
        for k in ('rms','peak'):
            if c[k]<.9*b[k]-1e-9 or c[k]>b[k]+1e-9:reasons.append(f'{i}:{k}_outside_90_to_100_percent')
    # No invented haptic output outside original event intervals.
    allow=set().union(*(set(range(s,t)) for s,t in intervals))
    if not set(base['all_active_hops']).issubset(cand['all_active_hops']):reasons.append('lost_prefix_baseline_hop')
    if ((set(cand['all_active_hops'])-set(base['all_active_hops']))-allow):reasons.append('new_positive_outside_events')
    if cand['outside_target_positive_windows']>base['outside_target_positive_windows']:reasons.append('increased_nonaccel_windows')
    if min(changes)<-1e-9:reasons.append('event_shape_regressed')
    if float(np.mean(changes))<MARGIN:reasons.append('shape_gain_below_predeclared_margin')
    return reasons,changes

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','preflight','n3-dll','renderer-dll','profile','output'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dotnet',required=True);a=p.parse_args()
    if a.output.exists() or sha(a.preflight.read_bytes())!=PRE:raise ValueError('Exact frozen preflight required')
    full,_=series(a.source);all_active,raw_events,all_intervals=event_plan(full)
    train=all_intervals[:6];end=train[-1][1]+10;v=full[:end*50];active=all_active[:end]
    # No waveform/renderer evaluation of final four events by this oracle.
    if end>all_intervals[6][0]:raise ValueError('Training prefix overlaps reserved interval')
    from n3_pma_synchronized_preflight import time_probe
    acc=v[:,2];pin=cli_identity(a);pre=json.loads(a.preflight.read_bytes());results={}
    if pin!=pre['renderer_identity'] or time_probe()!=pre['resample_timing_probe']:raise ValueError('Previous renderer/resampler provenance drift')
    with tempfile.TemporaryDirectory(dir=a.output.parent) as folder:
        folder=Path(folder)
        for ref in REFERENCES:
            # Use same resampler with full training prefix. Function to_pcm is
            # full-record-specific; exact prefix is resampled locally below.
            from n3_pma_synchronized_preflight import resample,SENSITIVITY
            x=resample(v[:,1]*SENSITIVITY/ref)
            if len(x)!=end*HOP or not np.isfinite(x).all() or x.max()>32767/32768 or x.min()<-1:raise ValueError('Prefix PCM')
            pcm=np.repeat(np.rint(x*32768).astype('<i2')[:,None],2,axis=1)
            ev=bridge(a,'--continuous-observe',pcm,folder)
            y=bridge(a,'reference',pcm,folder);ident=bridge(a,'--continuous-render',ev,folder)
            if not np.array_equal(y,ident):raise ValueError('Continuous identity parity')
            base=measure(y,acc,active,train);rows=[]
            for name,group in GROUPS.items():
                for g in GRID:
                    out=bridge(a,'--continuous-render',gain_evidence(ev,group,g),folder)
                    val=measure(out,acc,active,train);reasons,changes=guard(base,val,train)
                    rows.append({'group':name,'gain':g,'metrics':val,'changes':changes,'macro_improvement':float(np.mean(changes)),'reject':reasons})
            results[str(ref)]={'baseline':base,'trials':rows}
    good=[]
    for x,y in zip(results['1.0']['trials'],results['10.0']['trials'],strict=True):
        if (x['group'],x['gain'])!=(y['group'],y['gain']):raise ValueError('Candidate mismatch')
        if not x['reject'] and not y['reject']:good.append({'group':x['group'],'gain':x['gain'],'min_macro_improvement':min(x['macro_improvement'],y['macro_improvement'])})
    # choose only training based, fixed tie order, not the preflight full-stream aggregates
    selected=sorted(good,key=lambda z:(-z['min_macro_improvement'],z['group'],z['gain']))[0] if good else None
    result={'scope':'six chronological impact events same source family; actual renderer reachability only, final four not scored; prior whole-stream aggregates exposed',
      'preflight_sha256':PRE,'source_sha256':sha(a.source.read_bytes()),'script_sha256':sha(Path(__file__).read_bytes()),'raw_event_hops':raw_events,
      'train_intervals_hops':train,'reserved_intervals_hops':all_intervals[6:],'train_prefix_end_hop':end,
      'grid':GRID,'groups':GROUPS,'minimum_macro_shape_L1_improvement':MARGIN,'results':results,'selected':selected,
      'renderer_identity':pin,'optimizer_updates':0,'reserved_renderer_evaluations':0,'no_amplification':True}
    if cli_identity(a)!=pin:raise ValueError('Renderer drift')
    with a.output.open('xb') as f:f.write(canonical(result))
if __name__=='__main__':main()
