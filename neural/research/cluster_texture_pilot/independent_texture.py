"""Fixed material extension, never fit on these IDs or on prior holdouts."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

from prepare_texture_subset import prepare

MATERIALS = {9:'Birch',39:'Basalt',59:'Paper phenol',69:'Lead',79:'Linoleum',
             89:'Wool felt',109:'Georgette'}
CONDITIONS = ('0_20_500_0','0_20_500_1','90_60_1000_0')


def extension(root,fetch):
    doc = prepare(root)
    repo, rev = doc['repo'], doc['revision']
    base = f'https://huggingface.co/datasets/{repo}/resolve/{rev}/'
    api = f'https://huggingface.co/api/datasets/{repo}/tree/{rev}/'
    rows = [r for r in doc['scenes'] if r['split']=='development']
    if set(MATERIALS) & {r['texture_id'] for r in doc['scenes']}:
        raise ValueError('Previous material overlap')
    def group(k):
        records = []
        for modality,ext in [('audio','flac'),('accel','parquet')]:
            folder = f'sensor_data/{modality}/{k}'
            with urlopen(api+folder,timeout=45) as f:
                listing = {r['path']:r for r in json.load(f)}
            for i,cond in enumerate(CONDITIONS):
                key = f'{k}_{cond}'
                path = f'{folder}/{key}.{ext}'
                info = listing[path]
                n = info['size']
                if not 0<n<10_000_000 or info['lfs']['size']!=n:
                    raise ValueError('Unexpected object size')
                dest=root/path
                if fetch and not dest.exists():
                    with urlopen(base+path,timeout=45) as f:
                        data=f.read(n+1)
                else:
                    data=dest.read_bytes()
                digest=hashlib.sha256(data).hexdigest()
                if len(data)!=n or digest!=info['lfs']['oid']:
                    raise ValueError('Source digest mismatch')
                if not dest.exists():
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    dest.write_bytes(data)
                if modality=='audio':
                    records.append(dict(texture_id=k,material=MATERIALS[k],key=key,
                                        split='holdout',files={},sha256={}))
                records[i]['files'][modality]=path
                records[i]['sha256'][modality]=digest
        return records
    with ThreadPoolExecutor(3) as pool:
        for group_rows in pool.map(group,MATERIALS):
            rows.extend(group_rows)
    return rows


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('--fetch',action='store_true')
    args=parser.parse_args()
    rows=extension(args.root,args.fetch)
    print(json.dumps([r for r in rows if r['split']=='holdout'],indent=2))
