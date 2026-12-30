#!/usr/bin/env python3
"""Private early-HUD checkpoint. Never a qualification receipt or model input.
Read only committed, exact-bound derived records and a genuine game-generated
save after visible Save completion; no assets, executable, audio, or secret keys.
"""
import argparse, hashlib, json, os, pathlib, re, stat, zipfile, datetime
p=argparse.ArgumentParser();p.add_argument('profile_root',type=pathlib.Path);p.add_argument('binding',type=pathlib.Path);p.add_argument('receipt',type=pathlib.Path);p.add_argument('save',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);p.add_argument('--game-exe',required=True,type=pathlib.Path);p.add_argument('--completed-run',type=pathlib.Path);p.add_argument('--producer-log',type=pathlib.Path);a=p.parse_args()
if a.output.exists() or a.save.is_symlink() or a.profile_root.is_symlink() or not re.fullmatch(r'SAVE\d+',a.save.name):raise ValueError('Fresh output and ordinary game-generated SAVE directory required')
sha=lambda b:hashlib.sha256(b).hexdigest()
def stable(path,cap,with_stat=False):
    fd=os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0))
    with os.fdopen(fd,'rb') as f:
        before=os.fstat(f.fileno());data=f.read(cap+1);after=os.fstat(f.fileno())
        if not stat.S_ISREG(before.st_mode) or not 0<len(data)<=cap or before.st_size!=len(data) or (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):raise ValueError('Unstable/bounded file: '+path.name)
        return (data,after) if with_stat else data
binding_bytes=stable(a.binding,8192);receipt_bytes=stable(a.receipt,8192);binding=json.loads(binding_bytes);receipt=json.loads(receipt_bytes)
fp=binding['AdapterFingerprint'];build=binding['GameBuild'];game=receipt['GameId'];prefix=sha((game+'|'+build).encode()).upper()+'-'
if not re.fullmatch(r'[0-9A-F]{64}',fp) or binding['Adapter'] not in ('Generic',0) or binding['RuntimeVersion']!='Unity AudioSource':raise ValueError('Exact recognized Unity runtime binding required')
# Preserve only the exact bounded installation inputs that GameBuildStamp v2
# considers. Full hashes prove identical restoration bytes; no file bytes enter
# the backup. A later restore must rerun production binding; metadata is not
# permission to relabel a changed game or adapter.
exe=a.game_exe.absolute();folder=exe.parent
if exe.resolve()!=exe or folder.is_symlink() or not exe.is_file():raise ValueError('Exact plain installed executable required')
if 'local-'+sha(str(exe).encode()).upper()!=game:raise ValueError('Install path does not match manual game identity')
if int(binding['GameBuild'].split('-')[0])!=exe.stat().st_mtime_ns//100+621355968000000000:raise ValueError('Executable mtime does not match build stamp')
# Same relevant Unity subset as production. A bounded tree exceeding the
# production scope is deliberately not auto-restorable by this helper.
keywords=('fmod','wwise','aksoundengine','openal','soft_oal','steamaudio','phonon','xaudio','unityplayer','libunity','ue4editor-core','unrealeditor-core')
def relevant(path):
    n=path.name.lower();ext=path.suffix.lower()
    return n in ('assembly-csharp.dll','assembly-csharp-firstpass.dll','globalgamemanagers','resources.assets') or ext in ('.exe','.bank','.bnk','.wem','.wav','.ogg','.wad','.pk3') or ((ext in ('.dll','.so','.dylib') or '.so.' in n) and any(k in n for k in keywords))
files=set();enumerated=0
for current,dirs,names in os.walk(folder,followlinks=False):
    here=pathlib.Path(current);depth=len(here.relative_to(folder).parts)
    dirs[:]=[d for d in dirs if not (here/d).is_symlink() and depth<4]
    for name in names:
        f=here/name
        if f.is_symlink():continue
        enumerated+=1
        if enumerated>12000:raise ValueError('Bounded installation too large for exact metadata recovery')
        if relevant(f):files.add(f)
files.add(exe)
# The Unity descriptor's explicit adapter/artifact assets are part of the
# build stamp even if their extension is not generically relevant.
desc=folder/'hapticbridge.effects.json'
if not desc.exists():
    candidates=[x for x in folder.glob('hapticbridge*.json') if x.name!='hapticbridge.runtime-mono.package.json' and not x.is_symlink()]
    candidates=[x for x in candidates if b'AdapterAssets' in stable(x,32768)]
    if len(candidates)!=1:raise ValueError('Exact declared adapter descriptor unavailable')
    desc=candidates[0]
