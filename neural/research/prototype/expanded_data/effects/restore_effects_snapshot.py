#!/usr/bin/env python3
"""Restore a verified archived effects snapshot in a fresh effects-work directory."""
import argparse,hashlib,json,pathlib,tarfile,wave
p=argparse.ArgumentParser()
p.add_argument('receipt',type=pathlib.Path);p.add_argument('archive_dir',type=pathlib.Path);p.add_argument('destination',type=pathlib.Path)
p.add_argument('--include-dev',action='store_true',help='Unseal development audio only for authorized independent evaluation')
a=p.parse_args()
assert not a.destination.exists(); a.destination.mkdir(mode=0o700,parents=True)
d=json.loads(a.receipt.read_bytes())
for r in d['archives']:
 if r['split'] not in ('train','provenance') and not (a.include_dev and r['split']=='dev'):continue
 file=a.archive_dir/pathlib.Path(r['filename']).name
 assert file.stat().st_size==r['size_bytes']; assert hashlib.sha256(file.read_bytes()).hexdigest()==r['sha256']
 with tarfile.open(file,'r:gz') as t:
  for m in t:
   rel=pathlib.PurePosixPath(m.name)
   assert m.isfile() and not rel.is_absolute() and '..' not in rel.parts
   dest=a.destination/rel; assert not dest.exists()
   dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
   dest.write_bytes(t.extractfile(m).read()); dest.chmod(0o600)
original=a.destination/'snapshot.json'
assert hashlib.sha256(original.read_bytes()).hexdigest()==d['index_sha256']
i=json.loads(original.read_bytes());records=[]
for r in i['records']:
 if r['split']!='train' and not(a.include_dev and r['split']=='dev'):continue
 parts=pathlib.PurePosixPath(r['path']).parts; bank=parts.index('bank')
 local=a.destination.joinpath(*parts[bank:]).resolve()
 assert local.is_relative_to(a.destination.resolve()) and local.is_file()
 assert hashlib.sha256(local.read_bytes()).hexdigest()==r['sha256']
 with wave.open(str(local),'rb') as w:
  assert (w.getnframes(),w.getframerate(),w.getnchannels())==(r['samples'],r['sample_rate'],r['channels'])
 records.append(dict(r,path=str(local)))
restored=a.destination/'restored-index.json'
restored.write_text(json.dumps({'records':records,'source_snapshot_sha256':d['index_sha256'],'dev_unsealed':a.include_dev},indent=2));restored.chmod(0o600)
print('restored',len(records),'records',restored)
