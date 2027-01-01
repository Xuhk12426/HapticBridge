import pathlib,json,re,hashlib,subprocess,os,html
P=pathlib.Path
os.umask(0o077)
raw=P('commons-audio');raw.mkdir(exist_ok=True)
wanted={'File:Arpeggio Dreamer.ogg':'dolphinana','File:Careful palindromes (disquiet0344).ogg':'mesostic','File:Friendly Evil Gangsta Synth Hip Hop.ogg':'mesostic','File:Thoughtness.ogg':'kian-moretz','File:Wikipedia guitar solo.ogg':'leechfoot'}
m=json.load(open('commons_music_meta.json'))['query']['pages']
rows=[]
for x in m.values():
 if x['title'] not in wanted:continue
 i=x['imageinfo'][0];e=i['extmetadata'];desc=e['ImageDescription']['value'];f=wanted[x['title']]
 assert e['LicenseShortName']['value']=='CC0' and 'own-work' in e['Credit']['value']
 assert re.fullmatch('[a-f0-9]{40}',i['sha1'])
 rows.append({'id':'commons:'+str(x['pageid']),'role':'music','family':'commons:'+f,'families':['creator:'+f],'split':'train','rights':'CC0 exact creator own work dedication; original composition using creator instrumentation or own guitar solo.', 'provenance':{'collection':'Wikimedia Commons creator own work','page':i['descriptionurl'],'title':x['title'],'artist_html':e['Artist']['value'],'description':desc,'publisher_sha1':i['sha1'],'publisher_bytes':i['size'],'license_url':e['LicenseUrl']['value']},'url':i['url']})
P('commons-plan.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
for x in rows:
 try:
  p=raw/(x['id'].replace(':','-')+'.ogg')
  subprocess.run(['curl','-fsSL','--max-time','75','-o',str(p),x['url']],check=True)
  b=p.read_bytes();assert len(b)==x['provenance']['publisher_bytes'] and hashlib.sha1(b).hexdigest()==x['provenance']['publisher_sha1']
  info=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','a:0','-show_entries','stream=sample_rate,channels','-of','json',str(p)]))['streams'][0]
  q=subprocess.run(['ffmpeg','-v','error','-xerror','-threads','1','-i','pipe:0','-map','0:a:0','-f','f32le','pipe:1'],input=b,capture_output=True)
  assert q.returncode==0 and not q.stderr
  c=int(info['channels']);sr=int(info['sample_rate']);assert c in (1,2) and len(q.stdout)%(4*c)==0
  x.update(path=str(p.resolve()),sha256=hashlib.sha256(b).hexdigest(),sample_rate=sr,channels=c,samples=len(q.stdout)//(4*c))
  print('ok',x['id'],x['samples']/sr,flush=True)
 except Exception as e:
  print('fail',x['id'],repr(e),flush=True)
  continue
 P('commons-bank.json').write_text(json.dumps({'records':[a for a in rows if 'sha256' in a]},ensure_ascii=False,indent=2))
