"""Independent paired statistics for frozen renderer scores.
Never use frame count as independent sample count. Cluster source families
across roles, or group all windows from the same game. These small-panel
intervals are descriptive, not production acceptance or equivalence tests.
"""
import argparse,math,json,collections
from pathlib import Path
import numpy as np
from scipy.stats import binomtest,rankdata
from local_guard import atomic,read
from teacher_learning_gate import validate_pair

def source_keys(row):
    keys=set()
    for role in ('effect','speech','music'):
        group=row.get(role+'_group')
        if group:keys.add('family:'+group)
        elif row.get(role):keys.add('record:'+row[role])
    if row.get('game'):keys.add('game:'+row['game'])
    if row.get('capture'):keys.add('capture:'+row['capture'])
    return keys

def clusters(rows):
    # Connected components: if any role shares a family, the two paired
    # cases are not independent. Transitive sharing also clusters.
    parent=list(range(len(rows)));seen={}
    def find(a):
        while parent[a]!=a:
            parent[a]=parent[parent[a]];a=parent[a]
        return a
    def union(a,b):
        a,b=find(a),find(b)
        if a!=b:parent[b]=a
    for i,row in enumerate(rows):
        keys=source_keys(row)
        if not keys:
            # Unknown independence is conservatively treated as one group.
            keys={'unknown-family'}
        for k in keys:
            if k in seen:union(i,seen[k])
            else:seen[k]=i
    groups={}
    for i in range(len(rows)):groups.setdefault(find(i),[]).append(i)
    return list(groups.values())

def paired(a,b,seed=291225,reps=10000):
    if not a:return dict(n=0,clusters=0,baseline=0,candidate=0,delta=None,interval=None)
    x=np.array([r['kept'] for r in a],bool);y=np.array([r['kept'] for r in b],bool)
    gained=int((~x&y).sum());lost=int((x&~y).sum())
    gs=clusters(a);d=y.astype(int)-x.astype(int)
    # Resample connected groups, not individual frames or duplicated sources.
    interval=None
    if len(gs)>=5:
        counts=np.array([len(k) for k in gs]);sums=np.array([d[k].sum() for k in gs])
        rng=np.random.default_rng(seed);indices=rng.integers(len(gs),size=(reps,len(gs)))
        v=sums[indices].sum(1)/counts[indices].sum(1)
        interval=np.quantile(v,[.025,.975]).tolist()
    # McNemar exact independent-pair calculation is descriptive only and
    # invalid under family dependence; suppress it when clusters are shared.
    p=float(binomtest(gained,gained+lost,.5).pvalue) if gained+lost and len(gs)==len(a) else None
    ci=None
    if len(gs)==len(a):
        # Exact marginal rate interval remains informative with zero successes;
        # the empirical paired bootstrap may be degenerate in a small panel.
        ci={}
        for name,n in [('baseline',int(x.sum())),('candidate',int(y.sum()))]:
            z=binomtest(n,len(a)).proportion_ci(method='exact')
            ci[name]=[float(z.low),float(z.high)]
    return dict(n=len(a),clusters=len(gs),baseline=int(x.sum()),candidate=int(y.sum()),gained=gained,lost=lost,
        both_pass=int((x&y).sum()),both_fail=int((~x&~y).sum()),delta=float(d.mean()),
        interval=interval,independent_marginal_95pct=ci,independent_pair_mcnemar_p=p,small_cluster_warning=len(gs)<10)

def attenuation(rows):
    # No infinite dB from exact silence; both-zero controls are unmeasurable.
    vals=[]
    for i,r in enumerate(rows):
        e=r['baseline_background_energy'];f=r['background_energy']
        if e<=1e-18:continue
        vals.append((float(10*math.log10(e/max(1e-18,f))),i))
    if not vals:return dict(n=0)
    v=np.array([x[0] for x in vals]);worst=min(vals)
    return dict(n=len(v),median_db=float(np.median(v)),minimum_db=float(v.min()),
                p10_db=float(np.quantile(v,.1)),worst_row=worst[1])

def planned_coverage(score):
    """Account for every intended event even if the reference is sub-count.
    Strict effect retention is conditional on measurable reference, and that
    denominator must never be mistaken for total planned event coverage."""
    result={}
    for name,keys in (('all',None),('quiet','0.1/')):
        sections=[v for k,v in score.get('summary',{}).items()
                  if (keys is None or k.startswith(keys)) and all(x in v for x in ('total','measurable','retained'))]
        if not sections:continue
        total=sum(v['total'] for v in sections)
        measurable=sum(v['measurable'] for v in sections)
        retained=sum(v['retained'] for v in sections)
        if not 0<=retained<=measurable<=total:raise ValueError('invalid planned coverage')
        actual=[x for x in score['rows'] if keys is None or x['level']==.1]
        if len(actual)!=measurable or sum(r['kept'] for r in actual)!=retained:
            raise ValueError('planned coverage disagrees with measured rows')
        result[name]=dict(planned=total,measurable=measurable,excluded=total-measurable,
                          retained=retained,conditional_rate=retained/measurable if measurable else None,
                          all_planned_lower_bound=retained/total if total else None)
    return result


