import json,re,unicodedata,hashlib
from pathlib import Path
import collections
exec(open('assess_jukebox.py').read())
def norm(s):
 return re.sub('[^a-z0-9]+',' ',unicodedata.normalize('NFKD',s).encode('ascii','ignore').decode().lower()).strip()
reserved={norm(k) for k in json.load(open('dnr_reserved_artist_names.json'))}
r=[]
fmagroups={
'113945':('cc0-instrument-contest-2015','dev'),'114562':('cc0-instrument-contest-2015','dev'),'114772':('cc0-instrument-contest-2015','dev'),'115249':('cc0-instrument-contest-2015','dev'),
'166066':('rafael-archangel','train'),'166071':('rafael-archangel','train'),'166083':('rafael-archangel','train'),'166064':('rafael-archangel','train'),
'117105':('cc0-classical-contest-2015','train'),'117298':('cc0-classical-contest-2015','train'),
'170754':('stenifer','dev'),'115687':('zaire','train'),'161439':('keith-jars','train'),'180708':('john-bartmann','train'),'115766':('zoliborz','train'),'65678':('kimiko-ishizaka','dev')}
for id,(family,split) in fmagroups.items():
 uid='fma-'+id; meta=Path(f'fma_meta/{uid}.md').read_text(); get=lambda k:json.loads(re.search('^'+k+': (.*)$',meta,re.M).group(1))
 assert norm(get('contributors')) not in reserved
 assert 'dedicated to the public domain by its creator' in get('rights')
 r.append(dict(id=uid,role='music',family='fma:'+family,families=['fma:'+family,'artist:'+norm(get('contributors'))],split=split,rights=get('rights'),provenance=dict(collection='Citizen DJ Free Music Archive',page='https://citizen-dj.labs.loc.gov/items/loc-fma/'+uid+'/',source_url=get('source_url'),title=get('title'),artist=get('contributors'),genre=get('subjects'),rights_explanation=get('rights_explanation'),metadata_sha256=hashlib.sha256(meta.encode()).hexdigest(),publisher_metadata_commit='216bda2dc80b4ec53b3d279d67923eea020dcce7'),url='https://s3.amazonaws.com/citizen-dj-assets.labs.loc.gov'+get('stream_url')))
# Use named contributor and matrix families. Reserve all recordings with shared
# dev composers or performer IDs. Also prevent classical contest composition
# overlap and the prior DnR exact Mendelssohn exposure.
def contributors(x):
 return {'person:'+norm(k['Name']) for k in x['Contributors']}
def composer(x):return next(k['Name'] for k in x['Contributors'] if k['Role']=='Composer')
z=[x for x in z if not any(norm(k['Name']) in reserved or norm(k['Name']).startswith('victor ') for k in x['Contributors']) and composer(x) not in {'Mendelssohn-Bartholdy, Felix','Waldteufel, Emil'}]
# Dev panel prioritizes diverse composers while limiting cross-partition exclusions.
# Greedy choose metadata-only candidates with low overlap, unique composer, unique artist.
dev=[]; used=set()
for i in range(8):
 opts=[x for x in z if not contributors(x)&used]
 if not opts:break
 x=min(opts,key=lambda x:(sum(bool(contributors(x)&contributors(y)) for y in z),hashlib.sha256(x['Id'].encode()).hexdigest()))
 dev.append(x['Id']);used|=contributors(x)
manifest={x[1]:x for x in json.load(open('jukebox_manifest.json'))['rows']}
for x in z:
 split='dev' if x['Id'] in dev else 'reserve' if contributors(x)&used else 'train'
 if split=='reserve':continue
 a=manifest.get(x['Id'])
 if not a:continue
 # Jukebox recordings archive published pre-1923 items; all underlying selected
 # named known scores by composers deceased before 1916 predate the cutoff.
 families=sorted(contributors(x)|{'matrix:'+str(x['Recording_matrix_number'])})
 r.append(dict(id='jukebox-'+str(x['Recording_take_id']),role='music',family='composer:'+norm(composer(x)),families=families,split=split,rights='US public domain: named identifiable pre-1923 composition by historical composer; 1900-1922 recording, National Jukebox data package public domain determination.',provenance=dict(collection='LOC National Jukebox Data Package',page=x['Url'],rights_policy='https://data.labs.loc.gov/jukebox/',title=x['Title'],date=x['Date'],contributors=x['Contributors'],matrix=x['Recording_matrix_number'],publisher_md5=a[2],publisher_bytes=a[3]),url='https://'+a[4]))
for split in ('train','dev'):
 print(split,collections.Counter(x['provenance']['collection'] for x in r if x['split']==split))
assert not ({f for x in r if x['split']=='train' for f in x['families']}&{f for x in r if x['split']=='dev' for f in x['families']})
Path('plan.json').write_text(json.dumps(r,indent=2,ensure_ascii=False))
