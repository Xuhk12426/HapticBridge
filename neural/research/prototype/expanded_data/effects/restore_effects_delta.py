#!/usr/bin/env python3
"""Add an exact delta archive to an already validated first snapshot."""
import argparse,hashlib,json,pathlib,tarfile,wave
p=argparse.ArgumentParser();p.add_argument('receipt',type=pathlib.Path);p.add_argument('archive_dir',type=pathlib.Path);p.add_argument('destination',type=pathlib.Path);p.add_argument('--include-dev',action='store_true');a=p.parse_args()
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
d=json.loads(a.receipt.read_bytes());first=a.destination/'snapshot.json'
assert d['prior_index_sha256']==digest(first),'base snapshot differs'
assert a.destination.is_dir()
for r in d['archives']:
 if r['split'] not in ('train','provenance') and not (a.include_dev and r['split']=='dev'):continue
 f=a.archive_dir/pathlib.Path(r['filename']).name
 assert f.stat().st_size==r['size_bytes'] and digest(f)==r['sha256']
 with tarfile.open(f,'r:gz') as t:
  for m in t:
   rel=pathlib.PurePosixPath(m.name);assert m.isfile() and not rel.is_absolute() and '..' not in rel.parts
   if r['split']=='provenance':
    dest=a.destination/'delta-provenance'/rel
   else:dest=a.destination/rel
   b=t.extractfile(m).read()
   if dest.exists():assert digest(dest)==hashlib.sha256(b).hexdigest(),dest
   else:dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True);dest.write_bytes(b);dest.chmod(0o600)
new=a.destination/'delta-provenance/snapshot.json';assert digest(new)==d['index_sha256']
records=[]
for r in json.loads(new.read_bytes())['records']:
 if r['split']!='train' and not(a.include_dev and r['split']=='dev'):continue
 parts=pathlib.PurePosixPath(r['path']).parts;bank=parts.index('bank');local=a.destination.joinpath(*parts[bank:]).resolve()
 assert local.is_relative_to(a.destination.resolve()) and digest(local)==r['sha256']
 with wave.open(str(local),'rb') as w:assert (w.getnframes(),w.getframerate(),w.getnchannels())==(r['samples'],r['sample_rate'],r['channels'])
 records.append(dict(r,path=str(local)))
out=a.destination/'restored-expanded-index.json';assert not out.exists();out.write_text(json.dumps({'records':records,'source_snapshot_sha256':d['index_sha256'],'dev_unsealed':a.include_dev},indent=2));out.chmod(0o600);print('expanded restored',len(records),out)
