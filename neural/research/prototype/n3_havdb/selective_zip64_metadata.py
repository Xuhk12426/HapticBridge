#!/usr/bin/env python3
"""Metadata-only public Figshare HTTP byte-range inspection. No ZIP member data."""
import urllib.request,json,hashlib,struct,pathlib
ROOT=pathlib.Path(__file__).resolve().parent
API='https://api.figshare.com/v2/articles/26965267'
meta=json.load(urllib.request.urlopen(API,timeout=30))
assert meta['id']==26965267 and meta['version']==1 and meta['license']['url']=='https://creativecommons.org/licenses/by/4.0/'
f=[x for x in meta['files'] if x['id']==49101535][0]
assert f['name']=='datah5.zip' and f['size']==20384594825 and f['supplied_md5']=='2d7d906472dde32a2020227a325ec69b'
size=f['size'];url=f['download_url']; assert url=='https://ndownloader.figshare.com/files/49101535'
requests=[]
def exact_range(offset,length,label):
 assert 0<=offset<size and 0<length<=size-offset
 # Only EOCD, ZIP64 locator/record and central directory metadata ranges.
 req=urllib.request.Request(url,headers={'Range':f'bytes={offset}-{offset+length-1}','Accept-Encoding':'identity','User-Agent':'HapticBridge research selective archive metadata'})
 with urllib.request.urlopen(req,timeout=30) as response:
  if response.status!=206:raise RuntimeError(f'{label}: server returned {response.status}; no body read')
  if response.headers.get('Content-Range')!=f'bytes {offset}-{offset+length-1}/{size}':raise RuntimeError(f'{label}: wrong Content-Range; no body read')
  if response.headers.get('Content-Length') not in (None,str(length)):raise RuntimeError(f'{label}: wrong Content-Length; no body read')
  b=response.read(length+1)
 assert len(b)==length,(label,len(b),length)
 requests.append({'label':label,'offset':offset,'length':length,'sha256':hashlib.sha256(b).hexdigest()})
 (ROOT/(label+'.bin')).write_bytes(b)
 return b
eocd=exact_range(size-22,22,'eocd')
sig,disc,cd_disc,n_disk,n_total,cd_size,cd_offset,comment_len=struct.unpack('<4s4H2LH',eocd)
assert sig==b'PK\x05\x06' and not comment_len and disc==cd_disc==0,'unsupported ZIP tail/comment or spanned archive; stop without payload'
assert cd_offset==0xffffffff or cd_size==0xffffffff or n_total==0xffff,'expected ZIP64'
locator=exact_range(size-42,20,'zip64_locator')
sig,zip64_disk,zip64_offset,disks=struct.unpack('<4sLQL',locator)
assert sig==b'PK\x06\x07' and zip64_disk==0 and disks==1
z=exact_range(zip64_offset,56,'zip64_eocd')
sig,record_size,made,needed,z_disk,z_cd_disk,z_n_disk,z_n_total,z_cd_size,z_cd_offset=struct.unpack('<4sQ2H2L4Q',z)
assert sig==b'PK\x06\x06' and record_size>=44 and z_disk==z_cd_disk==0 and z_n_disk==z_n_total
assert z_cd_offset+z_cd_size<=zip64_offset and z_cd_size<=16*1024**2
cd=exact_range(z_cd_offset,z_cd_size,'central_directory')
def parse_entries(cd):
 entries=[]; cursor=0
 while cursor<len(cd):
  assert len(cd)-cursor>=46 and cd[cursor:cursor+4]==b'PK\x01\x02',cursor
  vals=struct.unpack_from('<4s6H3L5H2L',cd,cursor)
  _,made,needed,flags,method,mtime,mdate,crc,csize,usize,nlen,xlen,clen,disk,attrs_i,attrs_e,offset=vals
  x=cursor+46;end=x+nlen+xlen+clen; assert end<=len(cd)
  name=cd[x:x+nlen].decode('utf-8' if flags&0x800 else 'cp437')
  assert not name.startswith('/') and '..' not in pathlib.PurePosixPath(name).parts
  extra=cd[x+nlen:x+nlen+xlen];i=0
  while i<len(extra):
   xid,xsz=struct.unpack_from('<HH',extra,i);payload=extra[i+4:i+4+xsz];assert len(payload)==xsz;i+=4+xsz
   if xid==1:
    j=0
    if usize==0xffffffff:usize=struct.unpack_from('<Q',payload,j)[0];j+=8
    if csize==0xffffffff:csize=struct.unpack_from('<Q',payload,j)[0];j+=8
    if offset==0xffffffff:offset=struct.unpack_from('<Q',payload,j)[0];j+=8
    if disk==0xffff:disk=struct.unpack_from('<L',payload,j)[0];j+=4
  assert disk==0 and not(flags&1) and offset<z_cd_offset and csize<=size
  entries.append({'name':name,'method':method,'flags':flags,'compressed_bytes':csize,'uncompressed_bytes':usize,'crc32':f'{crc:08x}','local_header_offset':offset})
  cursor=end
 assert len(entries)==z_n_total and len({e['name'] for e in entries})==len(entries)
 return entries
entries=parse_entries(cd)
out={'record_id':meta['id'],'version':meta['version'],'doi':meta['doi'],'license':meta['license'],'file':f,'range_requests':requests,'archive_size':size,'zip64_central_directory_offset':z_cd_offset,'zip64_central_directory_bytes':z_cd_size,'entry_count':len(entries),'entries':entries,'member_payloads_acquired':0}
(ROOT/'central-directory-receipt.json').write_text(json.dumps(out,indent=2))
print('ZIP64 verified entries',len(entries),'CD bytes',z_cd_size,'metadata downloaded',sum(r['length'] for r in requests),'member payloads 0')
print('entry examples',entries[:6])
