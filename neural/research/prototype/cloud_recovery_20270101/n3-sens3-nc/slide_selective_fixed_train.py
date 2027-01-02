"""NC-only first fixed slide, compressed-original streaming recovery; no fit/render."""
from sens3_selective import *
import argparse,os,subprocess,tempfile,shutil
PLAN_SHA='42a17d6bc28a9a348f46f8e705155e8e13f5a6c640bfb32ac60aa815f81b7c65'
def stream_download(f,off,n,dest):
 assert 0<=off<f['size'] and n>0 and off+n<=f['size']
 part=dest.with_suffix(dest.suffix+'.part')
 got=part.stat().st_size if part.exists() else 0
 assert got<=n
 if got<n:
  start=off+got;end=off+n-1
  req=urllib.request.Request(f['download_url'],headers={'Range':f'bytes={start}-{end}','Accept-Encoding':'identity'})
  with urllib.request.urlopen(req,timeout=90) as r:
   if r.status!=206 or r.headers.get('Content-Range')!=f'bytes {start}-{end}/{f["size"]}' or r.headers.get('Content-Length') not in (None,str(n-got)):raise RuntimeError('Exact resumed member range unavailable')
   with part.open('ab') as o:
    while got<n:
     b=r.read(min(1024*1024,n-got))
     if not b:raise IOError('Incomplete range')
     o.write(b);got+=len(b)
     if got%(32*1024*1024)<len(b):print(dest.name,'compressed',got,'/',n,flush=True)
   if r.read(1):raise IOError('Range exceeded')
 assert part.stat().st_size==n
 return part
def digestfile(path):
 h=hashlib.sha256()
 with path.open('rb') as o:
  for b in iter(lambda:o.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def verify_member(path,e,out):
 h=hashlib.sha256();crc=0;size=0;lines=0;head=b'';tail=b''
 target=out.open('xb') if out else None
 def take(raw):
  nonlocal crc,size,head,tail,lines
  if not raw:return
  size+=len(raw)
  if size>e['size']:raise ValueError('Decompression exceeds publisher size')
  h.update(raw);crc=zlib.crc32(raw,crc);lines+=raw.count(b'\n')
  if len(head)<4096:head+=(raw[:4096-len(head)])
  tail=(tail+raw)[-4096:]
  if target:target.write(raw)
 try:
  if e['method']==0:
   with path.open('rb') as q:
    for b in iter(lambda:q.read(1024*1024),b''):take(b)
  elif e['method']==8:
   z=zlib.decompressobj(-15)
   with path.open('rb') as q:
    for b in iter(lambda:q.read(1024*1024),b''):take(z.decompress(b))
   take(z.flush());assert z.eof and not z.unused_data
  elif e['method']==9:
   # Preserve exact compressed stream in bounded single-member temporary ZIP.
   name=b'member';c=e['compressed'];n=e['size'];r=e['crc']
   assert c<2**32 and n<2**32
   headzip=struct.pack('<4s5H3L2H',b'PK\x03\x04',21,0,9,0,0,r,c,n,len(name),0)+name
   central=struct.pack('<4s6H3L5H2L',b'PK\x01\x02',21,21,0,9,0,0,r,c,n,len(name),0,0,0,0,0,0)+name
   end=struct.pack('<4s4H2LH',b'PK\x05\x06',0,0,1,1,len(central),len(headzip)+c,0)
   with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
    zpath=pathlib.Path(tmp)/'member.zip'
    with zpath.open('wb') as q, path.open('rb') as src:q.write(headzip);shutil.copyfileobj(src,q,1024*1024);q.write(central+end)
    with subprocess.Popen(['unzip','-p',str(zpath),'member'],stdout=subprocess.PIPE) as proc:
     for b in iter(lambda:proc.stdout.read(1024*1024),b''):take(b)
     assert proc.wait()==0
  else:raise RuntimeError('Unsupported compression')
 finally:
  if target:target.close()
 assert size==e['size'] and crc==e['crc']
 return dict(size=size,sha256=h.hexdigest(),crc32=f'{crc:08x}',line_count=lines,head_utf8=head.decode('utf8','replace').splitlines()[:3] if e['name'].endswith('.csv') else None,tail_utf8=tail.decode('utf8','replace').splitlines()[-2:] if e['name'].endswith('.csv') else None)
def main():
 p=argparse.ArgumentParser();p.add_argument('--material',type=int,default=32);args=p.parse_args()
 planraw=(ROOT/'prospective-sliding-plan.json').read_bytes();assert sha(planraw)==PLAN_SHA;plan=json.loads(planraw)
 assert args.material in (32,37,1,43,11,21),'Only the frozen six train materials allowed'
 assert (ROOT/'sliding-train-compressed/Material32/Participant1/receipt.json').is_file(),'First schema calibration must be complete'
 r=next(x for x in plan['rows'] if x['material']==args.material);assert r['split']=='train'
 d=json.loads((ROOT/'directories'/f'Material{args.material}.json').read_text());assert d['file']==r['archive']
 target=ROOT/'sliding-train-compressed'/f'Material{args.material}'/r['participant'];target.mkdir(mode=0o700,parents=True,exist_ok=True)
 entries=[e for e in d['entries'] if f'/Sliding_Friction-roughness/{r["participant"]}/' in e['name'] and (e['name'].endswith('.wav') or 'Material_sensor_' in e['name'] or 'Material_IR_pos_' in e['name'])]
 assert len(entries)==3
 need=sum(e['compressed'] for e in entries)+max(e['compressed'] for e in entries)+sum(e['size'] for e in entries if 'Material_sensor_' not in e['name'])
 assert shutil.disk_usage(ROOT).free > need + 4*1024**3,'Insufficient safe disk headroom'
 print('fixed compressed bytes',sum(e['compressed'] for e in entries),'temporary worst case',need,flush=True)
 receipts=[]
 for e in entries:
  f=d['file'];off=e['offset'];h=get_range(f,off,30)
  sig,ver,flags,method,tim,dat,crc,cs,us,nlen,xlen=struct.unpack('<4s5H3L2H',h)
  assert sig==b'PK\x03\x04' and flags==e['flags'] and method==e['method'] and nlen+xlen<65536
  nx=get_range(f,off+30,nlen+xlen);assert nx[:nlen].decode('utf8' if flags&0x800 else 'cp437')==e['name']
  name=pathlib.PurePosixPath(e['name']).name;path=target/(name+'.compressed');raw=target/name if 'Material_sensor_' not in name else None
  recpath=target/(name+'.receipt.json')
  if recpath.exists():
   q=json.loads(recpath.read_bytes());assert q['entry']==e and digestfile(path)==q['compressed_sha256'];receipts.append(q);continue
  part=stream_download(f,off+30+nlen+xlen,e['compressed'],path)
  if raw and raw.exists():raise ValueError('Unexpected partial raw output; recover explicitly')
  verify=verify_member(part,e,raw)
  compressed_sha=digestfile(part);os.replace(part,path)
  q=dict(entry=e,archive_uuid=f['uuid'],publisher_full_archive_md5_unverified=f['computed_md5'],compressed_sha256=compressed_sha,verification=verify,raw_retained=raw is not None)
  recpath.write_text(json.dumps(q,indent=2)+'\n');receipts.append(q)
  print('verified',name,verify['size'],verify['sha256'],flush=True)
 (target/'receipt.json').write_text(json.dumps(dict(plan_sha=PLAN_SHA,material=args.material,participant=r['participant'],rows=receipts),indent=2)+'\n')
if __name__=='__main__':main()
