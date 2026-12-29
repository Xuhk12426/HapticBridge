"""Exploratory offline teacher learnability metrics. Original strict production
metrics remain intact. Define the relaxed diagnostic before transfer evaluation.
A relaxed event requires meaningful paired contrast, timing, shape and bounded
off-event output, so merely increasing vibration cannot qualify.
"""
import argparse,json,math
from pathlib import Path
from local_guard import atomic,read
import numpy as np

def summarize(r):
    def stats(rows):
        if not rows:return dict(n=0,strict=0,relaxed=0,coarse_event=0,attenuation_db=None)
        def relaxed(x):
            return (.5<=x['amp']<=1.5 and x['cosine']>=.65 and x['lag_ms'] is not None and abs(x['lag_ms'])<=20 and x['off_ratio']<=1)
        def coarse(x):
            return (.25<=x['amp']<=2 and x['cosine']>=.5 and x['lag_ms'] is not None and abs(x['lag_ms'])<=30 and x['off_ratio']<=1)
        return dict(n=len(rows),strict=sum(x['kept'] for x in rows),relaxed=sum(relaxed(x) for x in rows),coarse_event=sum(coarse(x) for x in rows),
            attenuation_db=float(10*np.log10(max(1e-18,sum(x['baseline_background_energy'] for x in rows))/max(1e-18,sum(x['background_energy'] for x in rows)))),
            median_amp=float(np.median([x['amp'] for x in rows])),
            direction_accuracy=(sum(x['direction_correct'] for x in rows)/sum(x['direction_frames'] for x in rows)) if all('direction_frames' in x for x in rows) and sum(x['direction_frames'] for x in rows)>0 else None,
            observable_direction_accuracy=(sum(x['observable_direction_correct'] for x in rows)/sum(x['observable_direction_frames'] for x in rows)) if all('observable_direction_frames' in x for x in rows) and sum(x['observable_direction_frames'] for x in rows)>0 else None,
            baseline_observable_direction_accuracy=(sum(x['baseline_observable_direction_correct'] for x in rows)/sum(x['observable_direction_frames'] for x in rows)) if all('observable_direction_frames' in x for x in rows) and sum(x['observable_direction_frames'] for x in rows)>0 else None)
    a=r['rows']
    return {k:stats(v) for k,v in [('all',a),('normal',[x for x in a if x['level']==.5]),('quiet',[x for x in a if x['level']==.1])]}

DIRECTION={'direction_frames','direction_correct','opposite_grip_error_relative'}
OBS_DIRECTION={'observable_direction_frames','observable_direction_correct','baseline_observable_direction_correct','opposite_frame_error_relative'}
METRICS={'amp','cosine','lag_ms','off_ratio','kept','background_energy','baseline_background_energy'}

