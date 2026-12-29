"""Resumable, bounded selective ingestion of established speech/effect datasets.

Official FSD50K labels and individual licenses drive selection *before audio
download*. Audio lives outside Git. Never download music from mixed-license
archives. MLS is CC BY 4.0 read speech, not a claim of game dialogue.
"""
import argparse, collections, concurrent.futures, csv, hashlib, io, json, re, time, urllib.request, urllib.parse, zipfile
from pathlib import Path
from local_guard import Guard, atomic, digest, read
from data import asset, audit, put, write_manifest
import soundfile as sf

FSD_REV='ccf1acaff12f3f4a4c10052dddafbb6d22152c9b'
META={'fsd-metadata.zip':('FSD50K.metadata.zip','9a738e032546f9a2c6e3d04566928d04a65fb79b422cc9d78bb781723537bd19',8_000_000),
'fsd-ground.zip':('FSD50K.ground_truth.zip','db2396260a7b1fb06feb6ccac71685794fc89917d71c3a8d64a1de85c2cc0ebf',1_000_000)}
PHYSICAL=set('Vehicle Motor_vehicle_(road) Engine Car Explosion Mechanisms Door Glass Shatter Rail_transport Train Subway_and_metro_and_underground Water Liquid Rain Thunderstorm Thunder Fireworks Gunshot_and_gunfire Fire Walk_and_footsteps Splash_and_splatter Slam Thump_and_thud Wood Knock Run Ocean Wind Crushing Power_tool Drill Accelerating_and_revving_and_vroom Hammer Engine_starting Aircraft Car_passing_by Motorcycle Idling Race_car_and_auto_racing Domestic_sounds_and_home_sounds Tools Drawer_open_or_close Cupboard_open_or_close Sliding_door Boom Crack Sawing Whoosh_and_swoosh_and_swish Rattle Hiss Crackle Tap Squeak Tearing Scraping'.split())
SPEECH=set('Speech Human_voice Female_speech_and_woman_speaking Male_speech_and_man_speaking Whispering Conversation Chatter Child_speech_and_kid_speaking'.split())
FOCUS=['Walk_and_footsteps','Thump_and_thud','Explosion','Engine','Race_car_and_auto_racing','Accelerating_and_revving_and_vroom','Gunshot_and_gunfire','Door','Shatter','Thunder','Water','Hammer','Crushing','Slam','Wood','Whoosh_and_swoosh_and_swish','Power_tool','Train','Fire','Vehicle','Mechanisms','Speech','Conversation','Whispering']
SPEECH_SPECIFIC=('Whispering','Conversation','Chatter','Child_speech_and_kid_speaking',
                 'Female_speech_and_woman_speaking','Male_speech_and_man_speaking','Speech')
PHYSICAL_SPECIFIC=('Race_car_and_auto_racing','Accelerating_and_revving_and_vroom','Car_passing_by',
                   'Engine_starting','Idling','Motorcycle','Glass','Shatter','Walk_and_footsteps',
                   'Drawer_open_or_close','Cupboard_open_or_close','Sliding_door','Power_tool','Drill',
                   'Train','Aircraft','Rail_transport','Slam','Thump_and_thud','Hammer','Knock',
                   'Splash_and_splatter','Thunderstorm','Thunder','Rain','Crushing','Scraping',
                   'Sawing','Whoosh_and_swoosh_and_swish','Squeak','Rattle','Hiss','Crackle','Tap',
                   'Explosion','Fireworks','Gunshot_and_gunfire','Fire','Engine','Door','Water',
                   'Vehicle','Mechanisms')
def source_category(tags,role,policy='legacy'):
    if policy=='legacy':order=FOCUS
    elif policy=='specific-v1':order=SPEECH_SPECIFIC if role=='dialogue' else PHYSICAL_SPECIFIC
    else:raise ValueError('unknown source category policy')
    return next((x for x in order if x in tags),None)

MUSIC_RE=re.compile(r'\b(music|musical|melody|song|guitar|piano|singing|soundtrack|remix|beat|instrument|rap)\b',re.I)

def get(url,cap,attempts=3):
    for i in range(attempts):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'HapticBridge research dataset acquisition'}),timeout=35) as r:b=r.read(cap+1)
            if len(b)>cap:raise ValueError('download exceeds cap')
            return b
        except Exception:
            if i+1==attempts:raise
            time.sleep(i+1)

def metadata(root):
    for name,(remote,sha,cap) in META.items():
        p=root/name
        if not p.exists():put(p,get('https://zenodo.org/records/4060432/files/'+remote+'?download=1',cap))
        if digest(p)!=sha:raise ValueError('upstream metadata identity changed')

