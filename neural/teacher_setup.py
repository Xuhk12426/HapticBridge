"""Fetch only pinned, licensed model weights/configuration, never any audio.
Source repos are separately pinned in TEACHER.md. This helper does not train
or install anything. Weights remain in the caller's private research folder.
"""
import argparse,hashlib,urllib.request
from pathlib import Path
SOURCES={
 'dbs':('JusperLee/DBS-TIGER-DnR','22da7d4cd3ea63f9365181008bff1c0d2ab6fb2b',{'model.safetensors':(4111836,'3d8205743f2a6f5a6704f5d4104d7cf5bf7bf02dab2fd728da31f4c69225cadb'),'config.json':(957,'c7f7893323e78f9b99747a13090558a13c4f4b77383a38acb9979709fd04d1d8')}),
 'tiger':('JusperLee/TIGER-DnR','b7a59560bbca10febbcd46fb01600f868e587f57',{'model.safetensors':(17130568,'dd1c696e72f6adea0085ef1af640882a8260519ad666422835e387a5b4abdd2a'),'config.json':(250,'ba9d2f833bf2f3a5855a35d0ccd11c786f6b92f1a482d84404bc4673edb29b54')}),
}
def fetch(kind,root):
    repo,rev,files=SOURCES[kind];folder=root/kind;folder.mkdir(parents=True,exist_ok=True)
    for name,(size,sha) in files.items():
        dest=folder/name
        if dest.is_file() and dest.stat().st_size==size and hashlib.sha256(dest.read_bytes()).hexdigest()==sha:continue
        with urllib.request.urlopen(f'https://huggingface.co/{repo}/resolve/{rev}/{name}',timeout=120) as r:b=r.read(size+1)
        if len(b)!=size or hashlib.sha256(b).hexdigest()!=sha:raise ValueError('teacher identity mismatch')
        temp=dest.with_suffix('.new');temp.write_bytes(b);temp.replace(dest)
    print(kind,'verified pinned Apache-2.0 weights and config')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--kind',choices=('dbs','tiger','both'),default='both');a=p.parse_args()
    for k in SOURCES if a.kind=='both' else (a.kind,):fetch(k,a.root.resolve())
