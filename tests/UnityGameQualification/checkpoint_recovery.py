#!/usr/bin/env python3
"""Private early-HUD checkpoint. Never a qualification receipt or model input.
Read only committed, exact-bound derived records and a genuine game-generated
save after visible Save completion; no assets, executable, audio, or secret keys.
"""
import argparse, hashlib, json, os, pathlib, re, stat, zipfile, datetime
p=argparse.ArgumentParser();p.add_argument('profile_root',type=pathlib.Path);p.add_argument('binding',type=pathlib.Path);p.add_argument('receipt',type=pathlib.Path);p.add_argument('save',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);a=p.parse_args()
if a.output.exists() or a.save.is_symlink() or a.profile_root.is_symlink() or not re.fullmatch(r'SAVE\d+',a.save.name):raise ValueError('Fresh output and ordinary game-generated SAVE directory required')
sha=lambda b:hashlib.sha256(b).hexdigest()
def stable(path,cap):
    fd=os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0))
    with os.fdopen(fd,'rb') as f:
        before=os.fstat(f.fileno());data=f.read(cap+1);after=os.fstat(f.fileno())
        if not stat.S_ISREG(before.st_mode) or not 0<len(data)<=cap or before.st_size!=len(data) or (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):raise ValueError('Unstable/bounded file: '+path.name)
        return data
binding_bytes=stable(a.binding,8192);receipt_bytes=stable(a.receipt,8192);binding=json.loads(binding_bytes);receipt=json.loads(receipt_bytes)
fp=binding['AdapterFingerprint'];build=binding['GameBuild'];game=receipt['GameId'];prefix=sha((game+'|'+build).encode()).upper()+'-'
if not re.fullmatch(r'[0-9A-F]{64}',fp) or binding['Adapter'] not in ('Generic',0) or binding['RuntimeVersion']!='Unity AudioSource':raise ValueError('Exact recognized Unity runtime binding required')
records={};skipped=[];cache=a.profile_root/'cache'
if cache.is_symlink() or not cache.is_dir():raise ValueError('Derived cache not found')
for entry in sorted(cache.iterdir()):
    if not entry.name.startswith(prefix) or entry.suffix not in ('.hbobs','.hbeffect'):continue
    try:
        body=stable(entry,131072);d=json.loads(body)
        if d.get('RuntimeAdapterFingerprint')!=fp:raise ValueError('Wrong runtime scope')
        if entry.suffix=='.hbobs':
            if d.get('Event') is None or d.get('Pcm')!=[0]*480:raise ValueError('Not isolated, zero-PCM engine snapshot')
        elif d.get('GameId')!=game or d.get('Build')!=build or d.get('Version')!=4 or not d.get('Points'):raise ValueError('Wrong runtime history')
        records['observations/cache/'+entry.name]=body
    except (OSError,ValueError,json.JSONDecodeError) as e:skipped.append({'name':entry.name,'reason':str(e)[:120]})
if len(records)>256 or sum(map(len,records.values()))>16*1024*1024:raise ValueError('Derived backup cap exceeded')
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
records.update({'game-generated-save/'+a.save.name+'/'+k:v for k,v in save.items()});records['runtime-binding.json']=binding_bytes;records['package-receipt.json']=receipt_bytes
manifest={'scope':'PRIVATE EARLY HUD RECOVERY ONLY; not a completed observation session, semantic panel, accepted profile or model input','createdUtc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'gameId':game,'gameBuild':build,'adapterFingerprint':fp,'derivedRecords':sum(k.startswith('observations/') for k in records),'skippedLiveRecords':skipped,'saveFolder':a.save.name,'saveScreenshotOmitted':True,'files':{k:{'sha256':sha(v),'bytes':len(v)} for k,v in records.items()}}
with zipfile.ZipFile(a.output,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
    for k,v in records.items():z.writestr(k,v)
    z.writestr('manifest.json',json.dumps(manifest,indent=2,sort_keys=True))
print(json.dumps({'archive':str(a.output),'sha256':sha(a.output.read_bytes()),'bytes':a.output.stat().st_size,'derivedRecords':manifest['derivedRecords'],'saveFiles':len(save),'skipped':len(skipped)},sort_keys=True))
