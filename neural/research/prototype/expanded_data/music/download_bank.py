import json,hashlib,subprocess,pathlib,re,os,concurrent.futures
P=pathlib.Path
os.umask(0o077)
raw=P('audio');raw.mkdir(exist_ok=True)
out=P('records');out.mkdir(exist_ok=True)
def work(row):
 id=row['id'];p=raw/f'{id}.mp3';h=raw/f'{id}.headers'
 f=out/f'{id}.json'
 if f.exists() and p.exists():
  v=json.loads(f.read_text())
  if hashlib.sha256(p.read_bytes()).hexdigest()==v['sha256']:return ('cached',id,v['samples']/v['sample_rate'])
 tmp=p.with_suffix('.partial')
 try:
  subprocess.run(['curl','--connect-timeout','12','--max-time','80','--retry','1','--fail','--silent','--show-error','--location','-D',str(h),'-o',str(tmp),row['url']],check=True,capture_output=True)
  b=tmp.read_bytes(); md5=hashlib.md5(b).hexdigest();sha=hashlib.sha256(b).hexdigest()
  if 'publisher_md5' in row['provenance']:
   assert md5==row['provenance']['publisher_md5'] and len(b)==row['provenance']['publisher_bytes']
  else:
   # Exact item URL and singlepart ETag; check publisher bytes.
   headers=h.read_text().lower();etag=re.findall(r'^etag:\s*"([0-9a-f]{32})"\s*$',headers,re.M); lens=re.findall(r'^content-length:\s*(\d+)\s*$',headers,re.M)
   assert etag and etag[-1]==md5 and lens and int(lens[-1])==len(b)
   row['provenance'].update(publisher_etag_md5=etag[-1],publisher_bytes=len(b))
  streams=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','a:0','-show_entries','stream=sample_rate,channels','-of','json',str(tmp)]))['streams']
  sr=int(streams[0]['sample_rate']);ch=int(streams[0]['channels'])
  # Seekless decode exactly mirrors training loader.
  pcm=subprocess.check_output(['ffmpeg','-v','error','-threads','1','-i','pipe:0','-map','0:a:0','-f','f32le','pipe:1'],input=b)
  assert len(pcm)>0 and len(pcm)%(4*ch)==0 and ch in (1,2)
  tmp.rename(p)
  row.update(path=str(p.resolve()),sha256=sha,sample_rate=sr,channels=ch,samples=len(pcm)//(4*ch))
  f.write_text(json.dumps(row,ensure_ascii=False))
  return ('ok',id,row['samples']/sr)
 except Exception as e:
  if tmp.exists():tmp.unlink()
  return ('FAIL',id,str(e)[:180],str(getattr(e,'stderr',b''))[:200])
rows=json.load(open('plan.json'))
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
 for a in ex.map(work,rows): print(*a,flush=True)
rr=[json.loads(p.read_text()) for p in sorted(out.glob('*.json'))]
P('music-bank.json').write_text(json.dumps({'records':rr},indent=2,ensure_ascii=False))
