"""Add individually pinned public game effects and recorded dialogue to
the previous audited corpus. No protected music or complete games fetched."""
import argparse,json,concurrent.futures
from pathlib import Path
from semantic_acquire import fetch
from data import audit,write_manifest
from local_guard import Guard,atomic,digest

def acquire(base,extra,out):
    old=[json.loads(l) for l in (base/'manifest.jsonl').open()]
    ok=[r for r in old if not r['reasons'] and r['eligible']]
    if any(digest(Path(r['path']))!=r['sha256'] for r in ok):raise ValueError('base identity changed')
    rest=[r for r in old if r not in ok]
    extra.mkdir(exist_ok=True);out.mkdir(exist_ok=True)
    new=json.loads((Path(__file__).parent/'evidence/semantic/teacher-sources.json').read_text())
    rows=[];bad=[];Guard(extra).reserve(sum(r['size'] for r in new))
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for r,f in zip(new,[pool.submit(fetch,extra,r) for r in new]):
            try:rows.append(f.result())
            except Exception as e:bad.append(dict(path=r['path'],error=str(e)))
    combined=list(audit(ok+rows,Guard(out)))+rest;write_manifest(out,combined)
    atomic(out/'acquisition.json',dict(requested=len(new),acquired=len(rows),failures=bad))
    if bad:raise ValueError('incomplete acquisition; review report')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('base','extra','out'):p.add_argument(k,type=Path)
    a=p.parse_args();acquire(a.base.resolve(),a.extra.resolve(),a.out.resolve())