def candidates(root,count,role_filter=None,exclude_ids=(),partition="dev",exclude_groups=(),existing_group_counts=None,category_policy="legacy"):
    if partition not in ("dev","eval"):raise ValueError("unsupported FSD50K partition")
    metadata(root)
    info=json.loads(zipfile.ZipFile(root/'fsd-metadata.zip').read(f'FSD50K.metadata/{partition}_clips_info_FSD50K.json'))
    labels=list(csv.DictReader(io.StringIO(zipfile.ZipFile(root/'fsd-ground.zip').read(f'FSD50K.ground_truth/{partition}.csv').decode())))
    bucket=collections.defaultdict(list)
    for r in labels:
        if partition=='dev' and r['split']!='train':continue
        m=info[r['fname']];lic=m['license']
        license='CC0-1.0' if '/publicdomain/zero/1.0' in lic else 'CC-BY-3.0' if '/licenses/by/3.0' in lic else 'CC-BY-4.0' if '/licenses/by/4.0' in lic else None
        if not license:continue
        tags=set(r['labels'].split(','))
        role='physical' if tags<=PHYSICAL else 'dialogue' if tags<=SPEECH else None
        if not role or (role_filter and role!=role_filter) or not tags or MUSIC_RE.search(' '.join([m['title'],*m['tags']])):continue
        cat=source_category(tags,role,category_policy)
        if not cat:continue
        ident=r['fname']
        if 'fsd-'+ident in exclude_ids or 'FSD50K:'+m['uploader'] in exclude_groups:continue
        url=f'https://huggingface.co/datasets/Fhrozen/FSD50k/resolve/{FSD_REV}/clips/{partition}/{ident}.wav'
        bucket[cat].append(dict(id='fsd-'+ident,url=url,license=license,role=role,group='FSD50K:'+m['uploader'],credit=f"{m['uploader']} / Freesound {ident}; https://freesound.org/people/{urllib.parse.quote(m['uploader'])}/sounds/{ident}/ ; official FSD50K metadata {lic}",category=cat,labels=sorted(tags),revision=FSD_REV,suffix='.wav',split='train' if partition=='dev' else 'validation'))
    # Deterministic round robin across categories, cap per source uploader.
    for rows in bucket.values():rows.sort(key=lambda r:hashlib.sha256(r['id'].encode()).hexdigest())
    result=[];seen=collections.Counter(existing_group_counts or {})
    while bucket and len(result)<count:
        for k in sorted(list(bucket)):
            rows=bucket[k]
            while rows and seen[rows[0]['group']]>=8:rows.pop(0)
            if not rows:del bucket[k];continue
            row=rows.pop(0);result.append(row);seen[row['group']]+=1
            if len(result)>=count:break
    return result

def mls(root,per_lang):
    def language(lang):
        rows=[];errors=[];by=collections.Counter()
        for offset in (0,1000,5000,15000,30000,60000,100000,200000):
            if len(rows)>=per_lang:break
            url=f'https://datasets-server.huggingface.co/rows?dataset=facebook%2Fmultilingual_librispeech&config={lang}&split=train&offset={offset}&length=30'
            cache=root/f'mls-{lang}-{offset}.json'
            try:
                # Refresh signed row URLs, but retain metadata for diagnosis.
                d=json.loads(get(url,2_000_000)); atomic(cache,d)
            except Exception as e:errors.append([lang,offset,str(e)]);continue
            for entry in d.get('rows',[]):
                r=entry['row'];speaker=r['speaker_id'];group='MLS:'+speaker
                if by[group]>=4 or not 1<=r['audio_duration']<=20:continue
                audio=r['audio'][0]['src'];revision=audio.split('/--/')[1]
                rows.append(dict(id='mls-'+lang+'-'+r['id'],url=audio,license='CC-BY-4.0',role='dialogue',group=group,credit=f"Multilingual LibriSpeech (Pratap et al.), {lang}, speaker {speaker}, {r['original_path']}; https://openslr.org/94",revision=revision,suffix='.opus',category=lang,dataset_row=entry['row_idx']))
                by[group]+=1
                if len(rows)>=per_lang:break
        return rows,errors
    rows=[];errors=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=7) as pool:
        for rr,ee in pool.map(language,('german','french','spanish','italian','dutch','portuguese','polish')):
            rows.extend(rr);errors.extend(ee)
    atomic(root/'mls-queries.json',dict(errors=errors,count=len(rows)))
    return rows

