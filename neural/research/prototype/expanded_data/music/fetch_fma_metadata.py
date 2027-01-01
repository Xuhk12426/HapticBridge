import pathlib, json, subprocess, concurrent.futures, hashlib
p=pathlib.Path('fma_meta'); p.mkdir(exist_ok=True)
j=json.load(open('tree.json'))
files=[x for x in j['tree'] if x['path'].startswith('_items/loc-fma/') and x['path'].endswith('.md')]
def download(x):
 f=p/pathlib.Path(x['path']).name
 if f.exists(): b=f.read_bytes()
 else:
  r=subprocess.run(['curl','-fsSL','--max-time','25','https://raw.githubusercontent.com/LibraryOfCongress/citizen-dj/'+j['sha']+'/'+x['path']],capture_output=True)
  if r.returncode:return (str(f),False,r.stderr.decode()[:200])
  b=r.stdout
 s=hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
 if s!=x['sha']:return (str(f),False,'git blob mismatch')
 f.write_bytes(b)
 return (str(f),True,s)
with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
 for k,r in enumerate(ex.map(download,files)):
  if not r[1] or k%20==0:print(k,r,flush=True)
