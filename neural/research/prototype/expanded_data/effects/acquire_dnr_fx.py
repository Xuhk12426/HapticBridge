import concurrent.futures,hashlib,json,pathlib,subprocess,urllib.request,wave,os
ROOT=pathlib.Path(__file__).resolve().parent
revision='24b089134ed926a364e4d165c47938cc76afbbd1'
plan=json.load(open(ROOT/'dnr_fx_plan.json'))['records']
rawdir=ROOT/'raw'/'dnr_fx';rawdir.mkdir(parents=True,exist_ok=True)
bank=ROOT/'bank'/'dnr_fx';bank.mkdir(parents=True,exist_ok=True)
def get(r):
 try:
  file=rawdir/f'{r["scene"]}-{r["stem"]}.flac'
  url=f'https://huggingface.co/datasets/kwatcharasupat/dnr-v3-multilingual/resolve/{revision}/{r["path"]}'
  if not file.exists():
   req=urllib.request.Request(url,headers={'User-Agent':'HapticBridge research (metadata-selected nonmusic verification)'})
   with urllib.request.urlopen(req,timeout=60) as f: b=f.read(r['bytes']+1)
   assert len(b)==r['bytes'] and hashlib.sha256(b).hexdigest()==r['sha256']
   file.write_bytes(b)
  b=file.read_bytes();assert len(b)==r['bytes'] and hashlib.sha256(b).hexdigest()==r['sha256']
  pcm=subprocess.check_output(['ffmpeg','-v','error','-nostdin','-i',str(file),'-f','s32le','-c:a','pcm_s32le','pipe:1'],timeout=45)
  assert len(pcm)==2_880_000*4
  records=[]
  for x in r['crops']:
   lo=x['start'];hi=x['end'];assert 0<=lo<hi<=2_880_000
   segment=pcm[lo*4:hi*4]
   out=bank/f'{x["id"]}.wav'
   # 24-bit lossless conversion, no normalization/mastering changes; FFmpeg s32le has low byte zero.
   assert all(v==0 for v in segment[::4])
   with wave.open(str(out),'wb') as w:
    w.setparams((1,3,48000,hi-lo,'NONE','not compressed'))
    w.writeframes(bytes(bytearray(v for i,v in enumerate(segment) if i%4!=0)))
   row={k:v for k,v in x.items() if k not in ('start','end')}
   row.update(path=str(out),sha256=hashlib.sha256(out.read_bytes()).hexdigest(),sample_rate=48000,samples=hi-lo,channels=1)
   row['provenance'].update(dnr_revision=revision,dnr_stem_path=r['path'],dnr_stem_sha256=r['sha256'],dnr_stem_bytes=r['bytes'],dnr_stem_source_url=url,
      dnr_exclusive_sample_interval=[lo,hi],aligned_crop_pcm32_sha256=hashlib.sha256(segment).hexdigest(),same_recording_family_as_original_FSD=True)
   records.append(row)
  return records,None
 except Exception as e:return [],{'scene':r['scene'],'stem':r['stem'],'error':str(e)}
records=[];failures=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
 for i,(rows,err) in enumerate(ex.map(get,plan),1):
  if err:failures.append(err)
  records.extend(rows)
  dst=ROOT/'dnr_fx_index.json';temp=dst.with_suffix('.partial');temp.write_text(json.dumps({'records':records,'failures':failures},indent=2));temp.replace(dst)
  print(i,len(plan),'crops',len(records),'errors',failures[-1:] if err else [],'minutes',sum(r['samples']/48000 for r in records)/60,flush=True)
