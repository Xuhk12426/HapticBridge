"""Acquire bounded, reviewed public individual assets, not protected music.
Recheck pinned blob/file hashes, role and family; no held-out test acquisition.
All media stays in a dedicated workspace, never Git."""
import argparse,concurrent.futures,hashlib,json,os,re,tarfile,time,urllib.request,zipfile
from collections import Counter
from pathlib import Path
from local_guard import Guard,digest,atomic,read
from data import LIBRI,MB,ZIP,EXTRA,asset,audit,download,libri_groups,put,write_manifest

INDEX=Path(__file__).parent/'evidence/semantic/sources.json'
def fetch(root,r):
    rel=Path(r['path'])
    if rel.is_absolute() or '..' in rel.parts:raise ValueError('unsafe input path')
    p=root/rel;p.parent.mkdir(parents=True,exist_ok=True)
    if r['split'] not in ('train','validation') or not r['proof']:
        raise ValueError('unreviewed source selection')
    if r['label']=='music' and r['license'] not in ('CC0-1.0','PD-US pre-1923 composition and recording','PD-US government performance and pre-1923 composition'):
        raise ValueError('protected or unverified music forbidden')
    kind,expected=r['identity'].split(':')
    def verify(b):
        if kind=='git-blob-sha1':actual=hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
        elif kind in ('md5','sha256','sha1'):actual=hashlib.new(kind,b).hexdigest()
        else:raise ValueError('bad digest')
        if actual!=expected:raise ValueError('source changed: '+r['url'])
    if p.exists():verify(p.read_bytes())
    else:
        cap=r.get('size_limit',r.get('size',10_000_000))
        for attempt in range(2):
            try:
                with urllib.request.urlopen(r['url'],timeout=35) as response:b=response.read(cap+1)
                if len(b)>cap:raise ValueError('download cap')
                verify(b);put(p,b);break
            except Exception:
                if attempt:raise
                time.sleep(.5)
    return dict(asset(p,r['group'].split(':')[0],r['url'],r['revision'],r['license'],r['label'],
                     r['group'],r['split'],credit=r['proof']),source_identity=r['identity'])

def speech(root,g):
    # Authentic read English, speaker/project/book disjoint; no FSDD shortcut.
    expected,cap=LIBRI['dev-clean'];archive=root/'dev-clean.tar.gz'
    download(g,'https://openslr.trmal.net/resources/12/dev-clean.tar.gz',archive,expected,cap)
    dest=root/'speech';dest.mkdir(exist_ok=True)
    groups={};counts=Counter()
    with tarfile.open(archive,'r|gz') as z:
        for m in z:
            if m.name=='LibriSpeech/CHAPTERS.TXT':
                groups.update(libri_groups(z.extractfile(m).read().decode().splitlines(),'dev-clean'))
            if not m.isfile() or not re.fullmatch(r'LibriSpeech/dev-clean/\d+/\d+/\d+-\d+-\d+\.flac',m.name):continue
            name=Path(m.name).name;speaker=name.split('-')[0];group=groups[speaker]
            split={8:'validation',9:'test'}.get(int(hashlib.sha256(group.encode()).hexdigest(),16)%10,'train')
            if split=='test' or counts[speaker]>=8 or not 0<m.size<3*MB:continue
            g.reserve(m.size+4096);p=dest/name;put(p,z.extractfile(m).read());counts[speaker]+=1
            yield asset(p,'LibriSpeech','https://www.openslr.org/resources/12/dev-clean.tar.gz#'+m.name,
                expected,'CC-BY-4.0','dialogue','LibriSpeech:'+group,split,credit='Panayotov et al.',speaker=speaker)

