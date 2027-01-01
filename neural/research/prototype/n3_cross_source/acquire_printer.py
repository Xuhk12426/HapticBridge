import urllib.request,zipfile,hashlib,os,pathlib,json,csv,subprocess
root=pathlib.Path(os.environ['HB_N3_DATA_ROOT']).resolve()/'n3-printer';root.mkdir(mode=0o700,exist_ok=True);u='https://zenodo.org/records/13329934/files/12_retraction_test.zip?download=1';size=85141007;expected='e5624763528a20804481219a1ea61a56'
z=root/'12_retraction_test.zip';tmp=z.with_suffix('.partial');h=hashlib.md5();sha=hashlib.sha256();n=0
with urllib.request.urlopen(u,timeout=90) as r,open(tmp,'xb') as f:
 os.chmod(tmp,0o600)
 while True:
  b=r.read(1024*1024)
  if not b:break
  f.write(b);n+=len(b);h.update(b);sha.update(b)
assert n==size and h.hexdigest()==expected
os.rename(tmp,z);print('ARCHIVE',n,h.hexdigest(),sha.hexdigest(),flush=True)
rows=[]
with zipfile.ZipFile(z) as f:
 for info in f.infolist():
  pp=pathlib.PurePosixPath(info.filename)
  if 'Teensy' not in pp.parts or pp.suffix not in ('.mp3','.csv'):continue
  split='train' if 'Bambu_A1mini' in pp.parts else 'sealed-test';p=root/split/pp.parts[3];p.mkdir(parents=True,exist_ok=True,mode=0o700);dest=p/pp.name
  d=f.read(info);assert len(d)==info.file_size
  with open(dest,'xb') as out:os.chmod(dest,0o600);out.write(d)
  row={'path':str(dest.relative_to(root)),'sha256':hashlib.sha256(d).hexdigest(),'bytes':len(d),'split':split}
  if split=='train':
   if pp.suffix=='.mp3':
    probe=subprocess.run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(dest)],check=True,capture_output=True)
    j=json.loads(probe.stdout);row['sample_rate']=j['streams'][0]['sample_rate'];row['channels']=j['streams'][0]['channels'];row['duration']=j['format']['duration']
    subprocess.run(['ffmpeg','-v','error','-i',str(dest),'-f','null','-'],check=True,capture_output=True)
   else:
    with open(dest) as src:
     reader=csv.reader(src);row['columns']=next(reader);first=next(reader);count=1;last=first
     for line in reader:count+=1;last=line
     row.update(samples=count,first_timestamp=first[0],last_timestamp=last[0])
  rows.append(row)
report={'doi':'10.5281/zenodo.13329934','license':'CC-BY-4.0','url':u,'archive_md5':expected,'archive_sha256':sha.hexdigest(),'rows':rows,'limitation':'start/stop nominal sync, Teensy 500Hz acceleration m/s², no shared-clock or controller calibration evidence; single mechanism; A1mini train / P1P sealed independent printer'}
with open(root/'receipt.json','x') as f:os.chmod(root/'receipt.json',0o600);json.dump(report,f,indent=2)
print(json.dumps(report),flush=True)
