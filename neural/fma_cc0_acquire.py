"""Select only rights-holder-confirmed CC0 FMA tracks using ZIP range reads.

Never download a mixed-license music archive. The only audio byte ranges
requested are exact selected CC0 local ZIP entry payloads. Verify pinned
official archive identity, explicit metadata license, source artist
declaration, size and CRC. Public Domain Mark/common-law and ambiguous
metadata are not accepted. Preserve original stereo MP3 excerpts.
"""
import bz2,argparse,collections,concurrent.futures,csv,hashlib,io,json,re,struct,urllib.request,zipfile,zlib
from pathlib import Path
from data import asset,audit,put,write_manifest
from local_guard import atomic,digest,Guard,read
from established_acquire import get
URL='https://os.unil.cloud.switch.ch/fma/fma_medium.zip'
TOTAL=23825005356
ETAG='"5f09d48481a7c6d4c8035156c5bc5b2e-4545"'
METADATA='https://huggingface.co/datasets/philgzl/fma-medium/resolve/722e2168553fa0505770d80819713fba96a9ddba/metadata/tracks.csv'
META_SHA='f73260fd112b8cd42bcd4f7c8918fc66b19d9d4c7b97f4faedce524b59e95d6b'
ARTISTS={
 'TRG Banks':(24,'train','https://freemusicarchive.org/music/TRG_Banks/bio'),
 'Kimiko Ishizaka':(12,'train','https://opengoldbergvariations.org/ ; https://freemusicarchive.org/music/Kimiko_Ishizaka/The_Open_Goldberg_Variations'),
 'Zoliborz':(5,'validation','https://freemusicarchive.org/music/Zoliborz/Poincare_Conjecture')
}
def range_read(start,n):
    if n==0:return b''
    if not 0<=start<TOTAL or not 0<n<=8_000_000 or start+n>TOTAL:raise ValueError('invalid bounded byte range')
    req=urllib.request.Request(URL,headers={'Range':f'bytes={start}-{start+n-1}','If-Match':ETAG})
    with urllib.request.urlopen(req,timeout=40) as response:
        if response.status!=206 or response.headers.get('Content-Range')!=f'bytes {start}-{start+n-1}/{TOTAL}' or response.headers.get('ETag')!=ETAG:raise ValueError('range refused or archive identity changed; no body read')
        b=response.read(n+1)
    if len(b)!=n:raise ValueError('short range')
    return b
class DirectoryIO(io.RawIOBase):
    def __init__(self):self.pos=0
    def seekable(self):return True
    def readable(self):return True
    def tell(self):return self.pos
    def seek(self,offset,whence=0):
        self.pos=(0 if whence==0 else self.pos if whence==1 else TOTAL)+offset
        if not 0<=self.pos<=TOTAL:raise ValueError('seek limit')
        return self.pos
    def read(self,n=-1):
        n=TOTAL-self.pos if n<0 else min(n,TOTAL-self.pos)
        b=range_read(self.pos,n);self.pos+=len(b);return b

