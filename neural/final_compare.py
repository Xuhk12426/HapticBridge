"""Compare identical held-out render cases without rewarding exclusions.
Historical artifacts are immutable. New source families are reported separately.
This adjudicates a bounded prototype, never production qualification.
"""
import argparse, math,json
from pathlib import Path

def load(p):return json.loads(Path(p).read_text())
def paired(old,new,kind='hard'):
    if old['scale']!=new['scale']:raise ValueError('incomparable amplitude')
    def indexed(r):
        if len(set(r['ids']))!=len(r['ids']):raise ValueError('duplicate source IDs')
        return {r['ids'][x['index']]:x for x in r['reports'][kind]['rows']}
    a,b=indexed(old),indexed(new)
    if set(a)-set(b):raise ValueError('candidate excludes previously measurable recordings')
    res={}
    for name,role in [('physical',0),('dialogue',1),('music',2)]:
        ids=[i for i,x in a.items() if x['role']==role]
        if not ids:raise ValueError('missing common role')
        if any(b[i]['role']!=role or not math.isclose(a[i]['ref_energy'],b[i]['ref_energy'],rel_tol=1e-6,abs_tol=1e-6) for i in ids):
            raise ValueError('reference or role changed')
        def summarize(q):
            return dict(n=len(ids),kept=sum(bool(q[i]['retained']) for i in ids),attenuation_db=10*math.log10(sum(q[i]['ref_energy'] for i in ids)/max(1e-18,sum(q[i]['energy'] for i in ids))))
        res[name]={'old':summarize(a),'new':summarize(b)}
    return res
def decide(normal,quiet):
    out={}
    for key,g in [('normal',normal),('quiet',quiet)]:
        x=g['physical'];old=x['old']['kept']/x['old']['n'];new=x['new']['kept']/x['new']['n']
        out[key]=dict(old=old,new=new,pass_retention=(new>=.9 and new>=old-.05))
    for name in ('dialogue','music'):
        q=normal[name];gain=q['new']['attenuation_db']-q['old']['attenuation_db']
        out[name]=dict(gain_db=gain,pass_improvement=(gain>=3))
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('old_normal');p.add_argument('old_quiet');p.add_argument('new_normal');p.add_argument('new_quiet')
    a=p.parse_args();n=paired(load(a.old_normal),load(a.new_normal));q=paired(load(a.old_quiet),load(a.new_quiet));print(json.dumps(dict(normal=n,quiet=q,isolated_prototype=decide(n,q),production_qualified=False),indent=2))
