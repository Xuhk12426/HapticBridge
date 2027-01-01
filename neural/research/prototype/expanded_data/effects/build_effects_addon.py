#!/usr/bin/env python3
"""Build train-only additional records without re-exposing original recordings in prior indexes."""
import argparse,collections,hashlib,json,pathlib,re,sys
p=argparse.ArgumentParser()
p.add_argument('snapshot',type=pathlib.Path);p.add_argument('output',type=pathlib.Path)
p.add_argument('--base-index',type=pathlib.Path,action='append',required=True)
p.add_argument('--prototype-dir',type=pathlib.Path,required=True)
a=p.parse_args()
assert not a.output.exists()
sys.path.insert(0,str(a.prototype_dir))
from on_demand_curriculum import SourceBank,canonical_family
def records(path):return json.loads(path.read_bytes())['records']
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def split(r):return {'validation':'dev','val':'dev'}.get(r['split'],r['split'])
def families(r):
 values=r.get('families',r.get('family',[]));values=[values] if isinstance(values,str) else list(values)
 aliases=r.get('source_family_alias',r.get('family_aliases',[]));aliases=[aliases] if isinstance(aliases,str) else list(aliases)
 return {canonical_family(x) for x in values+aliases}
def raw_hashes(r):
 pv=r.get('provenance',{});pv=json.loads(pv) if isinstance(pv,str) else pv
 out=set()
 for obj in (r,pv):
  for key in ('sha256','parent_sha256','publisher_sha256','source_sha256','audio_sha256','full_fsd_clip_sha256','event_crop_sha256','dnr_stem_sha256'):
   val=obj.get(key)
   if isinstance(val,str) and re.fullmatch('[0-9a-f]{64}',val):out.add(val)
 return out
def original_ids(r):
 pv=r.get('provenance',{});pv=json.loads(pv) if isinstance(pv,str) else pv
 out=set()
 for obj in (r,pv):
  for key in ('fsd_clip_id','original_freesound_id','freesound_id'):
   val=obj.get(key)
   if val is not None and str(val).isdigit():out.add('freesound:'+str(val))
  for key in ('freesound_source_page','source_page','source_url'):
   val=obj.get(key)
   if isinstance(val,str):
    m=re.search(r'freesound\.org/(?:people/[^/]+/sounds|s)/([0-9]+)',val)
    if m:out.add('freesound:'+m[1])
 if r['id'].startswith('fsd:'):out.add('freesound:'+r['id'].removeprefix('fsd:'))
 if r['id'].startswith('meta-oculus:'):out.add(r['id'])
 return out
base_rows=[r for f in a.base_index for r in records(f)]
base_ids={r['id'] for r in base_rows};base_raw=set.union(*(raw_hashes(r) for r in base_rows))
base_original=set.union(*(original_ids(r) for r in base_rows));base_held=set.union(*(families(r) for r in base_rows if split(r)!='train'))
base_train_families=set.union(*(families(r) for r in base_rows if split(r)=='train'))
base=SourceBank.from_indexes(a.base_index)
assert base.decode_count==0 and not base.verified_raw
exclusions=collections.Counter();excluded_ids=collections.defaultdict(list)
kept=[];new_raw=set();new_orig=set();new_ids=set()
for r in records(a.snapshot):
 flags=[]
 if split(r)!='train':flags.append('nontrain')
 if r['id'] in base_ids:flags.append('existing_id')
 rh=raw_hashes(r);oi=original_ids(r)
 if rh&base_raw:flags.append('base_raw_or_parent_digest')
 if oi&base_original:flags.append('base_original_recording')
 if families(r)&base_held:flags.append('held_family')
 if r['id'] in new_ids or rh&new_raw or oi&new_orig:flags.append('addon_duplicate')
 if flags:
  for f in flags:exclusions[f]+=1;excluded_ids[f].append(r['id'])
  continue
 kept.append(r);new_ids.add(r['id']);new_raw.update(rh);new_orig.update(oi)
assert kept and all(split(r)=='train' for r in kept)
cats=collections.Counter(r.get('category','unknown') for r in kept)
addon_families=set.union(*(families(r) for r in kept))
receipt={'base_indexes':[{ 'name':f.name,'sha256':sha(f)} for f in a.base_index], 'candidate_snapshot_sha256':sha(a.snapshot),
'base_source_rows':len(base_rows),'base_census':base.census(),'additive_rows':len(kept),'additive_recording_identities':len(new_orig),'additive_seconds':sum(r['samples']/r['sample_rate'] for r in kept),'additive_families':len(addon_families),'additional_family_keys_not_in_base_train':len(addon_families-base_train_families),'train_uploader_keys_in_addon':len({f for f in addon_families if f.startswith('fsd-uploader:')}),'new_train_uploader_keys_not_in_base':len({f for f in addon_families-base_train_families if f.startswith('fsd-uploader:')}),
'categories':dict(cats),'exclusion_overlapping_reasons':dict(exclusions),'excluded_ids_by_reason':dict(excluded_ids)}
a.output.write_text(json.dumps({'records':kept,'receipt':receipt},indent=2))
combined=SourceBank.from_indexes([*a.base_index,a.output]);assert combined.decode_count==0 and not combined.verified_raw and len(combined.rows)==len(base.rows)+len(kept)
assert combined.census()['dev/effects']==base.census()['dev/effects']
summary=receipt|{'combined_census':combined.census(),'loader_metadata_only':True,'decode_count':combined.decode_count,'verified_raw_count':len(combined.verified_raw),'index_sha256':sha(a.output)}
summary.pop('excluded_ids_by_reason')
print(json.dumps(summary,indent=2))
