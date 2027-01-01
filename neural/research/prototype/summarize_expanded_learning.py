"""Checkpoint-only exposure and evaluation summary, no media decode."""
import argparse,collections,hashlib,json,math
from pathlib import Path
import torch

def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def summarize(p):
    z=torch.load(p,map_location='cpu',weights_only=True);hist=z['history'];groups=collections.defaultdict(lambda:{'examples':0,'ids':set(),'components':set(),'declared_families':set(),'leakage_components':set(),'scene_score_seconds':0.,'source_crops':collections.defaultdict(list),'original_publisher_ids':set()})
    by_role=collections.Counter();errors=collections.Counter();losses=[]
    for h in hist:
        if 'failed' in h:
            errors.update(k['role'] for k in h['failed']);continue
        losses.append(h['loss'])
        for e in h['exposure']:
            q=groups[e['role']];q['examples']+=1;q['scene_score_seconds']+=e['score_seconds']
            for m in e['metadata']['sources']:
                q['ids'].add(m['id']);q['components'].add(m['component']);q['declared_families'].update(m['families']);q['leakage_components'].add(m['leakage_component'])
                q['source_crops'][m['id']].append(tuple(m['source_crop_48k']))
    out={}
    for role,q in groups.items():
        unique=0;total=0
        for rr in q['source_crops'].values():
            merged=[]
            for a,b in sorted(rr):
                total+=b-a
                if merged and a<=merged[-1][1]:merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
                else:merged.append((a,b))
            unique+=sum(b-a for a,b in merged)
        out[role]={'training_examples':q['examples'],'unique_index_records_used':len(q['ids']),
          'sampling_components_used':len(q['components']),'declared_alias_count':len(q['declared_families']),
          'conservative_leakage_components_used':len(q['leakage_components']),
          'scene_score_seconds':q['scene_score_seconds'],'total_transformed_source_crop_seconds':total/48000,
          'unique_interval_union_seconds_per_index_record':unique/48000}
    curves=[]
    for k in range(0,len(losses),50):
        r=losses[k:k+50];curves.append({'updates':[k+1,k+len(r)],'spectral_waveform_pcm_mean':[sum(x[i] for x in r)/len(r) for i in range(3)]})
    evaluations=[]
    for e in z['evaluations']:
        v=e['evaluation'];summary={}
        for role,r in v['summary'].items():
            summary[role]={k:v for k,v in r.items() if k!='independent_family_nuisance_attenuation_db'}
        evaluations.append({'step':e['step'],'summary':summary,'checks':v.get('phase1_component_checks'),'pass':v.get('phase1_component_pass')})
    return {'scope':'checkpoint-only actual learning and exposure; no media accessed; index record union is not unique raw publisher content across derived clips',
      'checkpoint_sha256':sha(p),'config':z['config'],'verified_updates':z['step'],'attempts':z['attempts'],'failed_draws_by_role':dict(errors),
      'source_exposure':out,'loss_learning_curves':curves,'independent_development':evaluations}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkpoint',type=Path);p.add_argument('--output',type=Path);a=p.parse_args()
    r=summarize(a.checkpoint);s=json.dumps(r,indent=2,sort_keys=True,allow_nan=False)+'\n'
    if a.output:
        if a.output.exists():raise ValueError('Fresh receipt only')
        a.output.write_text(s)
    else:print(s)