def select(root):
    p=root/'tracks.csv'
    if not p.exists():put(p,get(METADATA,200_000_000))
    if digest(p)!=META_SHA:raise ValueError('metadata changed')
    by=collections.defaultdict(list)
    with p.open(newline='',encoding='utf8') as f:
        rd=csv.reader(f);a=next(rd);b=next(rd);next(rd)
        idx={field:i for i,field in enumerate(zip(a,b))}
        for row in rd:
            artist=row[idx['artist','name']];lic=row[idx['track','license']]
            if artist not in ARTISTS or lic!='CC0 1.0 Universal' or row[idx['set','subset']] not in ('small','medium'):continue
            title=row[idx['track','title']];album=row[idx['album','title']]
            if re.search(r'\b(cover|remix|sampled|featuring)\b',title,re.I):continue
            if artist=='Kimiko Ishizaka' and 'Goldberg' not in album:continue
            if artist=='Zoliborz' and 'Poincare' not in album:continue
            id=int(row[0]);limit,split,proof=ARTISTS[artist]
            by[artist].append(dict(id=id,artist=artist,title=title,album=album,split=split,license='CC0-1.0',proof=proof,genre=row[idx['track','genre_top']]))
    picked=[]
    for artist,rows in by.items():
        # Cap per album and keep all same-artist songs in one partition.
        rows.sort(key=lambda x:hashlib.sha256(str(x['id']).encode()).hexdigest());cap=ARTISTS[artist][0];counts=collections.Counter()
        for r in rows:
            if sum(counts.values())>=cap:break
            if counts[r['album']]>=max(5,cap//2) and artist=='TRG Banks':continue
            counts[r['album']]+=1;picked.append(r)
    return picked

def download(root,row,zinfo):
    p=root/f"fma-{row['id']:06d}.mp3";state=p.with_suffix('.json')
    if state.exists():
        s=read(state)
        if digest(p)!=s['sha256'] or s['id']!=row['id']:raise ValueError('cached file changed')
    else:
        if zinfo.file_size>3_000_000 or zinfo.compress_size>3_000_000 or zinfo.flag_bits&1:raise ValueError('entry cap or encrypted')
        raw=range_read(zinfo.header_offset,30)
        sig,ver,flag,comp,mt,md,crc,cs,us,nlen,xlen=struct.unpack('<4s5H3I2H',raw)
        if sig!=b'PK\x03\x04' or comp!=zinfo.compress_type or nlen+xlen>65535:raise ValueError('local header mismatch')
        local=range_read(zinfo.header_offset+30,nlen+xlen)
        if local[:nlen].decode('utf8')!=zinfo.filename:raise ValueError('entry identity mismatch')
        b=range_read(zinfo.header_offset+30+nlen+xlen,zinfo.compress_size)
        if comp==zipfile.ZIP_DEFLATED:
            dec=zlib.decompressobj(-zlib.MAX_WBITS);b=dec.decompress(b,zinfo.file_size+1)
            if not dec.eof or dec.unused_data:raise ValueError('invalid deflate entry')
        elif comp==zipfile.ZIP_BZIP2:
            dec=bz2.BZ2Decompressor();b=dec.decompress(b,max_length=zinfo.file_size+1)
            if not dec.eof or dec.unused_data:raise ValueError('invalid bzip2 entry')
        elif comp!=zipfile.ZIP_STORED:raise ValueError('unsupported compression')
        if len(b)!=zinfo.file_size or zlib.crc32(b)&0xffffffff!=zinfo.CRC:raise ValueError('entry CRC failed')
        put(p,b);atomic(state,dict(id=row['id'],sha256=digest(p),crc=zinfo.CRC))
    return asset(p,'FMA',URL+'#'+zinfo.filename,'FMA medium archive pinned ETag '+ETAG,'CC0-1.0','music','FMA:'+row['artist'],row['split'],credit=f"{row['artist']}: {row['title']}; {row['proof']}; original explicit CC0 metadata",dataset_id='fma-'+str(row['id']),category=row['genre'])

def main(base,root):
    root.mkdir(exist_ok=True,parents=True);g=Guard(root);rows=select(root);g.reserve(3_000_000*len(rows))
    atomic(root/'selection.json',rows)
    with zipfile.ZipFile(DirectoryIO()) as z:
        index={i.filename:i for i in z.infolist()}
    jobs=[];new=[];errors=[]
    for r in rows:
        sid=f"{r['id']:06d}";path=f"fma_medium/{sid[:3]}/{sid}.mp3"
        if path not in index:errors.append(dict(id=r['id'],error='missing entry'));continue
        jobs.append((r,index[path]))
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futures={pool.submit(download,root,r,info):r for r,info in jobs}
        for job in concurrent.futures.as_completed(futures):
            r=futures[job]
            try:new.append(job.result())
            except Exception as e:errors.append(dict(id=r['id'],error=str(e)))
            if (len(new)+len(errors))%10==0:print('FMA',len(new),len(errors),len(rows),flush=True)
    prior=[json.loads(l) for l in (base/'manifest.jsonl').open()]
    valid=[r for r in prior if r['eligible'] and not r['reasons']]
    combined=list(audit(valid+sorted(new,key=lambda x:x['dataset_id']),g))+[r for r in prior if r not in valid]
    write_manifest(root,combined)
    accepted=[r for r in combined if r['source']=='FMA' and not r['reasons']]
    atomic(root/'acquisition.json',dict(requested=len(rows),downloaded=len(new),accepted=len(accepted),errors=errors,by_split=dict(collections.Counter(r['split'] for r in accepted)),artist_families=len({r['group'] for r in accepted}),seconds=sum(r['duration'] for r in accepted)))
    print('FMA accepted',len(accepted),'failed',len(errors),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('base',type=Path);p.add_argument('out',type=Path);a=p.parse_args();main(a.base.resolve(),a.out.resolve())
