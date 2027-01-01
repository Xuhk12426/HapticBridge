import urllib.request,urllib.parse,json,hashlib,pathlib,os,subprocess,concurrent.futures,numpy as np,io,csv
root=pathlib.Path(os.environ['HB_N3_DATA_ROOT']).resolve()/'n3-offis';root.mkdir(mode=0o700,exist_ok=True)
rev='894600ffac70c55ee45402f56fe0cbdbc1c6dba2'
api='https://api.github.com/repos/offis/FBS-Ability_Haptic-Dataset/git/trees/'+rev+'?recursive=1'
base='https://raw.githubusercontent.com/offis/FBS-Ability_Haptic-Dataset/'+rev+'/'
d=json.load(urllib.request.urlopen(api,timeout=30)); assert not d['truncated']
materials={'Ceramic':'train','Denim':'train','Glass':'train','Leather':'train','Metal':'train','Plastic':'train','Felt':'dev','Stone':'dev','Water':'sealed-test','Wood':'sealed-test'}
selection=[]
for x in d['tree']:
 p=x['path'];pp=pathlib.PurePosixPath(p)
 if '02_Complete_Scheme' in p and 'Real_Recording_' in p and pp.suffix in ('.wav','.npy'):selection.append((x,materials[pp.parts[2]]))
 elif p in ['README.md','LICENSE.txt','Prompts_and_Implementation/Overview of the Audio-to-Haptic-Conversion Process.pdf','Data_Analysis/01_Violin_Plots/study_rankings.csv']:selection.append((x,'provenance' if 'rankings.csv' not in p else 'sealed-ratings'))
assert len(selection)==24,len(selection)
def get(arg):
 x,split=arg;p=x['path'];data=urllib.request.urlopen(base+urllib.parse.quote(p),timeout=45).read()
 assert len(data)==x['size'] and hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==x['sha']
 dest=root/split/pathlib.PurePosixPath(p).name;dest.parent.mkdir(exist_ok=True,mode=0o700)
 with open(dest,'xb') as f:os.chmod(dest,0o600);f.write(data)
 rec={'path':str(dest.relative_to(root)),'source_path':p,'git_blob':x['sha'],'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'split':split}
 if split in ('train','dev'):
  if dest.suffix=='.wav':
   a=json.loads(subprocess.run(['ffprobe','-v','error','-show_streams','-of','json',str(dest)],capture_output=True,check=True).stdout)['streams'][0]
   rec.update(rate=a['sample_rate'],channels=a['channels'],duration=a['duration'])
   subprocess.run(['ffmpeg','-v','error','-i',str(dest),'-f','null','-'],capture_output=True,check=True)
  elif dest.suffix=='.npy':
   a=np.load(io.BytesIO(data),allow_pickle=False);assert np.isfinite(a).all()
   rec.update(shape=list(a.shape),dtype=str(a.dtype),seconds_at_10kHz=int(a.size)/10000,peak=float(np.abs(a).max()))
 print(rec['path'],rec['bytes'],flush=True)
 return rec
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool: rows=list(pool.map(get,selection))
r={'license':'Apache-2.0','rev':rev,'repo':'https://github.com/offis/FBS-Ability_Haptic-Dataset','material_split':materials,'rows':rows,'limitations':'Authors’ real finger interaction audio; generated first-channel crop, 10 kHz resample, 300Hz LP, peak normalization, nonlinear compression; no physical acceleration target. 8 participants ratings are repeated within subjects, sealed as a whole until independent review. No AI-generated or literature-derived data fetched.'}
with open(root/'receipt.json','x') as f:os.chmod(root/'receipt.json',0o600);json.dump(r,f,indent=2)
print('COMPLETE',len(rows),sum(x['bytes'] for x in rows),flush=True)