files.add(desc);declaration=json.loads(stable(desc,32768))
for name in declaration.get('AdapterAssets') or []:
    rel=pathlib.Path(name.replace('\\','/'))
    if rel.is_absolute() or '..' in rel.parts:raise ValueError('Unsafe declared path')
    files.add(folder/rel)
for name in declaration.get('AudioAssets') or []:
    rel=pathlib.Path(name.replace('\\','/'))
    if rel.is_absolute() or '..' in rel.parts:raise ValueError('Unsafe declared path')
    files.add(folder/rel)
# Packaged runtime identity also binds the preloader even though the
# descriptor's compatibility list does not separately include it.
preloader=folder/'BepInEx/core/BepInEx.Preloader.dll'
if not preloader.is_file():raise ValueError('Exact packaged loader preloader missing')
files.add(preloader)
managed=folder/(exe.stem+'.dll')
if managed.exists():files.add(managed)
if len(files)>512:raise ValueError('Too many relevant inputs for bounded full hash recovery')
meta={};total=0
for f in sorted(files):
    if f.resolve()!=f:raise ValueError('Linked or missing compatibility input')
    fd=os.open(f,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0))
    with os.fdopen(fd,'rb') as stream:
        before=os.fstat(stream.fileno());total+=before.st_size
        if not stat.S_ISREG(before.st_mode) or total>512*1024*1024:raise ValueError('Compatibility metadata hash budget exceeded')
        h=hashlib.sha256()
        for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
        after=os.fstat(stream.fileno())
        if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):raise ValueError('Compatibility input changed during read')
        meta[str(f.relative_to(folder))]={'bytes':before.st_size,'mtime_ns':before.st_mtime_ns,'mode':stat.S_IMODE(before.st_mode),'sha256':h.hexdigest()}
records={};recency={};skipped=[];cache=a.profile_root/'cache'
if cache.is_symlink() or not cache.is_dir():raise ValueError('Derived cache not found')
for entry in sorted(cache.iterdir()):
    if not entry.name.startswith(prefix) or entry.suffix not in ('.hbobs','.hbeffect'):continue
    try:
        body,info=stable(entry,131072,True);d=json.loads(body)
        if d.get('RuntimeAdapterFingerprint')!=fp:raise ValueError('Wrong runtime scope')
        if entry.suffix=='.hbobs':
            if d.get('Event') is None or d.get('Pcm')!=[0]*480:raise ValueError('Not isolated, zero-PCM engine snapshot')
        elif d.get('GameId')!=game or d.get('Build')!=build or d.get('Version')!=4 or not d.get('Points'):raise ValueError('Wrong runtime history')
        key='observations/cache/'+entry.name;records[key]=body;recency[key]=info.st_mtime_ns
    except (OSError,ValueError,json.JSONDecodeError) as e:skipped.append({'name':entry.name,'reason':str(e)[:120]})
if len(records)>1024 or sum(map(len,records.values()))>16*1024*1024:raise ValueError('Derived backup cap exceeded')
# Actual Daggerfall Unity SaveLoadManager file names. No mod files/assets,
# generated screenshot is omitted (visual game data is not needed for the
# research checkpoint). Never modify any saved value or generate missing data.
allowed={'SaveData.txt','SaveInfo.txt','FactionData.txt','ContainerData.txt','QuestData.txt','DiscoveryData.txt','ConversationData.txt','NotebookData.txt','WorldVariationData.txt','AutomapData.txt','QuestExceptions.txt','bio.txt'}
save={}
for entry in sorted(a.save.iterdir()):
    if entry.name in allowed:save[entry.name]=stable(entry,4*1024*1024)
if not {'SaveData.txt','SaveInfo.txt'}<=save.keys():raise ValueError('No genuine completed game save')
# Ensure every saved file remained byte-identical while copied; operator must
# have observed game save confirmation and not be saving again concurrently.
for name,value in save.items():
    if sha(stable(a.save/name,4*1024*1024))!=sha(value):raise ValueError('Save changed during checkpoint')
