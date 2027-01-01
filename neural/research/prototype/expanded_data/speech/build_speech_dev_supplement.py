#!/usr/bin/env python3
"""Metadata-frozen supplemental LibriSpeech dev-clean panel.
Does not modify first panel or use source audio for candidate selection.
"""
import argparse,gzip,hashlib,json,os,sys,tarfile,re,unicodedata
from pathlib import Path
from collections import Counter
import build_speech_bank as b
MD5='42e2234ba48799c1f50f24a7926300a1'
def norm(s):return re.sub(r'[^a-z0-9]+','',unicodedata.normalize('NFKD',s).casefold())
def table(s):return [list(map(str.strip,l.split('|'))) for l in s.decode().splitlines() if l and not l.startswith(';') and l.split('|')[0].strip().isdigit()]
def main():
    p=argparse.ArgumentParser();p.add_argument('--workdir',type=Path,default=b.ROOT);p.add_argument('--repo',type=Path);a=p.parse_args()
    R=b.ROOT=a.workdir.resolve();repo=b.REPO=(a.repo or R.parent/'HapticBridge').resolve()
    archive=R/'dev-clean.tar.gz'
    if b.digest_file(archive,'md5')!=MD5:raise ValueError('Publisher archive checksum mismatch')
    sha=b.digest_file(archive);members=[]
    with tarfile.open(archive) as t:
        tables={name:table(t.extractfile('LibriSpeech/'+name).read()) for name in ['SPEAKERS.TXT','CHAPTERS.TXT','BOOKS.TXT']}
        for m in t:
            match=re.fullmatch(r'LibriSpeech/dev-clean/(\d+)/(\d+)/(\d+-\d+-\d+).flac',m.name)
            if m.isfile() and match:
                sp,ch,stem=match.groups();assert stem.startswith(sp+'-'+ch+'-');members.append((m.name,int(sp),int(ch),m.size))
    if len(members)!=2703 or len({s for _,s,_,_ in members})!=40:raise ValueError('Unexpected official member or speaker count')
    S={int(r[0]):r for r in tables['SPEAKERS.TXT']}; C={int(r[0]):r for r in tables['CHAPTERS.TXT']};B={int(r[0]):r for r in tables['BOOKS.TXT']}
    def aliases(s,c):
        r=C[c];assert int(r[1])==s
        a={'librispeech-speaker:'+str(s),'librivox-reader:'+norm(S[s][4])}
        if r[4].isdigit() and int(r[4])>0:a.add('librivox-project:'+r[4])
        if r[5].isdigit() and int(r[5])>0:a.add('gutenberg-book:'+r[5])
        if norm(r[7]):a.add('audiobook-title:'+norm(r[7]))
        if r[5].isdigit() and int(r[5]) in B and norm(B[int(r[5])][1]):a.add('audiobook-title:'+norm(B[int(r[5])][1]))
        return a
    def reader_aliases(ss):return set().union(*(aliases(int(r[1]),c) for c,r in C.items() if int(r[1]) in ss))
    _,_,originals,_,_=b.metadata()
    prev=json.load(open(R/'libri_speech_plan.json'));used_sp={int(x) for x in prev['speaker_splits']}
    mls=json.load(gzip.open(repo/'neural/evidence/source-conditioned/mls-acquisition.json.gz','rt'))
    used_sp.update(int(r['group'].split(':')[-1]) for r in mls['rows'] if r.get('group','').split(':')[-1].isdigit())
    # All known official DnR speaker and book/reader families, including
    # original test and frozen representative panel, remain excluded.
    for source in set().union(*originals.values()):
        if '/'+b.LIBRI_CORPUS+'/' in source:
            m=re.fullmatch(r'(\d+)-(\d+)-\d+',Path(source).stem)
            if m:used_sp.add(int(m[1]))
    blocked=reader_aliases(used_sp);choices=[];denied=Counter()
    for member,s,c,n in members:
        a=aliases(s,c);o=a&blocked
        if o:denied.update(x.split(':',1)[0] for x in o);continue
        choices.append({'member':member,'speaker':s,'chapter':c,'publisher_bytes':n,'families':sorted(a)})
    # Connected cluster groups are retained intact; no counting correlated
    # recordings/readers in same book as independent evaluation clusters.
    parent={}
    def find(x):
        parent.setdefault(x,x)
        while x!=parent[x]:parent[x]=parent[parent[x]];x=parent[x]
        return x
    for r in choices:
        a=r['families']
        for f in a[1:]:parent[find(f)]=find(a[0])
    cluster=Counter(find(r['families'][0]) for r in choices)
    plan={'scope':'fresh supplemental development ONLY, separate from original frozen and first preliminary panels','archive_sha256':sha,'publisher_md5':MD5,'archive_bytes':archive.stat().st_size,'publisher_url':'https://www.openslr.org/resources/12/dev-clean.tar.gz','blocked_prior_speaker_count':len(used_sp),'blocked_prior_alias_count':len(blocked),'eligible_recordings':len(choices),'eligible_readers':len({r['speaker'] for r in choices}),'independent_components':sorted(cluster.values(),reverse=True),'excluded_mentions_by_alias':dict(denied),'rows':choices}
    b.write_json(R/'libri_dev_clean_plan.json',plan,True)
    print('FROZEN', {k:v for k,v in plan.items() if k not in ('rows',)},flush=True)
    if not choices:return
    existing=[]
    for nm in ['libri_speech_index.corrected.json','dnr_speech_index.corrected.json','dnr_speech_index.final.json']:
        if (R/nm).exists():existing.extend(r['qa']['pcm_s32le_sha256'] for r in json.load(open(R/nm))['records'])
    seen=set(existing);selected={r['member']:r for r in choices};rows=[];rejects=[]
    with tarfile.open(archive) as t:
        for m in t:
            r=selected.get(m.name)
            if not r:continue
            assert m.isfile() and m.size==r['publisher_bytes'];raw=t.extractfile(m).read(m.size+1);assert len(raw)==m.size
            path=R/'libri-dev-clean'/'dev'/str(r['speaker'])/Path(m.name).name;path.parent.mkdir(parents=True,exist_ok=True)
            digest=hashlib.sha256(raw).hexdigest()
            if path.exists():assert b.digest_file(path)==digest
            else:path.write_bytes(raw)
            pcm=b.decode(path,16000,expected_subtype=2);q=b.qa(pcm,16000)
            if q is None or q['pcm_s32le_sha256'] in seen:rejects.append(m.name);continue
            seen.add(q['pcm_s32le_sha256']);sp=r['speaker'];ch=r['chapter']
            rows.append(dict(id='librispeech-dev-clean:'+Path(m.name).stem,role='speech',family='librispeech-speaker:'+str(sp),families=r['families'],split='dev',path=str(path.resolve()),sha256=digest,sample_rate=16000,samples=len(pcm),channels=1,rights={'license':'CC BY 4.0','attribution':'Panayotov et al. 2015, LibriSpeech','source_url':'https://openslr.org/12/'},provenance={'archive_sha256':sha,'publisher_md5':MD5,'member':m.name,'speaker':sp,'chapter':ch,'speaker_sex':S[sp][1],'project_id':C[ch][4],'book_id':C[ch][5]},language_source_code='en',qa=q))
    final={'scope':plan['scope'],'records':rows,'summary':b.summarize(rows),'plan_sha256':b.digest_file(R/'libri_dev_clean_plan.json'),'qa_rejected_members':rejects,'independent_components':sorted(Counter(find(r['families'][0]) for r in rows).values(),reverse=True)}
    b.write_json(R/'libri_dev_clean_index.json',final,True)
    print('FINAL', {k:v for k,v in final.items() if k!='records'},flush=True)
if __name__=='__main__':main()
