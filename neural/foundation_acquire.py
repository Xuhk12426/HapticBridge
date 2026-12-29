"""Bound the feasibility corpus; reuse already audited effects, then select
authentic speech from pinned dev-clean. No downloaded music or test audio
opened for experiments. Not the production acquisition campaign."""
import argparse, hashlib, json, re, tarfile
from collections import Counter
from pathlib import Path
from data import LIBRI, MB, asset, audit, download, libri_groups, put, write_manifest
from local_guard import Guard, digest, read

def main(root):
    g=Guard(root);g.check()
    existing=next((p for p in (root/'manifest.new',root/'foundation-effects-audited.jsonl',root/'manifest.jsonl') if p.is_file()),None)
    if existing is None:raise ValueError('prepare or restore an audited effects manifest first')
    # Preserve only complete audited records from an interrupted prepare; all
    # selected source hashes must still match. Never promote a partial file.
    original=[]
    for l in existing.read_text().splitlines():
        try:r=json.loads(l)
        except json.JSONDecodeError:continue
        if r.get('label') not in ('effect','environment') or r.get('split')!='train' or not r.get('eligible') or r.get('reasons'):continue
        if digest(Path(r['path']))!=r['sha256']:raise ValueError('effect bytes changed')
        original.append(r)
    corpus=Path(__file__).parent/'evidence/foundation/corpus.json'
    if corpus.exists():
        wanted=[r['sha256'] for r in read(corpus) if r['label'] in ('effect','environment')]
        available={r['sha256']:r for r in original}
        if not set(wanted)<=available.keys():raise ValueError('missing pinned effects')
        original=[available[k] for k in wanted]
    if len(original)<20:raise ValueError('too few screened effects')
    if len({r['group'] for r in original})<2:raise ValueError('need multiple packs')
    pinned=read(Path(__file__).parent/'evidence/attainable/sources.json')
    target={r['origin'].split('#')[1] for r in pinned if r['source']=='LibriSpeech'}
    expected,cap=LIBRI['dev-clean'];url='https://us.openslr.org/resources/12/dev-clean.tar.gz'
    archive=root/'dev-clean.tar.gz';download(g,url,archive,expected,cap)
    dest=root/'foundation-speech';dest.mkdir(exist_ok=True)
    counts=Counter();groups={}
    def speech():
        with tarfile.open(archive,'r|gz') as z:
            for m in z:
                g.check()
                if m.name=='LibriSpeech/CHAPTERS.TXT':
                    groups.update(libri_groups(z.extractfile(m).read().decode().splitlines(),'dev-clean'))
                if not m.isfile() or not re.fullmatch(r'LibriSpeech/dev-clean/\d+/\d+/\d+-\d+-\d+\.flac',m.name):continue
                name=Path(m.name).name;speaker=name.split('-')[0];group=groups[speaker]
                split={8:'validation',9:'test'}.get(int(hashlib.sha256(group.encode()).hexdigest(),16)%10,'train')
                if split=='test' or split=='validation' and m.name not in target:continue
                if split=='train' and counts[speaker]>=4:continue
                if not 0<m.size<2*MB:continue
                g.reserve(m.size+8192);p=dest/name;put(p,z.extractfile(m).read())
                counts[speaker]+=1
                yield asset(p,'LibriSpeech',url+'#'+m.name,expected,'CC-BY-4.0','dialogue','LibriSpeech:'+group,split,credit='Panayotov et al.',speaker=speaker)
    # Existing rows were independently screened in the first prepare. Recheck
    # speech as a separate role; downstream exact partition checks are mandatory.
    voices=list(audit(speech(),g))
    manifest=[*original,*voices]
    if corpus.exists():
        pinned_rows=read(corpus)
        if [{k:r[k] for k in pinned_rows[0]} for r in manifest]!=pinned_rows:
            raise ValueError('bounded corpus differs from recorded experiment')
    names={r['sha256'] for r in manifest if r['split']=='validation'}
    if not {r['sha256'] for r in pinned if r['source']=='LibriSpeech'}<=names:
        raise ValueError('missing frozen validation voices')
    # Preserve incoming partial file rather than overwrite the only record.
    if existing.name=='manifest.new':existing.rename(root/'foundation-effects-audited.jsonl')
    write_manifest(root,manifest)
    print('selected',len(original),'effects/environment',len(voices),'speech',len(counts),'readers')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);main(p.parse_args().root.resolve())