MUSAN_REV='3edcfdf89b56dbe6a395ff29f9c29489e03d1321'
MUSAN_IDS={'0017','0032','0064','0074','0058','0029','0073','0062','0061','0048','0006','0033','0004','0066'}
def musan(root):
    # Only individually documented physical SoundBible recordings. Do not
    # fetch the full music-containing archive or classify generic noise as
    # a physical effect. The published MUSAN source is 16kHz mono.
    rights=get(f'https://huggingface.co/datasets/FluidInference/musan/resolve/{MUSAN_REV}/noise/sound-bible/LICENSE',150_000).decode()
    put(root/'musan-sound-bible-license.txt',rights.encode());rows=[]
    for block in rights.split('='*72):
        ident=re.search(r'noise-sound-bible-(\d+)',block);title=re.search(r'Title: (.*)',block);lic=re.search(r'License: (.*)',block)
        if not ident or ident.group(1) not in MUSAN_IDS or not title or not lic:continue
        rights_name=lic.group(1).strip()
        license='CC-BY-3.0' if rights_name=='Attribution 3.0' else 'PD-US (MUSAN source attribution)' if rights_name=='Public Domain' else None
        if not license:continue
        name=ident.group();rows.append(dict(id='musan-'+name,url=f'https://huggingface.co/datasets/FluidInference/musan/resolve/{MUSAN_REV}/noise/sound-bible/{name}.wav',license=license,role='physical',group='MUSAN:SoundBible',credit=block.strip(),category=title.group(1),revision=MUSAN_REV,suffix='.wav'))
    return rows

def fetch(root,r):
    p=root/(r['id']+r['suffix']);state=p.with_suffix(p.suffix+'.json')
    # Signed URLs expire; use stable source identity and recorded digest,
    # not stale download URLs for resumption.
    if state.exists():
        s=read(state)
        if not p.exists() or digest(p)!=s['sha256'] or s['id']!=r['id'] or s['revision']!=r['revision']:raise ValueError('cached identity changed')
    else:
        blob=get(r['url'],3_000_000)
        with sf.SoundFile(io.BytesIO(blob)) as f:
            if not .05<=len(f)/f.samplerate<=35:raise ValueError('duration cap')
        put(p,blob);atomic(state,dict(id=r['id'],revision=r['revision'],sha256=digest(p)))
    # Do not record ephemeral credentials or signed URLs in project manifests.
    origin=r['url'].split('?')[0]
    return asset(p,'FSD50K' if r['id'].startswith('fsd-') else 'MUSAN' if r['id'].startswith('musan-') else 'MLS',origin,r['revision'],r['license'],r['role'],r['group'],r.get('split','train'),credit=r['credit'],category=r['category'],dataset_id=r['id'],official_labels=r.get('labels',[]))

def main(base,root,count,per_lang,include_musan=False,role_filter=None,category_policy='specific-v1'):
    root.mkdir(exist_ok=True,parents=True);g=Guard(root)
    old=[json.loads(l) for l in (base/'manifest.jsonl').open()]
    # Absolute uploader cap applies across repeated expansions, not only
    # within a single invocation. Distinct ID count avoids snapshot inflation.
    existing=collections.defaultdict(set)
    for r in old:
        if r.get('eligible') is True and not r.get('reasons') and isinstance(r.get('dataset_id'),str) and r['dataset_id'].startswith('fsd-'):
            existing[r['group']].add(r['dataset_id'])
    plan=candidates(root,count,role_filter,{r.get('dataset_id') for r in old},
                    existing_group_counts={k:len(v) for k,v in existing.items()},category_policy=category_policy)
    if per_lang:plan+=mls(root,per_lang)
    if include_musan:plan+=musan(root)
    # FSD waveform cap is per asset. No large archives retained.
    g.reserve(len(plan)*3_000_000)
    atomic(root/'selection.json',[{k:v for k,v in r.items() if k!='url'} for r in plan])
    ok=[r for r in old if r['eligible'] and not r.get('reasons')]
    if any(digest(Path(r['path']))!=r['sha256'] for r in ok):raise ValueError('base identity changed')
    new=[];failed=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        jobs={pool.submit(fetch,root,r):r for r in plan}
        for job in concurrent.futures.as_completed(jobs):
            r=jobs[job]
            try:new.append(job.result())
            except Exception as e:failed.append(dict(id=r['id'],failure=str(e)))
            if (len(new)+len(failed))%25==0:
                print('acquisition',len(new),len(failed),len(plan),flush=True)
                atomic(root/'progress.json',dict(acquired=len(new),failures=failed,requested=len(plan)))
    combined=list(audit(ok+sorted(new,key=lambda r:r['dataset_id']),g))+[r for r in old if r not in ok]
    write_manifest(root,combined)
    planned_ids={r['id'] for r in plan};accepted=[r for r in combined if r.get('dataset_id') in planned_ids and not r.get('reasons')]
    atomic(root/'acquisition.json',dict(requested=len(plan),downloaded=len(new),accepted=len(accepted),failures=failed,by_role=dict(collections.Counter(r['label'] for r in accepted)),by_source=dict(collections.Counter(r['source'] for r in accepted)),seconds=sum(r['duration'] for r in accepted),uploader_families=len({r['group'] for r in accepted})))
    print('accepted',len(accepted),'failed',len(failed),flush=True)