def rubber(root,g):
    # Original CC0 effect archive already independently reviewed in DATA.md.
    # Only physically meaningful filenames, not UI/jingle/ambiguous/vocal assets.
    for source in ('rubber','100-CC0-wood-metal-SFX','sfx_100_v2'):
        url,sha,license,_=(ZIP|EXTRA)[source]
        archive=root/(source+'.zip');download(g,url,archive,sha,25*MB)
        dest=root/source;dest.mkdir(exist_ok=True)
        with zipfile.ZipFile(archive) as z:
            if sum(i.file_size for i in z.infolist())>60*MB or z.testzip():raise ValueError('archive integrity')
            for n in sorted(z.namelist()):
                name=Path(n).name
                if not name.endswith('.ogg') or not re.search('impact|foot|explosion|wood|metal|glass|door|water|engine|hit|punch|kick|step|break|rock|steam|splash|crash',name.lower()):continue
                if re.search('weird|misc|bell|other|music|voice',name.lower()):continue
                b=z.read(n);g.reserve(len(b)+4096);p=dest/name;put(p,b)
                yield asset(p,'rubber',url+'#'+n,sha,license,'physical','rubber','train',credit='rubberduck OpenGameArt CC0 packs')

def music_archives(root,g):
    # Creator statements explicitly dedicate these original works to CC0.
    packs=[
      ('junkala','https://git.mikacampo.nl/SocraBros/SocraBros/raw/commit/87e9383f7cffa11184685168fd87e3cba56a4097/assets/sounds/Juhani%20Junkala%20%5BChiptune%20Adventures%5D%20OGG.zip',
       '9c9547e184a6daef0cddf9eff5b8c42b357a9a0d2c8f2b5a01aa95154b85edef','validation',
       'Juhani Junkala original author declaration in bundled INFO.txt',15*MB),
      ('hyak','https://github.com/uncle-sheepsky/hyak-cc0-bgm/releases/download/v1/hyak-cc0-bgm-mp3.zip',
       'e15088c69b73dacdeac5efc3f755f8385218a5455073f8d85b254e57a5bd53be','train',
       'https://github.com/uncle-sheepsky/hyak-cc0-bgm/releases/tag/v1; original code-synth music, supplementary only',40*MB)
    ]
    for name,url,sha,split,proof,cap in packs:
        zpath=root/(name+'.zip');download(g,url,zpath,sha,cap)
        dest=root/name;dest.mkdir(exist_ok=True)
        with zipfile.ZipFile(zpath) as z:
            if sum(i.file_size for i in z.infolist())>60*MB or z.testzip():raise ValueError('music archive integrity')
            if name=='junkala':
                note=z.read('INFO.txt').decode()
                if 'author of this music collection' not in note or 'CC0 creative commons license' not in note:
                    raise ValueError('original author declaration missing')
            for n in sorted(z.namelist()):
                file=Path(n).name
                if name=='hyak' and not re.fullmatch(r'hyak-ep[134567]-[a-z0-9]+\.mp3',file):continue
                if name=='junkala' and not re.fullmatch(r'Juhani Junkala \[Chiptune Adventures\] [1-4]\..+\.ogg',file):continue
                b=z.read(n);g.reserve(len(b)+4096);path=dest/file;put(path,b)
                yield dict(asset(path,name,url+'#'+n,sha,'CC0-1.0','music',name,split,credit=proof),supplementary=name=='hyak')

def main(root,expanded=False):
    root.mkdir(exist_ok=True);g=Guard(root)
    records=read(INDEX)+(read(INDEX.with_name("expanded-sources.json")) if expanded else []);g.reserve(sum(r.get('size_limit',r.get('size',10*MB)) for r in records))
    selected=[];failures=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures=[pool.submit(fetch,root,r) for r in records]
        for r,f in zip(records,futures):
            try:selected.append(f.result())
            except Exception as e:failures.append(dict(url=r['url'],error=str(e)))
    atomic(root/'individual-acquisition.json',dict(acquired=len(selected),failures=failures))
    print('individual sources',len(selected),'failed',len(failures),flush=True)
    # Archive failures do not cause another external unverified acquisition.
    try:selected.extend(rubber(root,g))
    except Exception as e:print('effect archive incomplete',e,flush=True)
    try:selected.extend(speech(root,g))
    except Exception as e:print('speech archive incomplete',e,flush=True)
    try:selected.extend(music_archives(root,g))
    except Exception as e:print('music archive incomplete',e,flush=True)
    rows=list(audit(selected,g));write_manifest(root,rows)
    print('eligible',Counter((r['split'],r['label']) for r in rows if not r.get('reasons')),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--expanded',action='store_true');a=p.parse_args();main(a.root.resolve(),a.expanded)