if sum(map(len,save.values()))>8*1024*1024:raise ValueError('Save backup cap exceeded')
records.update({'game-generated-save/'+a.save.name+'/'+k:v for k,v in save.items()});records['runtime-binding.json']=binding_bytes;records['package-receipt.json']=json.dumps({k:v for k,v in receipt.items() if k!='Nonce'},sort_keys=True).encode()
completed=None
if a.completed_run:
    run=a.completed_run
    if run.is_symlink():raise ValueError('Linked completed run')
    for name in ('game-exit','checker-exit'):
        value=stable(run/name,128);records['completed-run/'+name]=value
        if value.strip()!=b'0':raise ValueError('Training session did not exit normally')
    original=stable(run/'original-before.sha256',8192);verified=stable(run/'original-after-check.txt',8192)
    if len(verified.splitlines())!=2 or not all(x.endswith(b': OK') for x in verified.splitlines()):raise ValueError('Original byte check missing')
    records['completed-run/original-before.sha256']=original;records['completed-run/original-after-check.txt']=verified
    trace=stable(run/'livecheck.json',12*1024*1024);completed=json.loads(trace)
    if completed.get('Mode')!='observe' or completed.get('Id')!=game or completed.get('Build')!=build or completed['Identity']['AdapterFingerprint']!=fp or completed.get('GameExit')!='0' or completed.get('timedOut') or completed.get('Rejected') or completed.get('Dropped') or completed.get('SequenceGaps') or completed.get('OrphanStops') or completed['Starts']!=completed['Closed'] or completed['Starts']!=completed['Stops'] or completed['positive']<=0:raise ValueError('Incomplete or wrongly scoped live training receipt')
    # Exact raw event journal is derived spectrum/metadata, never listening PCM.
    raw=stable(run/'events.jsonl',8*1024*1024)
    if sha(raw).upper()!=completed.get('FeedSha256'):raise ValueError('Raw feed digest mismatch')
    for line in raw.splitlines():
        row=json.loads(line)
        if 'HapticBridgeEpoch' in row:continue
        if row.get('Category')!='Unknown' or any(k in row for k in ('Pcm','Audio','Samples','Nonce')):raise ValueError('Unexpected raw event data')
    records['completed-run/livecheck.json']=trace;records['completed-run/events.jsonl']=raw
    if (run/'ui-actions.log').is_file():records['completed-run/ui-actions.log']=stable(run/'ui-actions.log',256*1024)
    if a.producer_log:
        report=stable(a.producer_log,4*1024*1024).decode(errors='strict')
        lines=[x for x in report.splitlines() if 'producer loss:' in x]
        if not lines:raise ValueError('No actual producer diagnostic receipt')
        records['completed-run/producer-loss.txt']=(lines[-1]+'\n').encode()
    if skipped:raise ValueError('Completed observation backup must include every exact derived record')
manifest={'scope':'PRIVATE COMPLETED OBSERVE BACKUP; exact derived training evidence, not accepted profile/panel' if completed else 'PRIVATE EARLY HUD RECOVERY ONLY; not a completed observation session, semantic panel, accepted profile or model input' ,'createdUtc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'packageReceiptSha256':sha(receipt_bytes),'gameId':game,'gameBuild':build,'adapterFingerprint':fp,'installation':{'executable':str(exe),'root':str(folder),'relevantInputs':meta,'note':'Metadata only, recover exact bytes and independently re-run production binding; changed files never retimestamped.'},'derivedRecords':sum(k.startswith('observations/') for k in records),'skippedLiveRecords':skipped,'saveFolder':a.save.name,'saveScreenshotOmitted':True,'completedObservationCounts':{k:completed[k] for k in ('samples','histories','storedIds','ObservationDrops','PrunedHistories')} if completed else None,'files':{k:{'sha256':sha(v),'bytes':len(v),**({'mtime_ns':recency[k]} if k in recency else {})} for k,v in records.items()}}
with zipfile.ZipFile(a.output,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
    for k,v in records.items():z.writestr(k,v)
    z.writestr('manifest.json',json.dumps(manifest,indent=2,sort_keys=True))
print(json.dumps({'archive':str(a.output),'sha256':sha(a.output.read_bytes()),'bytes':a.output.stat().st_size,'derivedRecords':manifest['derivedRecords'],'saveFiles':len(save),'skipped':len(skipped)},sort_keys=True))
