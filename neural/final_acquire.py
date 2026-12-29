"""Reproduce the expanded semantic campaign using only individually pinned audio.
The base and additional roots are preserved separately; manifests reference original
bytes, not an additional dataset copy. All assets/checkpoints stay outside Git.
"""
import argparse, concurrent.futures, json
from pathlib import Path
from collections import Counter
from data import audit, write_manifest
from local_guard import Guard, atomic, digest
from semantic_acquire import fetch

INDEX=Path(__file__).parent/'evidence/semantic/final-sources.json'

def run(base,extra,out):
    if len({base,extra,out}) != 3 or any(root in other.parents for root in (base,extra,out) for other in (base,extra,out) if root!=other):
        raise ValueError('use distinct, non-nested roots')
    old=[json.loads(l) for l in (base/'manifest.jsonl').open()]
    if not old:raise ValueError('empty audited base corpus')
    active=[r for r in old if r.get('eligible') and not r['reasons'] and r['split'] in ('train','validation')]
    if any(digest(Path(r['path']))!=r['sha256'] for r in active):
        raise ValueError('base asset changed')
    previous_quarantine=[r for r in old if r not in active]
    out.mkdir(parents=True,exist_ok=True);extra.mkdir(parents=True,exist_ok=True)
    guard=Guard(extra)
    requests=json.loads(INDEX.read_text())
    guard.reserve(sum(r['size'] for r in requests))
    rows=[];failures=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for r,f in zip(requests,[pool.submit(fetch,extra,r) for r in requests]):
            try:
                a=f.result()
                if r.get('category'):
                    a['category']=r['category']
                    if r['label']=='music':
                        a['ambiguous_isolated']=True
                        a['supplementary']=True
                rows.append(a)
            except Exception as e:failures.append(dict(path=r['path'],error=str(e)))
    atomic(out/'acquisition.json',dict(requested=len(requests),acquired=len(rows),failures=failures))
    # Original rows first preserve historical partition ownership. Re-audit
    # decoded identities together so new material cannot leak into held-out families.
    allrows=list(audit(active+rows,Guard(out)))+previous_quarantine
    write_manifest(out,allrows)
    print('eligible',Counter((r['split'],r['label']) for r in allrows if not r.get('reasons')),flush=True)
    return allrows

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('base',type=Path);p.add_argument('extra',type=Path);p.add_argument('out',type=Path)
    a=p.parse_args();run(a.base.resolve(),a.extra.resolve(),a.out.resolve())