def validate_pair(old,new):
    if old['cases']!=new['cases']:raise ValueError('incomparable case identity')
    if old.get('render_identity')!=new.get('render_identity'):raise ValueError('incomparable frozen renderer identity')
    if len(old['rows'])!=len(new['rows']):raise ValueError('measurability changed')
    for a,b in zip(old['rows'],new['rows']):
        if {k:v for k,v in a.items() if k not in METRICS|DIRECTION|OBS_DIRECTION}!={k:v for k,v in b.items() if k not in METRICS|DIRECTION|OBS_DIRECTION}:
            raise ValueError('case metadata/order changed')
        for r in (a,b):
            for k in METRICS-{'kept','lag_ms'}:
                v=r[k]
                if not isinstance(v,(int,float)) or isinstance(v,bool) or not math.isfinite(v) or v<0:
                    raise ValueError('invalid metric: '+k)
            if r['cosine']>1+1e-12:raise ValueError('invalid cosine')
            lag=r['lag_ms']
            if lag is not None and (not isinstance(lag,int) or isinstance(lag,bool) or lag%5):
                raise ValueError('invalid lag')
            strict=.9<=r['amp']<=1.1 and r['cosine']>=.8 and lag is not None and abs(lag)<=5 and r['off_ratio']<=.5
            if r['kept'] is not strict:raise ValueError('inconsistent strict score')
        for r in (a,b):
            if DIRECTION & r.keys():
                if not DIRECTION <= r.keys():raise ValueError('incomplete directional metrics')
                frames,hits=r['direction_frames'],r['direction_correct']
                if not isinstance(frames,int) or not isinstance(hits,int) or not 0<=hits<=frames:
                    raise ValueError('invalid directional counts')
                if not math.isfinite(r['opposite_grip_error_relative']) or r['opposite_grip_error_relative']<0:
                    raise ValueError('invalid opposite grip error')
        for r in (a,b):
            if OBS_DIRECTION & r.keys():
                if not OBS_DIRECTION <= r.keys():raise ValueError('incomplete observable direction metrics')
                n=r['observable_direction_frames'];k=r['observable_direction_correct'];base=r['baseline_observable_direction_correct']
                if any(not isinstance(v,int) or isinstance(v,bool) for v in (n,k,base)) or not (0<=k<=n and 0<=base<=n):
                    raise ValueError('invalid observable direction counts')
                if r.get('direction_frames')!=n:raise ValueError('observable direction frame count changed')
                err=r['opposite_frame_error_relative']
                if n and (err is None or not math.isfinite(err) or err<0):raise ValueError('invalid observable opposite error')
                if not n and err is not None:raise ValueError('unmeasurable direction error must be null')
        if OBS_DIRECTION <= a.keys() and OBS_DIRECTION <= b.keys():
            if (a['observable_direction_frames'],a['baseline_observable_direction_correct'])!=(b['observable_direction_frames'],b['baseline_observable_direction_correct']):
                raise ValueError('observable direction baseline changed')
        if DIRECTION <= a.keys() and DIRECTION <= b.keys() and a['direction_frames']!=b['direction_frames']:
            raise ValueError('direction measurability changed')
        if a['baseline_background_energy']!=b['baseline_background_energy']:
            raise ValueError('baseline nuisance energy changed')

def credible_summary(a,b):
    """Single exploratory gate used by both checkpoint selection and replay.
    Missing counts cannot qualify. Production qualification remains separate.
    """
    old=a['all'];new=b['all'];q=b['quiet'];oq=a['quiet'];n=new.get('n',0)
    direction_old=old.get('direction_accuracy');direction_new=new.get('direction_accuracy')
    observable=new.get('observable_direction_accuracy');observable_base=new.get('baseline_observable_direction_accuracy')
    return bool(n>0 and new.get('relaxed',0)>=old.get('relaxed',0)+max(2,.15*n)
        and new.get('strict',0)>old.get('strict',0) and q.get('strict',0)>oq.get('strict',0)
        and q.get('n',0)>0 and q.get('relaxed',0)>=max(2,.3*q['n'])
        and new.get('attenuation_db') is not None and new['attenuation_db']>=6
        and (direction_new is None or direction_old is None or direction_new>=direction_old)
        and (observable is None or observable_base is None or observable>=observable_base))


def compare(old,new):
    validate_pair(old,new)
    a,b=map(summarize,(old,new))
    if any(a[k]['n']!=b[k]['n'] for k in a):raise ValueError('measurability changed')
    clip=new.get('candidate_pcm')
    clean_pcm=True
    if clip is not None:
        if (not isinstance(clip.get('samples'),int) or isinstance(clip['samples'],bool) or clip['samples']<=0
            or not isinstance(clip.get('clipped_samples'),int) or isinstance(clip['clipped_samples'],bool)
            or not 0<=clip['clipped_samples']<=clip['samples']
            or not isinstance(clip.get('peak'),(float,int)) or not math.isfinite(clip['peak']) or clip['peak']<0):
            raise ValueError('invalid candidate PCM diagnostics')
        clean_pcm=clip['clipped_samples']==0
    return dict(v2=a,candidate=b,credible_learnability=bool(clean_pcm and credible_summary(a,b)),production_qualified=False)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('baseline',type=Path);p.add_argument('candidate',type=Path);p.add_argument('--report',type=Path);a=p.parse_args()
    r=compare(read(a.baseline),read(a.candidate));print(json.dumps(r,indent=2));a.report and atomic(a.report,r)