def reserved_plan(root,count,ids,groups,dialogue_partition='eval'):
    if dialogue_partition not in ('eval','dev'):raise ValueError('unknown reserved dialogue partition')
    plan=[]
    if dialogue_partition=='eval':
        for role in ('physical','dialogue'):
            plan+=candidates(root,count,role,ids,'eval',groups)
    else:
        # Official speech eval exhausted: explicitly reserve unseen dev
        # families for our project, not claim upstream evaluation membership.
        # Reserve scarce spoken uploaders before selecting physical families.
        dialogue=candidates(root,count,'dialogue',ids,'dev',groups,category_policy='specific-v1')
        for r in dialogue:r.update(split='validation',upstream_partition='FSD50K dev/train; project reserve only')
        plan+=dialogue
        physical=candidates(root,count,'physical',ids|{r['id'] for r in dialogue},'eval',groups|{r['group'] for r in dialogue},category_policy='specific-v1')
        for r in physical:r['upstream_partition']='FSD50K official eval; project reserve'
        plan+=physical
    return plan

def reserve_eval(root,prior,count,dialogue_partition="eval"):
    """Official evaluation partition, disjoint from every existing uploader
    and identifier. No new file is exposed to training. Prior raw recordings
    need not be restored to reject exact or fingerprint-matched duplicates;
    approximate duplicate detection without prior vectors is conservative.
    This is a reserved evaluation set, not a claim of foundation-model
    pretraining independence.
    """
    root.mkdir(exist_ok=True,parents=True);g=Guard(root)
    old=[json.loads(l) for l in prior.open()];groups={r['group'] for r in old};ids={r.get('dataset_id') for r in old}
    plan=reserved_plan(root,count,ids,groups,dialogue_partition)
    if not plan:raise ValueError('no rights-screened unseen FSD groups')
    g.reserve(len(plan)*3_000_000);atomic(root/'selection.json',[{k:v for k,v in r.items() if k!='url'} for r in plan])
    accepted=[];failed=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        jobs={pool.submit(fetch,root,r):r for r in plan}
        for job in concurrent.futures.as_completed(jobs):
            try:
                row=job.result()
                if 'upstream_partition' in jobs[job]:row['upstream_partition']=jobs[job]['upstream_partition']
                accepted.append(row)
            except Exception as e:failed.append(dict(id=jobs[job]['id'],error=str(e)))
    prior_sha={r.get('sha256') for r in old};prior_fp={r.get('fingerprint') for r in old};prior_sketch={r.get('sketch') for r in old if isinstance(r.get('sketch'),str)}
    rows=list(audit(sorted(accepted,key=lambda r:r['dataset_id']),g))
    for r in rows:
        if r.get('sha256') in prior_sha or r.get('fingerprint') in prior_fp or (isinstance(r.get('sketch'),str) and r['sketch'] in prior_sketch):
            r['split']='quarantine';r['reasons'].append('prior corpus duplicate or matching sketch')
    write_manifest(root,rows);valid=[r for r in rows if r['split']=='validation' and not r['reasons']]
    atomic(root/'acquisition.json',dict(prior=digest(prior),requested=len(plan),downloaded=len(accepted),accepted=len(valid),failures=failed,by_role=dict(collections.Counter(r['label'] for r in valid)),uploader_families=len({r['group'] for r in valid}),seconds=sum(r['duration'] for r in valid),reserved=True,**({'dialogue_partition':dialogue_partition} if dialogue_partition!='eval' else {})))
    print('reserved',len(valid),'failed',len(failed),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('base',type=Path);p.add_argument('root',type=Path);p.add_argument('--fsd',type=int,default=512);p.add_argument('--mls-per-language',type=int,default=24);p.add_argument('--musan',action='store_true');p.add_argument('--role',choices=('physical','dialogue'));p.add_argument('--reserved-eval',action='store_true');p.add_argument('--dialogue-partition',choices=('dev','eval'),default='eval');p.add_argument('--category-policy',choices=('legacy','specific-v1'),default='specific-v1');a=p.parse_args()
    if a.reserved_eval:reserve_eval(a.root.resolve(),a.base.resolve()/'manifest.jsonl',a.fsd,a.dialogue_partition)
    else:main(a.base.resolve(),a.root.resolve(),a.fsd,a.mls_per_language,a.musan,a.role,a.category_policy)