def strict_failure_breakdown(rows):
    """Nonexclusive strict failure reasons; never replace original kept gate."""
    counts=collections.Counter()
    for r in rows:
        counts['under_amplitude']+=r['amp']<.9
        counts['over_amplitude']+=r['amp']>1.1
        counts['shape']+=r['cosine']<.8
        counts['missing_onset']+=r['lag_ms'] is None
        counts['early_or_late_onset']+=r['lag_ms'] is not None and abs(r['lag_ms'])>5
        counts['off_event_leak']+=r['off_ratio']>.5
    return dict(n=len(rows),**counts)


def audit(baseline,candidate):
    validate_pair(baseline,candidate)
    a=baseline['rows'];b=candidate['rows'];quiet=[i for i,r in enumerate(a) if r['level']==.1]
    ca,cb=planned_coverage(baseline),planned_coverage(candidate)
    if {k:(v['planned'],v['measurable']) for k,v in ca.items()}!={k:(v['planned'],v['measurable']) for k,v in cb.items()}:
        raise ValueError('planned denominator changed')
    result=dict(cases=baseline['cases'],all=paired(a,b),quiet=paired([a[i] for i in quiet],[b[i] for i in quiet]),
                planned_coverage=dict(baseline=ca,candidate=cb),
                strict_failure_breakdown={name:{'all':strict_failure_breakdown(rows),'quiet':strict_failure_breakdown([rows[i] for i in quiet])}
                    for name,rows in [('baseline',a),('candidate',b)]},
                nuisance_per_case=attenuation(b),diagnostic_only=True,
                warning='Small, possibly selected panels; no test of equivalence or multiple-arm production qualification.')
    return result

def dataset_bandwidth(manifests):
    """Measure format/energy shortcuts in accepted non-musical source files.
    Distribution diagnostics only; not a fitted model or evaluation score.
    Quarantine/source-reason decisions are authoritative, not rights eligibility
    alone. Verify every source byte before analysis."""
    from data import analyze
    from local_guard import digest
    groups=collections.defaultdict(list);seen=set();quarantine=0
    for name in manifests:
        for line in Path(name).read_text().splitlines():
            r=json.loads(line)
            if r.get('eligible') is not True or r.get('reasons') or r['split']=='quarantine':
                quarantine+=1;continue
            if r['label'] not in ('physical','dialogue'):continue
            if r['sha256'] in seen:raise ValueError('duplicate accepted source')
            seen.add(r['sha256'])
            if digest(Path(r['path']))!=r['sha256']:raise ValueError('source digest changed')
            a=analyze(r['path'])
            groups[(r['group'].split(':')[0],r['label'])].append(dict(
                rate=a['rate'],support=a['bandwidth_hz'],p95=a['energy_bandwidth95_hz'],
                p99=a['energy_bandwidth99_hz'],duration=a['duration']))
    out={}
    for (origin,role),rows in groups.items():
        out[origin+'/'+role]=dict(n=len(rows),rates=dict(collections.Counter(r['rate'] for r in rows)),
            median={k:float(np.median([r[k] for r in rows])) for k in ('support','p95','p99','duration')},
            over8k={k:sum(r[k]>8000 for r in rows) for k in ('support','p95','p99')})
    a=[r for (origin,role),rs in groups.items() if role=='physical' for r in rs]
    b=[r for (origin,role),rs in groups.items() if role=='dialogue' for r in rs]
    auc={}
    if a and b:
        for k in ('support','p95','p99','duration'):
            ranks=rankdata([r[k] for r in a+b]);auc[k]=float((ranks[:len(a)].sum()-len(a)*(len(a)+1)/2)/(len(a)*len(b)))
    return dict(accepted=len(seen),excluded_quarantine_or_reasons=quarantine,groups=out,
                physical_vs_dialogue_univariate_auc=auc,diagnostic_only=True,
                warning='Unmixed source descriptors, not model inputs or evidence of causal semantic discrimination.')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('baseline',type=Path,nargs='?');p.add_argument('candidate',type=Path,nargs='?');p.add_argument('out',type=Path);p.add_argument('--manifests',type=Path,nargs='+');a=p.parse_args()
    if a.manifests:
        if a.baseline or a.candidate:p.error('use paired scores or source manifests, not both')
        result=dataset_bandwidth(a.manifests)
    else:
        if not a.baseline or not a.candidate:p.error('paired scores required')
        result=audit(read(a.baseline),read(a.candidate))
    atomic(a.out,result);print(result)
