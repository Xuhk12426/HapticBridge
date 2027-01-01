#!/usr/bin/env python3
"""New train-only official DnR speech intervals acquired after Phase1 freeze."""
import argparse,hashlib,json,sys
from collections import Counter
from pathlib import Path
EXPECTED_FINAL='23fb12d4a3b9f5e1b41c424fcac848c7515f43a672a15ad998dfe40446e713c1'
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def write_once(path,j):
    raw=(json.dumps(j,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
    if path.exists():
        if path.read_bytes()!=raw:raise ValueError('Frozen output differs')
    else:
        with path.open('xb') as f:f.write(raw)
def raw_source(r):
    pr=r.get('provenance',{})
    if isinstance(pr,str):
        try:pr=json.loads(pr)
        except ValueError:return None
    if isinstance(pr,dict):
        out=pr.get('source_path') or pr.get('upstream_source_path')
        if out:return out
        sub=pr.get('provenance')
        if isinstance(sub,dict):return raw_source({'provenance':sub})
    return None
def interval(r):return (r.get('source_start_sample',0),r.get('source_end_sample',r.get('samples',r.get('frames',0))))
def main():
    a=argparse.ArgumentParser();a.add_argument('--repo',type=Path,required=True);a.add_argument('--first-dir',type=Path,required=True);a.add_argument('--first-config',type=Path,required=True);a.add_argument('--final',type=Path,required=True);a.add_argument('--out',type=Path,required=True);a.add_argument('--receipt',type=Path,required=True);p=a.parse_args()
    sys.path.insert(0,str(p.repo.resolve()/'neural/research/prototype'))
    from on_demand_curriculum import SourceBank
    if sha(p.final)!=EXPECTED_FINAL:raise ValueError('Final independent speech index mismatch')
    old_paths=[p.first_dir/(n+'.json') for n in ('dnr-speech','effects','legacy','libri','music')]
    old_hashes=[sha(x) for x in old_paths];config=json.load(open(p.first_config))
    if old_hashes!=config['index_sha256']:raise ValueError('Exact ordered five frozen index inputs mismatch')
    old=SourceBank.from_indexes(old_paths);all_old=[r for x in old_paths for r in json.load(open(x))['records']]
    id_set={r['id'] for r in all_old};raw_set={x for r in all_old if (x:=raw_source(r))}
    pcm_set={r['qa']['pcm_s32le_sha256'] for r in all_old if isinstance(r.get('qa'),dict) and r['qa'].get('pcm_s32le_sha256')}
    assets={}
    for r in all_old:assets.setdefault(r['sha256'],[]).append(interval(r))
    final=json.load(open(p.final));rows=[];denied=Counter()
    for r in final['records']:
        if r['split']!='train':denied['not_train']+=1;continue
        if r['id'] in id_set:denied['existing_id']+=1;continue
        source=raw_source(r)
        if not source:raise ValueError('Missing attributed original source')
        if source in raw_set:denied['existing_attributed_recording']+=1;continue
        start,end=interval(r)
        if not 0<=start<end<=r['samples']:raise ValueError('Invalid source interval')
        if any(start<b and end>a for a,b in assets.get(r['sha256'],[])):denied['existing_asset_interval']+=1;continue
        if r['qa']['pcm_s32le_sha256'] in pcm_set:denied['existing_decoded_pcm']+=1;continue
        rows.append(r)
    if not rows:raise ValueError('No new independent recordings')
    output={'scope':'train-only delta; never modify first five-index snapshot or held-out/VCTK panels','records':rows,'final_index_sha256':EXPECTED_FINAL,'first_index_sha256':old_hashes,'excluded':dict(denied)}
    write_once(p.out,output)
    merged=SourceBank.from_indexes(old_paths+[p.out]);before=old.census();after=merged.census()
    if any(before[k]!=after[k] for k in before if not k.startswith('train/')):raise ValueError('Delta altered dev/reserve/test census')
    oldtrain={r.id for r in old.rows if r.split=='train'}
    if any(merged.by_id[r.id].split!='train' for r in merged.rows if r.id not in old.by_id):raise ValueError('Added nontraining source')
    receipt={'scope':output['scope'],'delta_index_sha256':sha(p.out),'delta_records':len(rows),'delta_parent_stems':len({r['sha256'] for r in rows}),'delta_primary_speaker_families':len({r['family'] for r in rows}),'delta_original_interval_seconds':sum((r['source_end_sample']-r['source_start_sample'])/r['sample_rate'] for r in rows),'excluded':dict(denied),'before_train_speech':before['train/speech'],'after_train_speech':after['train/speech'],'added_sampling_family_components':after['train/speech']['sampling_family_components']-before['train/speech']['sampling_family_components'],'all_old_partition_census_unchanged_except_train_speech':all(before[k]==after[k] for k in before if k!='train/speech'),'source_bank_cross_partition_closure':'PASS all five frozen indices plus delta; no overlap across train/dev/reserve/test','known_old_recording_identity_check':'ID/upstream source path/raw asset interval/available decoded PCM; multiple independent utterances in existing train families allowed'}
    if not receipt['all_old_partition_census_unchanged_except_train_speech']:raise ValueError('Unexpected census change')
    write_once(p.receipt,receipt);print(json.dumps(receipt,indent=2))
if __name__=='__main__':main()
