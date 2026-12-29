"""Recover previously audited original assets after a temporary workspace reset.
Only the pinned, reviewed assets in evidence/teacher/corpus.jsonl.gz are eligible.
No new audio sources, no protected music, no broad archive extraction.
"""
import argparse
import collections
import concurrent.futures
import gzip
import hashlib
import json
from pathlib import Path
import tarfile
import urllib.request
import zipfile

INDEX=Path(__file__).parent/'evidence/teacher/corpus.jsonl.gz'
def restore(out,direct_only=False,workers=8):
    out=out.resolve();out.mkdir(exist_ok=True,parents=True)
    rows=[json.loads(l) for l in gzip.open(INDEX,'rt')]
    eligible=[r for r in rows if r['eligible'] and not r['reasons']
        and not r.get('ambiguous_isolated')
        and (r['label']!='music' or r['license']=='CC0-1.0')]
    if direct_only:
        eligible=[r for r in eligible if '#' not in r['origin'] and r['group']!='bigsoundbank']
    groups=collections.defaultdict(list)
    for r in eligible:groups[r['origin'].split('#')[0]].append(r)
    def acquire(item):
        url,rs=item;done=[]
        def save(r,b):
            if hashlib.sha256(b).hexdigest()!=r['sha256']:raise ValueError('entry hash mismatch')
            p=out/(r['sha256']+Path(r['path']).suffix);p.write_bytes(b)
            done.append(dict(r,path=str(p)))
        try:
            archive='#' in rs[0]['origin']
            if archive and url=='https://www.openslr.org/resources/12/dev-clean.tar.gz':
                url='https://openslr.trmal.net/resources/12/dev-clean.tar.gz'
            missing=[]
            for r in rs:
                p=out/(r['sha256']+Path(r['path']).suffix)
                if p.exists() and hashlib.sha256(p.read_bytes()).hexdigest()==r['sha256']:
                    done.append(dict(r,path=str(p)))
                else:missing.append(r)
            if not missing:return done,None
            cap=(500 if archive else 32)*1024*1024
            part=out/('archive-'+hashlib.sha256(url.encode()).hexdigest())
            with urllib.request.urlopen(url,timeout=90) as f,part.open('wb') as w:
                h=hashlib.sha256();size=0
                while b:=f.read(1024*1024):
                    size+=len(b)
                    if size>cap:raise ValueError('download cap')
                    h.update(b);w.write(b)
            if archive:
                if h.hexdigest()!=rs[0]['version']:raise ValueError('archive hash mismatch')
                with (tarfile.open(part,'r:gz') if '.tar.gz' in url else zipfile.ZipFile(part)) as z:
                    for r in missing:
                        path=r['origin'].split('#',1)[1]
                        if isinstance(z,tarfile.TarFile):
                            a=z.getmember(path)
                            if not a.isfile() or a.size>32*1024*1024:raise ValueError('member cap')
                            b=z.extractfile(a).read()
                        else:
                            a=z.getinfo(path)
                            if a.file_size>32*1024*1024:raise ValueError('member cap')
                            b=z.read(a)
                        save(r,b)
            else:
                for r in missing:save(r,part.read_bytes())
            part.unlink()
            return done,None
        except Exception as e:return done,dict(url=url,error=str(e))
    recovered=[];failed=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for got,err in pool.map(acquire,groups.items()):
            recovered.extend(got)
            if err:failed.append(err)
    recovered.sort(key=lambda r:r['sha256'])
    (out/'manifest.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in recovered))
    (out/'restore-report.json').write_text(json.dumps(dict(eligible=len(eligible),recovered=len(recovered),failed=failed),indent=2))
    print(len(recovered),'of',len(eligible),'verified;',len(failed),'failures')
    if failed:raise SystemExit(1)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('out',type=Path);p.add_argument('--direct-only',action='store_true');p.add_argument('--workers',type=int,default=8);a=p.parse_args();restore(a.out,a.direct_only,a.workers)
