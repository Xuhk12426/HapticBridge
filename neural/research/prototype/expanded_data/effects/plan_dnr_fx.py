import csv,json,hashlib,io,pathlib,tarfile,collections
ROOT=pathlib.Path(__file__).resolve().parent; BASE=ROOT.parent
pool=json.load(open(ROOT/'fsd_plan.json'))['records']; rights={r['provenance']['original_freesound_id']:r for r in pool if r['split']=='train'}
dm=BASE/'handoff-input/dnr-frozen-metadata'
frozen=json.load(open(dm/'candidate.json')); frozen_scenes={(r['split'],r['scene']) for r in frozen['scenes']}
hf=json.load(open(dm/'hf-pinned-metadata.json')); assert hf['sha']=='24b089134ed926a364e4d165c47938cc76afbbd1'
pins={r['rfilename']:r for r in hf['siblings']}
tar=dm/'netflix-metadata.tar.gz';assert hashlib.sha256(tar.read_bytes()).hexdigest()=='777202b3c9d12e610c6f0c6567dbf1a0af5e81c7f02f7ccb4d6f8d390cd4fe05'
candidates=[]
with tarfile.open(tar) as t:
 for m in t:
  p=m.name.split('/')
  if len(p)!=5 or p[:3]!=['multi','manifest','train'] or p[4] not in ('sfx_fg.csv','sfx_bg.csv') or (p[2],p[3]) in frozen_scenes:continue
  rows=list(csv.DictReader(io.TextIOWrapper(t.extractfile(m),encoding='utf-8')))
  ids=[pathlib.PurePosixPath(r['file']).stem for r in rows]
  # Every event in the retrieved stem must have qualified source-level physical/nonmusic evidence.
  if not rows or not all(i in rights for i in ids):continue
  spans=[(int(r['start_sample']),int(r['start_sample'])+int(r['length_sample'])) for r in rows]
  crops=[]
  for idx,(start,end) in enumerate(spans):
   # Preserve every exclusive segment; trim by overlap rather than isolating arbitrary short 200ms crops.
   remaining=[(start,end)]
   for j,(lo,hi) in enumerate(spans):
    if idx==j:continue
    new=[]
    for a,b in remaining:
     if lo>=b or hi<=a:new.append((a,b))
     else:
      if lo>a:new.append((a,min(lo,b)))
      if hi<b:new.append((max(hi,a),b))
    remaining=new
   for a,b in remaining:
    if b-a<4800:continue # minimum 100ms original source interval; excludes mostly overlap remnants, not fixed training crop.
    source=rights[ids[idx]]
    crops.append({'id':f'dnr-fx-{p[3]}-{p[4][:-4]}-{idx}-{a}-{b}','role':'effects','family':source['family'],'split':'train',
      'rights':source['rights'],'category':source['category'],'start':a,'end':b,'provenance':dict(source['provenance'],dnr_scene=p[3],dnr_split='train',dnr_stem=p[4][:-4],source_start_sample_48k=int(rows[idx]['segment_start_sample'])+a-start)})
  if not crops:continue
  path=f'flac/train/{p[3]}/{p[4][:-4]}.flac'; pin=pins[path]
  candidates.append({'scene':p[3],'stem':p[4][:-4],'path':path,'sha256':pin['lfs']['sha256'],'bytes':pin['size'],'source_ids':ids,'crops':crops})
print('eligible actual whole nonmusic stems',len(candidates),'exclusive crops',sum(len(x['crops']) for x in candidates),'families',len({x['family'] for r in candidates for x in r['crops']}),'total MiB',sum(r['bytes'] for r in candidates)/2**20)
# Greedy max new family coverage, all eligible is metadata plan. Initial phase retrieves all eligible
# stems that contribute at least one previously unseen source ID; no fixed tiny cap.
ordered=[];seen=set();remaining=candidates[:]
while remaining:
 r=max(remaining,key=lambda v:(len(set(v['source_ids'])-seen),sum(x['end']-x['start'] for x in v['crops']),v['scene']))
 new=set(r['source_ids'])-seen
 if not new:break
 ordered.append(r);seen.update(r['source_ids']);remaining.remove(r)
print('phase1',len(ordered),'source identities',len(seen),'MiB',sum(r['bytes'] for r in ordered)/2**20,'crops',sum(len(r['crops']) for r in ordered))
(ROOT/'dnr_fx_plan.json').write_text(json.dumps({'records':ordered,'remaining_eligible_same_source_stems':remaining},indent=2))
