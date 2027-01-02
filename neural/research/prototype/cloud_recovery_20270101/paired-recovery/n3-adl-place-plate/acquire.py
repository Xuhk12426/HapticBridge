"""Only official physical plate contact archive; no speech/music datasets. Download publisher bytes once."""
from pathlib import Path
import urllib.request,hashlib,json,zipfile,os
D=Path(__file__).resolve().parent;URL='https://zenodo.org/records/7937591/files/13_place-plate.zip?download=1';SIZE=85317441;MD5='0282a3b556dd8bede697e5071ed07e88';archive=D/'13_place-plate.zip';tmp=archive.with_suffix('.part')
expected={f'13_place-plate/13_place-plate_multisensor-{i}.hdf5' for i in range(1,6)}
# Official preview listing only this activity; paper §3.6 removes audible voice/undesired noises in supervised sessions. No other archives.
if not archive.exists():
 if tmp.exists():raise RuntimeError('Unresolved partial, verify publisher Range before explicit resume')
 with urllib.request.urlopen(URL,timeout=60) as r,tmp.open('xb') as out:
  tmp.chmod(0o600);assert r.status==200 and r.headers.get('Content-Length') in (None,str(SIZE)) # cloud GET may use chunked encoding; exact byte bound+MD5 enforced below
  n=0;md5=hashlib.md5();sha=hashlib.sha256()
  while n<SIZE:
   b=r.read(min(1024*1024,SIZE-n));assert b;out.write(b);n+=len(b);md5.update(b);sha.update(b)
   if n%(16*1024*1024)<len(b):print(n,'/',SIZE,flush=True)
  assert not r.read(1) and md5.hexdigest()==MD5
 os.replace(tmp,archive)
assert archive.stat().st_size==SIZE
md5=hashlib.md5();sha=hashlib.sha256()
with archive.open('rb') as f:
 for b in iter(lambda:f.read(1024*1024),b''):md5.update(b);sha.update(b)
assert md5.hexdigest()==MD5
members=[]
with zipfile.ZipFile(archive) as z:
 files={x.filename for x in z.infolist() if not x.is_dir()};assert files==expected,files
 for name in sorted(files):
  x=z.getinfo(name);p=D/Path(name).name;h=hashlib.sha256()
  # Zipfile read validates each member CRC; flat controlled path, no arbitrary extraction.
  with z.open(x) as src,p.open('xb') as out:
   p.chmod(0o600)
   for b in iter(lambda:src.read(1024*1024),b''):out.write(b);h.update(b)
  assert p.stat().st_size==x.file_size
  members.append(dict(path=name,bytes=x.file_size,CRC32='%08x'%x.CRC,sha256=h.hexdigest()))
  print('verified',p.name,p.stat().st_size,flush=True)
receipt=dict(scope='Physical place-plate supervised study only; publisher metadata shows no music/voice source intent; manual filtering of audible voice/unwanted noise; no other activity retrieved.',doi='10.5281/zenodo.7937591',license='CC BY 4.0',creators=['Thomas Pfitzinger','Marcel Koch','Fabian Schlenke','Hendrik Woehrle'],publisher_preview='https://zenodo.org/records/7937591/preview/13_place-plate.zip?include_deleted=0',publication='https://www.mdpi.com/2306-5729/9/12/144',url=URL,byte_count=SIZE,publisher_md5=MD5,actual_md5=md5.hexdigest(),sha256=sha.hexdigest(),members=members)
f=D/'acquisition.private.json';f.write_text(json.dumps(receipt,indent=2)+'\n');f.chmod(0o600);print(json.dumps(receipt),flush=True)
