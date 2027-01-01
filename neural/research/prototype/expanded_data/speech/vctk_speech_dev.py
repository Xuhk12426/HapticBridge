#!/usr/bin/env python3
"""Official VCTK v0.92 selective ZIP retrieval; independent dev-only panel.
All source selection is by official speaker/transcript and central-directory
metadata. The 11.75GB publisher ZIP is not fetched as a whole. Strict HTTP 206,
publisher ETag, exact content range, archive member CRC and decoded waveform QA
are checked. Archive MD5 is publisher metadata, not a full-file checksum computed
here. Never use this panel for model fitting.
"""
import argparse,binascii,concurrent.futures,hashlib,io,json,os,re,struct,subprocess,tempfile,zipfile,zlib
from pathlib import Path
from collections import Counter
import build_speech_bank as b
URL='https://datashare.ed.ac.uk/server/api/core/bitstreams/535f4286-e54c-4038-838c-a02285e32cb2/content'
TOTAL=11747302977; ETAG='8a6ba2946b36fcbef0212cad601f4bfa';CENTRAL=11734391133;CD_SIZE=12911688;TAIL=65557
def range_get(start,end):
    assert 0<=start<=end<TOTAL and end-start<=14_000_000
    # The executor's urllib transport rejected an ordinary valid range (416),
    # while the authorized official HTTP endpoint responds correctly to curl.
    # Use exact size-limited ranges and validate the server's response headers.
    with tempfile.TemporaryDirectory(prefix='hb-vctk-range-') as tmp:
        hdr=Path(tmp)/'headers';out=Path(tmp)/'member'
        subprocess.run(['curl','-fLsS','--retry','1','--connect-timeout','20','--max-time','90','--max-filesize',str(end-start+1),'-D',str(hdr),'--range',f'{start}-{end}',URL,'-o',str(out)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        h=hdr.read_text().lower()
        assert re.search(r'http/[^ ]+ 206(?: |\n)',h)
        assert f'content-range: bytes {start}-{end}/{TOTAL}' in h and f'etag: "{ETAG}"' in h
        x=out.read_bytes();assert len(x)==end-start+1
    return x
class DirectoryView(io.RawIOBase):
    def __init__(self,buf):self.pos=0;self.buf=buf
    def seek(self,o,w=0):self.pos=[o,self.pos+o,TOTAL+o][w];return self.pos
    def tell(self):return self.pos
    def seekable(self):return True
    def read(self,n=-1):
        assert self.pos>=CENTRAL
        r=self.buf[self.pos-CENTRAL:] if n<0 else self.buf[self.pos-CENTRAL:self.pos-CENTRAL+n];self.pos+=len(r);return r
def get_member(z, next_offsets):
    start=z.header_offset;end=next_offsets[start]-1
    assert end-start<4_000_000 and end-start+1>=z.compress_size+30
    x=range_get(start,end)
    assert x[:4]==b'PK\x03\x04'
    fields=struct.unpack_from('<4s5H3I2H',x);namelen,extral=fields[-2:];name=x[30:30+namelen].decode('utf8' if z.flag_bits&0x800 else 'cp437')
    assert name==z.filename
    off=30+namelen+extral;raw=x[off:off+z.compress_size];assert len(raw)==z.compress_size
    if z.compress_type==zipfile.ZIP_DEFLATED:raw=zlib.decompress(raw,-15)
    elif z.compress_type!=zipfile.ZIP_STORED:raise ValueError('unsupported ZIP compression')
    assert z.file_size==len(raw) and z.CRC==binascii.crc32(raw)
    return raw
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workdir',type=Path,default=b.ROOT);ap.add_argument('--speakers',type=int,default=36);ap.add_argument('--clips',type=int,default=3);ap.add_argument('--workers',type=int,default=8);args=ap.parse_args();R=b.ROOT=args.workdir.resolve()
    tail_path=R/'vctk-eocd.bin';cd_path=R/'vctk-central.bin'
    # Verify metadata whenever newly fetched; cached directory identity
    # is retained in the frozen acquisition receipt.
    if not tail_path.exists():tail_path.write_bytes(range_get(TOTAL-TAIL,TOTAL-1))
    if not cd_path.exists():cd_path.write_bytes(range_get(CENTRAL,CENTRAL+CD_SIZE-1))
    tail=tail_path.read_bytes();cd=cd_path.read_bytes()
    assert len(tail)==TAIL and len(cd)==CD_SIZE
    p=tail.rfind(b'PK\x06\x06');fields=struct.unpack_from('<4sQ2H2I4Q',tail,p);assert fields[-2:]==(CD_SIZE,CENTRAL)
    merged=cd+tail[CENTRAL+len(cd)-(TOTAL-len(tail)):]
    z=zipfile.ZipFile(DirectoryView(merged));infos=z.infolist();assert len(infos)==133135
    members={x.filename:x for x in infos};offsets=sorted({x.header_offset for x in infos});next_offsets=dict(zip(offsets,offsets[1:]+[CENTRAL]))
    info_path=R/'vctk-speaker-info.txt'
    if not info_path.exists():info_path.write_bytes(get_member(members['speaker-info.txt'],next_offsets))
    raw=info_path.read_bytes();assert binascii.crc32(raw)==members['speaker-info.txt'].CRC
    people={}
    for line in raw.decode('utf8').splitlines():
        parts=line.split()
        if parts and re.fullmatch('p[0-9]+',parts[0]):people[parts[0]]=parts[1:]
    print('SPEAKERS metadata',len(people),flush=True)
    # All VCTK speakers are a separately recorded corpus outside DnR's
    # enumerated upstream speech corpora. No identity linkage between anonymous
    # registries is claimed. Different microphone channels of same utterance
    # never count as independent; select mic1 exclusively.
    choices={}
    for i in infos:
        m=re.fullmatch(r'wav48_silence_trimmed/(p\d+)/(p\d+)_(\d+)_mic1\.flac',i.filename)
        if not m or m[1]!=m[2] or m[1] not in people or int(m[3])<30:continue
        txt=f'txt/{m[1]}/{m[1]}_{m[3]}.txt'
        if txt not in members:continue
        choices.setdefault(m[1],[]).append(i)
    print('candidate speakers',len(choices),flush=True)
    def rank(s):return hashlib.sha256(('HapticBridge-vctk-independent-dev-v1:'+s).encode()).hexdigest()
    # Round robin sex/accent groups by metadata, no waveform outcomes.
    buckets={}
    for speaker,rows in choices.items():
        if len(rows)<args.clips:continue
        key=' '.join(people[speaker][1:3]);buckets.setdefault(key,[]).append(speaker)
    for a in buckets.values():a.sort(key=rank)
    selected=[]
    while len(selected)<args.speakers and any(buckets.values()):
        for key,ls in sorted(buckets.items()):
            if ls and len(selected)<args.speakers:selected.append(ls.pop(0))
    plan=[]
    for sp in selected:
        # Distinct short-to-medium utterances by approx compressed size range:
        # select independently in three equal-size strata, not waveform scores.
        cs=sorted(choices[sp],key=lambda z:(z.file_size,z.filename))
        for i in range(args.clips):
            cohort=cs[len(cs)*i//args.clips:len(cs)*(i+1)//args.clips]
            m=min(cohort,key=lambda v:rank(v.filename));stem=Path(m.filename).stem.removesuffix('_mic1')
            transcript=f'txt/{sp}/{stem}.txt'
            plan.append({'speaker':sp,'speaker_metadata':people[sp],'member':m.filename,'crc32':f'{m.CRC:08x}','publisher_member_bytes':m.file_size,'compressed_bytes':m.compress_size,'transcript_member':transcript,'transcript_crc32':f'{members[transcript].CRC:08x}'})
    receipt={'scope':'new independent VCTK dev-only supplemental panel, not first frozen panel or representative DnR','publisher':'University of Edinburgh CSTR VCTK 0.92 DOI 10.7488/ds/2645','license':'CC BY 4.0','license_source':'https://datashare.ed.ac.uk/bitstreams/956a1688-0b59-428c-8a2f-10837433dde3/download','archive_etag_and_publisher_md5':ETAG,'publisher_archive_bytes':TOTAL,'full_archive_hash_verified':False,'central_directory_sha256':hashlib.sha256(cd).hexdigest(),'archive_trailer_sha256':hashlib.sha256(tail).hexdigest(),'speaker_info_sha256':hashlib.sha256(raw).hexdigest(),'selection':'mic1 only, utterance >=30, round robin documented gender/accent metadata, 3 file-size strata, deterministic hash rank; speaker is independent unit, common studio limits environment diversity; no source outcome selection','rows':plan}
    b.write_json(R/'vctk_speech_dev_plan.json',receipt,True)
    print('FROZEN',len(plan),'utterances',len(selected),'speakers',sum(r['publisher_member_bytes'] for r in plan),'bytes',flush=True)
    def fetch(r):
        try:
            raw=get_member(members[r['member']],next_offsets)
            transcript=get_member(members[r['transcript_member']],next_offsets).decode('utf8').strip()
            if not transcript:return None,'empty transcript'
            path=R/'vctk-dev'/r['speaker']/Path(r['member']).name;path.parent.mkdir(parents=True,exist_ok=True);h=hashlib.sha256(raw).hexdigest()
            if path.exists():assert b.digest_file(path)==h
            else:path.write_bytes(raw)
            pcm=b.decode(path,48000,expected_subtype=2);qa=b.qa(pcm,48000)
            if qa is None:return None,'acoustic QA'
            return dict(id='vctk-dev:'+path.stem,role='speech',family='vctk-speaker:'+r['speaker'],families=['vctk-speaker:'+r['speaker'],'vctk-transcript-sha256:'+hashlib.sha256(re.sub(r'\W+','',transcript.casefold()).encode()).hexdigest()],split='dev',path=str(path.resolve()),sha256=h,sample_rate=48000,samples=len(pcm),channels=1,rights={'license':'CC BY 4.0','attribution':'Yamagishi, Veaux and MacDonald (2019), CSTR VCTK Corpus 0.92','source_url':'https://doi.org/10.7488/ds/2645'},provenance={'publisher_archive_url':URL,'publisher_archive_etag':ETAG,'publisher_member':r['member'],'publisher_member_crc32':r['crc32'],'speaker_metadata':r['speaker_metadata'],'transcript_member':r['transcript_member'],'transcript_crc32':r['transcript_crc32']},language_source_code='en',qa=qa),None
        except Exception as e:return None,str(type(e).__name__)+': '+str(e)[:200]
    rows=[];rejects=[];seen=set()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending={pool.submit(fetch,r):r for r in plan}
        for fut in concurrent.futures.as_completed(pending):
            r,error=fut.result()
            if r and r['qa']['pcm_s32le_sha256'] not in seen:seen.add(r['qa']['pcm_s32le_sha256']);rows.append(r)
            else:rejects.append({'member':pending[fut]['member'],'reason':error or 'exact PCM duplicate'})
            if (len(rows)+len(rejects))%6==0:print('PROGRESS',len(rows)+len(rejects),'/',len(plan),'accepted',len(rows),'rejected',len(rejects),flush=True)
    parent={}
    def find(x):
        parent.setdefault(x,x)
        while x!=parent[x]:parent[x]=parent[parent[x]];x=parent[x]
        return x
    for r in rows:
        a,c=r['families'];parent[find(c)]=find(a)
    components=sorted(Counter(find(r['families'][0]) for r in rows).values(),reverse=True)
    out={'scope':receipt['scope'],'records':sorted(rows,key=lambda r:r['id']),'summary':b.summarize(rows),'plan_sha256':b.digest_file(R/'vctk_speech_dev_plan.json'),'rejects':rejects,'independent_components':components}
    b.write_json(R/'vctk_speech_dev_index.json',out,True)
    print('COMPLETE', {k:v for k,v in out.items() if k!='records'},flush=True)
if __name__=='__main__':main()
