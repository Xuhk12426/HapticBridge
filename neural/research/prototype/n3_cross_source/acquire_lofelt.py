"""Acquire only source-attributed nonmusic Lofelt authored audio/haptic pairs.
Pack-level attribution explicitly lists modified CC0 recordings. Exact original
file→edited variant identity is not published; these are conditional diagnostic
sources, not final independently qualified model-training data.
"""
import pathlib,urllib.request,hashlib,os,concurrent.futures,json,subprocess
root=pathlib.Path(os.environ['HB_N3_DATA_ROOT']).resolve()/'n3-authored-meta';root.mkdir(mode=0o700,exist_ok=True)
rev='5e5866386ffd51a938200299cd5d0a4851dbaa0c'
prefix='interfaces/unity/NiceVibrations/Assets/NiceVibrations/HapticSamples/'
url='https://raw.githubusercontent.com/Lofelt/NiceVibrations/'+rev+'/'
sources={
 'Objects/Woodsaw1':('wood-saw','Pingel','WoodSaw1.wav','9886'),
 'Objects/Hammer1':('hammer','Dvideoguy','Hammering.wav','207782'),
 'Nature/CatPurr1':('biological-purr','the_semen_incident','loud_cat_purring.wav','155651'),
 'Nature/RainonUmbrella1':('rain-contact','ivolipa','Rain_Falling_On_Umbrella.wav','329112'),
 'Nature/RaininCar1':('rain-contact','jakobhandersen','Rain on car roof.wav','73260'),
 'Objects/Flashlight1':('switch-click','Marissrar','Flashlight clicking.wav','366897'),
}
tree=json.loads(pathlib.Path(__file__).with_name('lofelt-source-pins.json').read_text())
def fetch(path):
 b=urllib.request.urlopen(url+path,timeout=45).read();h=hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest();assert h==tree[path]
 return b,h
p=root/'selected-lofelt';p.mkdir(mode=0o700,exist_ok=False)
for lic in ('LICENSE.md',prefix+'HapticPackCClicense.txt'):
 b,h=fetch(lic);f=p/pathlib.PurePosixPath(lic).name
 with open(f,'xb') as o:os.chmod(f,0o600);o.write(b)
def pair(item):
 name,(family,creator,title,sid)=item;f=p/name.replace('/','_');f.mkdir(mode=0o700)
 rows=[]
 for ext in ('.haptic','.wav'):
  path=prefix+name+ext;b,h=fetch(path);dest=f/('clip'+ext)
  if ext=='.haptic':
   j=json.loads(b);meta=j['metadata'];assert 'Lofelt' in meta['editor'];env=j['signals']['continuous']['envelopes'];amp=env['amplitude'];freq=env.get('frequency',[]);extra={'version':j['version'],'project':meta.get('project'),'authoring_source_basename':meta.get('source','').rsplit('/',1)[-1],'amplitude_points':len(amp),'frequency_points':len(freq),'duration_seconds':amp[-1]['time'],'amplitude_min':min(x['amplitude'] for x in amp),'amplitude_max':max(x['amplitude'] for x in amp),'has_emphasis':any('emphasis' in x for x in amp)}
  else:
   extra={}
  with open(dest,'xb') as o:os.chmod(dest,0o600);o.write(b)
  if ext=='.wav':
   probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(dest)]))['streams'][0];extra={'rate':probe['sample_rate'],'channels':probe['channels'],'duration_seconds':float(probe['duration']),'codec':probe['codec_name']};subprocess.run(['ffmpeg','-v','error','-threads','1','-i',str(dest),'-f','null','-'],check=True,capture_output=True)
  rows.append(dict(path=str(dest.relative_to(p)),repo_path=path,git_blob=h,bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),**extra))
 r={'family':family,'name':name,'scope':'train-only diagnostic exposure; no held-out claim','candidate_source_creator':creator,'candidate_source_title':title,'candidate_original_id':sid,'source_url':f'https://freesound.org/people/{creator}/sounds/{sid}/','source_license':'CC0','mapping_limit':'Pack attribution unique source category, Lofelt metadata only edited working-file basename, exact original→modified waveform mapping not published','rows':rows}
 print(json.dumps(r),flush=True);return r
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:rows=list(pool.map(pair,sources.items()))
receipt={'repo':'https://github.com/Lofelt/NiceVibrations','revision':rev,'repo_license':'MIT','license_note':'HapticPackCClicense.txt lists modified Freesound sources, broad header mentions NC/BY3; selected category attribution unique and original publisher page confirms CC0; exact modified-source match is not published. No claim all packs are eligible. Final commercial model training requires independent review of exact mapping. All source recordings are nonmusic.', 'rows':rows}
with open(p/'receipt.json','x') as o:os.chmod(p/'receipt.json',0o600);json.dump(receipt,o,indent=2)
