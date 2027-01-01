#!/usr/bin/env python3
"""Private snapshot shards: separate train and sealed dev; deterministic source paths."""
import argparse,hashlib,json,pathlib,tarfile
ROOT=pathlib.Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('index',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);a=p.parse_args()
assert not a.output.exists(),a.output
a.output.mkdir(mode=0o700)
index=json.loads(a.index.read_bytes()); lim=270*1024**2
files={s:[] for s in ('train','dev','test','reserve','provenance')}
for r in index['records']:
 q=pathlib.Path(r['path']);rel=q.relative_to(ROOT)
 assert hashlib.sha256(q.read_bytes()).hexdigest()==r['sha256']
 files[r['split']].append((q,str(rel)))
 pv=r['provenance']
 if r['id'].startswith('meta-oculus:'):
  source=ROOT/'raw'/'meta'/pathlib.Path(pv['git_path']).name
  assert hashlib.sha256(source.read_bytes()).hexdigest()==pv['source_sha256']
  files[r['split']].append((source,str(source.relative_to(ROOT))))
 if r['id'].startswith('dnr-fx-'):
  source=ROOT/'raw'/'dnr_fx'/f"{pv['dnr_scene']}-{pv['dnr_stem']}.flac"
  # The actual raw stem uses a scene-qualified filename; find exact hash match if needed.
  if not source.is_file():
   matches=[q for q in (ROOT/'raw'/'dnr_fx').rglob('*.flac') if q.stat().st_size==pv['dnr_stem_bytes'] and hashlib.sha256(q.read_bytes()).hexdigest()==pv['dnr_stem_sha256']]
   assert len(matches)==1,pv['dnr_stem_path']
   source=matches[0]
  assert hashlib.sha256(source.read_bytes()).hexdigest()==pv['dnr_stem_sha256']
  files[r['split']].append((source,str(source.relative_to(ROOT))))
# Metadata-only reproducibility archive; no data path keys inserted into Git.
for q in ROOT.glob('*.py'):files['provenance'].append((q,q.name))
for n in ('fsd_plan.json','dnr_fx_plan.json','meta_plan.json','README-acquisition.md'):
 q=ROOT/n;files['provenance'].append((q,n))
for q in (ROOT/'meta').glob('*'):
 if q.name in {'range.bin','range_headers.txt'}:continue
 if q.is_file():files['provenance'].append((q,str(q.relative_to(ROOT))))
files['provenance'].append((a.index,'snapshot.json'))
receipt=[]
for split,entries in files.items():
 groups=[[]];sz=0;seen=set()
 for q,name in sorted(entries,key=lambda e:e[1]):
  if name in seen:continue
  seen.add(name); n=q.stat().st_size; assert n<lim
  if sz+n>lim:groups.append([]);sz=0
  groups[-1].append((q,name));sz+=n
 for i,group in enumerate(groups,1):
  if not group:continue
  out=a.output/f'hb-effects-expansion-{a.index.stem}-{split}-{i:02d}.tar.gz'
  with tarfile.open(out,'w:gz',compresslevel=1) as t:
   for q,name in group:
    t.add(q,arcname=name,recursive=False)
  out.chmod(0o600);assert out.stat().st_size<300*1024**2
  with tarfile.open(out) as t:
   members=t.getmembers();assert [m.name for m in members]==[name for q,name in group]
   for m,(q,name) in zip(members,group):
    assert m.isfile() and m.size==q.stat().st_size
    h=hashlib.sha256(t.extractfile(m).read()).hexdigest();assert h==hashlib.sha256(q.read_bytes()).hexdigest()
  receipt.append({'filename':str(out),'split':split,'files':len(group),'size_bytes':out.stat().st_size,'sha256':hashlib.sha256(out.read_bytes()).hexdigest()})
  print(receipt[-1],flush=True)
(a.output/'archive-receipt.json').write_text(json.dumps({'index_sha256':hashlib.sha256(a.index.read_bytes()).hexdigest(),'archives':receipt},indent=2)); (a.output/'archive-receipt.json').chmod(0o600)
