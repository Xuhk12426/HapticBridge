import hashlib,struct,json,zlib,pathlib,urllib.request,sys
ROOT=pathlib.Path(__file__).resolve().parent
BASE='https://data.4tu.nl/v2/articles/e7f8f6dd-b61c-42fc-bea9-5ff103cbe396'
def load(url):
 with urllib.request.urlopen(url,timeout=40) as r: 
  assert r.status==200
  return json.load(r)
def sha(b):return hashlib.sha256(b).hexdigest()
def get_range(f,off,n):
 size=f['size']; assert 0<=off<size and 0<n<=size-off
 req=urllib.request.Request(f['download_url'],headers={'Range':f'bytes={off}-{off+n-1}','Accept-Encoding':'identity'})
 with urllib.request.urlopen(req,timeout=45) as r:
  if r.status!=206 or r.headers.get('Content-Range')!=f'bytes {off}-{off+n-1}/{size}' or r.headers.get('Content-Length') not in (None,str(n)):
   raise RuntimeError(f'Range failed {r.status} {r.headers.get("Content-Range")}; no body read')
  data=r.read(n+1)
 assert len(data)==n
 return data
def directory(f):
 size=f['size']; e=get_range(f,size-22,22)
 sig,disk,dd,nd,nt,cs,co,cl=struct.unpack('<4s4H2LH',e)
 assert sig==b'PK\x05\x06' and disk==dd==0 and nd==nt and cl==0
 if co==0xffffffff or cs==0xffffffff or nt==0xffff:
  loc=get_range(f,size-42,20)
  sig,d,o,ds=struct.unpack('<4sLQL',loc)
  assert sig==b'PK\x06\x07' and d==0 and ds in (0,1) and o+56<=size-42 # producer emits 0 disks; verify all records single-volume
  x=get_range(f,o,56); sig,zsize,m,v,d,dd,nd,nt,cs,co=struct.unpack('<4sQ2H2L4Q',x)
  assert sig==b'PK\x06\x06' and zsize>=44 and d==dd==0 and nd==nt
 assert cs<=2*1024**2 and co+cs<=size-22
 cd=get_range(f,co,cs); entries=[];cur=0
 while cur<len(cd):
  vals=struct.unpack_from('<4s6H3L5H2L',cd,cur)
  sig,m,v,flags,method,tim,dat,crc,csize,usize,nlen,xlen,clen,disk,ai,ae,offset=vals
  assert sig==b'PK\x01\x02'
  p=cur+46; name=cd[p:p+nlen].decode('utf8' if flags&0x800 else 'cp437'); ex=cd[p+nlen:p+nlen+xlen]
  assert not name.startswith('/') and '..' not in pathlib.PurePosixPath(name).parts
  i=0
  while i<len(ex):
   eid,n=struct.unpack_from('<HH',ex,i); x=ex[i+4:i+4+n]; assert len(x)==n;i+=4+n
   if eid==1:
    j=0
    if usize==0xffffffff:usize=struct.unpack_from('<Q',x,j)[0];j+=8
    if csize==0xffffffff:csize=struct.unpack_from('<Q',x,j)[0];j+=8
    if offset==0xffffffff:offset=struct.unpack_from('<Q',x,j)[0];j+=8
    if disk==0xffff:disk=struct.unpack_from('<L',x,j)[0];j+=4
  assert disk==0 and offset<co and csize<=size and not(flags&1)
  entries.append(dict(name=name,crc=crc,compressed=csize,size=usize,flags=flags,method=method,offset=offset))
  cur=p+nlen+xlen+clen
 assert cur==len(cd) and len(entries)==nt and len({x['name'] for x in entries})==nt
 return {'file':f,'central_offset':co,'central_bytes':cs,'central_sha256':sha(cd),'entries':entries}
def main():
 meta=json.loads((ROOT/'metadata.json').read_text()) if (ROOT/'metadata.json').exists() else load(BASE+'/versions/1')
 assert meta['license']['url']=='https://creativecommons.org/licenses/by-nc/4.0/' and meta['doi']=='10.4121/e7f8f6dd-b61c-42fc-bea9-5ff103cbe396.v1' and meta['is_public']
 (ROOT/'metadata.json').write_text(json.dumps(meta,indent=2))
 f=next(x for x in meta['files'] if x['name']=='Material32.zip')
 assert f['size']==4534648322 and f['computed_md5']=='7c215e50470e5cb8c2681c5019ff0708'
 x=directory(f); (ROOT/'material32-directory.json').write_text(json.dumps(x,indent=2))
 print('ZIP directory',x['central_bytes'],len(x['entries']))
 for e in x['entries']: print(e['name'],e['compressed'],e['size'])
if __name__=='__main__':main()

def decompress_exact(method, compressed, expected_size, crc):
 if method==0:return compressed
 if method==8:return zlib.decompress(compressed,-15)
 if method==9:
  # Info-ZIP supports Deflate64. Rewrap only the original compressed bytes
  # in a bounded one-member container; source payload and CRC are unchanged.
  import tempfile,subprocess
  name=b"member"
  h=struct.pack("<4s5H3L2H",b"PK\x03\x04",21,0,9,0,0,crc,len(compressed),expected_size,len(name),0)+name
  c=struct.pack("<4s6H3L5H2L",b"PK\x01\x02",21,21,0,9,0,0,crc,len(compressed),expected_size,len(name),0,0,0,0,0,0)+name
  end=struct.pack("<4s4H2LH",b"PK\x05\x06",0,0,1,1,len(c),len(h)+len(compressed),0)
  with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
   file=pathlib.Path(tmp)/"member.zip";file.write_bytes(h+compressed+c+end)
   raw=subprocess.check_output(["unzip","-p",str(file),"member"],timeout=60)
  return raw
 raise RuntimeError(f"Unsupported compression method {method}")

def extract_member(d,e,outroot):
 f=d['file']; name=e['name']; off=e['offset']
 assert '/Tapping_Hardness/Participant' in name and (pathlib.PurePosixPath(name).name in ('audio.wav','accelerations.csv','forces.csv') or (name.startswith('Material32/') and pathlib.PurePosixPath(name).name=='meas32.mat')) and e['size']<20*1024**2
 h=get_range(f,off,30)
 sig,ver,flags,method,tim,dat,crc,cs,us,nlen,xlen=struct.unpack('<4s5H3L2H',h)
 assert sig==b'PK\x03\x04' and flags==e['flags'] and method==e['method'] and nlen+xlen<65536
 # Single official bounded range from exact local header through known member.
 b=get_range(f,off+30,nlen+xlen+e['compressed'])
 assert b[:nlen].decode('utf8' if flags&0x800 else 'cp437')==name
 compressed=b[nlen+xlen:]; assert len(compressed)==e['compressed']
 raw=decompress_exact(method,compressed,e["size"],e["crc"])
 assert len(raw)==e['size'] and zlib.crc32(raw)==e['crc']
 p=outroot/name; p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 with p.open('xb') as q:q.write(raw)
 return dict(member=e,archive_uuid=f['uuid'],archive_md5_publisher=f['computed_md5'],compressed_sha256=sha(compressed),sha256=sha(raw),size=len(raw),path=name)
