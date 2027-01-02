"""Exact fixed CC0 Freesound Loop Dataset archive members. No other audio ranges."""
from pathlib import Path
import urllib.request,hashlib,json,struct,zlib,wave,io,math,array,os
D=Path(__file__).resolve().parent; raw=(D/'frozen-six-plan.private.json').read_bytes();assert hashlib.sha256(raw).hexdigest()=='b46b6ba28d1e8159754f920567f4022b0d5155308385534d7ef477e48fc8452a';p=json.loads(raw);assert [x['id'] for x in p['rows']]==['443920','76694','347751','485394','70072','464382'];u=p['publisher_url'];n=p['publisher_archive_bytes'];d=D/'audio';d.mkdir(mode=0o700,exist_ok=True);rdir=D/'receipts';rdir.mkdir(mode=0o700,exist_ok=True)
def rg(off,count):
 assert 0<=off<n and 0<count<=n-off
 req=urllib.request.Request(u,headers={'Range':f'bytes={off}-{off+count-1}','Accept-Encoding':'identity'})
 with urllib.request.urlopen(req,timeout=60) as r:
  if r.status!=206 or r.headers.get('Content-Range')!=f'bytes {off}-{off+count-1}/{n}' or r.headers.get('Content-Length') not in (None,str(count)):raise RuntimeError(f'Exact 206 range unavailable, body not read: {r.status} {r.headers.get("Content-Range")}')
  b=r.read(count+1)
 assert len(b)==count;return b
def sha(b):return hashlib.sha256(b).hexdigest()
def atomic(dest,b):
 t=dest.with_suffix(dest.suffix+'.part');t.write_bytes(b);os.chmod(t,0o600);os.replace(t,dest)
for row in p['rows']:
 i=row['id'];e=row['member'];aw=d/f'{i}.wav';rp=rdir/f'{i}.json';assert row['source_exact_license']=='http://creativecommons.org/publicdomain/zero/1.0/' and e['name'].startswith('audio/wav/'+i+'_') and e['flags']==0 and e['method']==8 and e['compressed_bytes']<=6*1024**2
 if rp.exists():
  receipt=json.loads(rp.read_bytes());assert receipt['member']==e and receipt['wav_sha256']==sha(aw.read_bytes());print('already verified',i,flush=True);continue
 h=rg(e['offset'],30);sig,ver,flags,method,tim,dat,crc,csize,usize,nlen,xlen=struct.unpack('<4s5H3L2H',h);assert sig==b'PK\x03\x04' and flags==e['flags'] and method==e['method'] and crc==int(e['crc32'],16) and csize==e['compressed_bytes'] and usize==e['uncompressed_bytes'] and nlen+xlen<65536
 b=rg(e['offset']+30,nlen+xlen+csize);assert b[:nlen].decode('cp437')==e['name'];comp=b[nlen+xlen:];wav=zlib.decompress(comp,-15);assert len(wav)==usize and zlib.crc32(wav)==crc
 with wave.open(io.BytesIO(wav),'rb') as f:
  channels,rate,width,frames,ctype=f.getnchannels(),f.getframerate(),f.getsampwidth(),f.getnframes(),f.getcomptype();pcm=f.readframes(frames);assert ctype=='NONE' and width==2 and channels in (1,2) and rate>0 and len(pcm)==frames*channels*width and f.readframes(1)==b''
 x=array.array('h');x.frombytes(pcm)
 if os.sys.byteorder!='little':x.byteswap()
 peak=max(abs(y) for y in x)/32768;rms=math.sqrt(sum(y*y for y in x)/len(x))/32768;clipped=sum(y in (-32768,32767) for y in x)/len(x)
 assert frames>0 and rms>0 and math.isfinite(rms)
 rec={'scope':'NC-independent source-specific CC0 supplementary N2 train only, no model training; official FSLD distributed waveform not original native source file. Full archive publisher MD5 not verified; exact published member central/local CRC32 and size verified.','plan_sha256':sha(raw),'member':e,'id':i,'author_aliases':row['aliases'],'source_uid':row['source_uid'],'compressed_sha256':sha(comp),'wav_sha256':sha(wav),'channels':channels,'rate':rate,'bits':width*8,'frames':frames,'duration_s':frames/rate,'rms':rms,'peak':peak,'clipped_fraction':clipped,'numeric_QA':'metadata-only auth plus exact format/CRC and nonzero audio; actual role/acoustic purity and duplicate screening still required before training'}
 atomic(aw,wav);atomic(rp,(json.dumps(rec,indent=2)+'\n').encode());print('verified',i,channels,rate,width*8,frames,frames/rate,'RMS',rms,'clipped',clipped,rec['wav_sha256'],flush=True)
print('COMPLETE',len(list(rdir.glob('*.json'))),flush=True)
