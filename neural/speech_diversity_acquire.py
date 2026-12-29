"""Bounded speech-only plus matched physical-source acquisition.
No copyrighted music or broad media archives. Fixed source revisions, actor/
speaker/uploader splits, individual rights and byte identities. Research only;
CREMA-D database/contents-license obligations need pre-distribution review.
"""
import argparse,collections,concurrent.futures,hashlib,io,json,re,urllib.parse
from pathlib import Path
import soundfile as sf
from data import asset,audit,put,write_manifest
from established_acquire import get,candidates,fetch
from local_guard import atomic,digest,Guard,read

CREMA_REV='1658cd342dff90010aa843eaeebd53610a08b1dc'
CREMA_REPO='CheyneyComputerScience/CREMA-D'
CREMA_RAW=f'https://raw.githubusercontent.com/{CREMA_REPO}/{CREMA_REV}/'
CREMA_MEDIA=f'https://media.githubusercontent.com/media/{CREMA_REPO}/{CREMA_REV}/'
CREMA_LICENSE='ODbL-1.0 (database); DbCL-1.0 (individual contents)'
VCTK_REPO='philgzl/vctk'
VCTK_REV='75bfdd63472ecc2d9c7d19a580e54d31a64f08b5'
ROLE_EMOTIONS=('ANG','DIS','FEA','HAP','NEU','SAD')
NAME=re.compile(r'^AudioWAV/(\d{4})_([A-Z]{3})_([A-Z]{3})_([A-Z]{2})\.wav$')

def crema_plan(tree,prior_groups,train_actors=16,validation_actors=8):
    by=collections.defaultdict(lambda:collections.defaultdict(list))
    for row in tree['tree']:
        m=NAME.fullmatch(row['path'])
        if row.get('type')=='blob' and m and m[3] in ROLE_EMOTIONS:
            by[m[1]][m[3]].append(row)
    # Deterministic source families first, then all six emotion classes.
    actors=sorted((k for k,v in by.items() if set(v)==set(ROLE_EMOTIONS) and 'CREMA-D:'+k not in prior_groups),
                  key=lambda k:hashlib.sha256(('hb-crema-20261229:'+k).encode()).hexdigest())
    n=train_actors+validation_actors
    if len(actors)<n:raise ValueError('insufficient untouched CREMA-D actors')
    plan=[]
    for i,k in enumerate(actors[:n]):
        split='train' if i<train_actors else 'validation'
        for e in ROLE_EMOTIONS:
            # Rows of the same repeated sentence on one actor never cross
            # partitions. Balance available intensity labels without using
            # emotion as a model feature.
            rr=by[k][e]
            levels=sorted(set(NAME.fullmatch(r['path'])[4] for r in rr))
            wanted=levels[i%len(levels)]
            rr=[r for r in rr if NAME.fullmatch(r['path'])[4]==wanted]
            r=min(rr,key=lambda r:hashlib.sha256((CREMA_REV+r['path']).encode()).hexdigest())
            plan.append(dict(path=r['path'],blob=r['sha'],actor=k,emotion=e,level=wanted,
                group='CREMA-D:'+k,split=split))
    return plan

def git_blob(data):return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()

def crema_file(root,row):
    p=root/Path(row['path']).name;ptr=get(CREMA_RAW+row['path'],1000)
    if git_blob(ptr)!=row['blob']:raise ValueError('LFS pointer git identity mismatch')
    m=re.fullmatch(rb'version https://git-lfs.github.com/spec/v1\noid sha256:([0-9a-f]{64})\nsize (\d+)\n',ptr)
    if not m:raise ValueError('invalid LFS pointer')
    h=m[1].decode();size=int(m[2])
    if not 0<size<=2_000_000:raise ValueError('oversized speech clip')
    if not p.exists():put(p,get(CREMA_MEDIA+row['path'],size))
    if p.stat().st_size!=size or digest(p)!=h:raise ValueError('LFS audio identity mismatch')
    with sf.SoundFile(p) as f:
        if f.channels!=1 or f.samplerate!=16000 or not .05<=len(f)/f.samplerate<=20:
            raise ValueError('unexpected CREMA-D audio format')
    return asset(p,'CREMA-D',CREMA_MEDIA+row['path'],CREMA_REV,CREMA_LICENSE,'dialogue',row['group'],row['split'],
        credit='Cao et al., CREMA-D, doi:10.1109/TAFFC.2014.2336244; https://github.com/CheyneyComputerScience/CREMA-D',
        category='acted dialogue',emotion=row['emotion'],emotion_intensity=row['level'],actor=row['actor'],
        dataset_id='crema-'+p.stem,source_lfs_sha256=h,source_git_blob=row['blob'],
        research_only=True,license_review='Database and contents obligations require review before any production redistribution.')

def vctk_rows(split,offset,length=4):
    url='https://datasets-server.huggingface.co/rows?'+urllib.parse.urlencode(dict(dataset=VCTK_REPO,config='default',split=split,offset=offset,length=length))
    return json.loads(get(url,2_000_000)).get('rows',[])

def vctk_plan(prior_groups,train_n=16,val_n=8,reserved_only=False):
    out=[]
    # Use only one upstream channel split and record the actual mic token in
    # the source filename. The mirror's mic1 label is not a reliable mic ID.
    partitions=[('test_mic1','validation',val_n,3700,350)] if reserved_only else [
        ('train_mic1','train',train_n,35000,790),('val_mic1','validation',val_n,4100,390)]
    for upstream,split,limit,max_offset,step in partitions:
        groups=set();used=set()
        for offset in range(0,max_offset,step):
            if len(groups)>=limit:break
            try:rows=vctk_rows(upstream,offset)
            except Exception:continue
            for item in rows:
                r=item['row'];m=re.fullmatch(r'(p\d+)/(p\d+_\d+_mic[12]_\d+\.ogg)',r['name'])
                if not m or not m[2].startswith(m[1]+'_'):continue
                group='VCTK:'+m[1]
                if group in prior_groups or group in used:continue
                path=r['audio'][0]['src'];rev=path.split('/--/')[1]
                if rev!=VCTK_REV:raise ValueError('VCTK mirror revision changed')
                # One native utterance per selected speaker, no duplicate mic.
                out.append(dict(group=group,split=split,upstream=upstream,mic=re.search(r'mic[12]',m[2])[0],
                    name=r['name'],url=path,id='vctk-'+m[2].removesuffix('.ogg'),row=item['row_idx']))
                groups.add(group);used.add(group)
                if len(groups)>=limit:break
            # Invariant: speakers in the two official split labels disjoint.
        if len(groups)<limit:print('VCTK group shortfall',split,len(groups),limit,flush=True)
        prior_groups=prior_groups|groups
    if out:
        # A mislabeled mirror can expose a mixture of microphone tokens in a
        # split. Select the shared actual microphone using metadata only.
        counts=collections.Counter(r['mic'] for r in out)
        mic=max(sorted(counts),key=counts.get)
        out=[r for r in out if r['mic']==mic]
    else:print('VCTK inaccessible; retain CREMA-D and FSD selection',flush=True)
    return out

def vctk_file(root,row):
    p=root/(row['id']+'.wav');sidecar=p.with_suffix('.json')
    if not p.exists():
        put(p,get(row['url'],3_000_000));atomic(sidecar,dict(sha256=digest(p),name=row['name'],revision=VCTK_REV))
    check=read(sidecar)
    if check!=dict(sha256=digest(p),name=row['name'],revision=VCTK_REV):raise ValueError('VCTK cache identity')
    with sf.SoundFile(p) as f:
        if f.channels!=1 or f.samplerate!=48000 or not .05<=len(f)/f.samplerate<=25:
            raise ValueError('unexpected VCTK audio format')
    return asset(p,'VCTK-0.92',row['url'].split('?')[0],VCTK_REV,'CC-BY-4.0','dialogue',row['group'],row['split'],
        credit='Veaux, Yamagishi, MacDonald, CSTR VCTK Corpus v0.92, University of Edinburgh, https://doi.org/10.7488/ds/2645; philgzl/vctk Opus mirror',
        category='read accented speech',speaker=row['group'].split(':')[1],actual_microphone=row['mic'],
        upstream_partition=row['upstream'],dataset_id=row['id'],source_encoding='48k mono Opus mirror decoded to WAV by dataset-server',
        source_record=row['name'],dataset_row=row['row'])

def acquire(root,prior,train_physical=64,validation_physical=24,reserved_only=False):
    root.mkdir(exist_ok=True,parents=True);g=Guard(root)
    with prior.open(encoding='utf8') as f:old=[json.loads(l) for l in f]
    groups={r['group'] for r in old};ids={r.get('dataset_id') for r in old}
    tree_path=root/'crema-tree.json'
    if not tree_path.exists():put(tree_path,get(f'https://api.github.com/repos/{CREMA_REPO}/git/trees/{CREMA_REV}?recursive=1',8_000_000))
    tree=json.loads(tree_path.read_bytes())
    if tree.get('sha')!=CREMA_REV or not tree.get('tree'):raise ValueError('invalid upstream CREMA-D tree')
    if tree.get('truncated'):raise ValueError('truncated upstream tree')
    license=get(CREMA_RAW+'LICENSE.txt',10000)
    source=next(r for r in tree['tree'] if r['path']=='LICENSE.txt')
    if git_blob(license)!=source['sha'] or 'Open Database License' not in ' '.join(license.decode().split()) or 'Database Contents License' not in ' '.join(license.decode().split()):
        raise ValueError('CREMA-D license identity changed')
    put(root/'crema-LICENSE.txt',license)
    cp=crema_plan(tree,groups,0,16) if reserved_only else crema_plan(tree,groups)
    vp=vctk_plan(groups,0,10,True) if reserved_only else vctk_plan(groups)
    # The official eval spoken partition is exhausted after previous reserves.
    # These FSD dev physical groups are *project* holdout, not upstream eval.
    fp=[] if reserved_only else candidates(root,train_physical,'physical',ids,'dev',groups)
    groups2=groups|{r['group'] for r in fp};ids2=ids|{r['id'] for r in fp}
    ep=candidates(root,64 if reserved_only else validation_physical,'physical',ids2,'dev',groups2,category_policy='specific-v1' if reserved_only else 'legacy')
    for r in ep:r['split']='validation'
    tasks=[(crema_file,x) for x in cp]+[(vctk_file,x) for x in vp]+[(fetch,x) for x in fp+ep]
    g.reserve(len(tasks)*3_000_000)
    atomic(root/'selection.json',dict(crema=cp,vctk=[{k:v for k,v in r.items() if k!='url'} for r in vp],
                                      physical=[{k:v for k,v in r.items() if k!='url'} for r in fp+ep]))
    rows=[];failed=[]
    def work(job):
        fn,r=job
        try:
            v=fn(root,r)
            if fn is fetch:v['upstream_partition']='FSD50K dev/train; project-reserved' if r['split']=='validation' else 'FSD50K dev/train'
            return v,None
        except Exception as e:
            return None,dict(id=r.get('id',r.get('path',r.get('name'))),error=type(e).__name__+': '+str(e).split('?')[0][:300])
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for n,(row,err) in enumerate(pool.map(work,tasks),1):
            if row:rows.append(row)
            if err:failed.append(err)
            if n%20==0:print('speech diversity acquisition',n,len(tasks),'accepted download',len(rows),flush=True)
    prior_sha={r.get('sha256') for r in old};prior_fp={r.get('fingerprint') for r in old}
    prior_sketch={r.get('sketch') for r in old if isinstance(r.get('sketch'),str)}
    checked=list(audit(sorted(rows,key=lambda x:x['dataset_id']),g))
    historical_groups={v['group'] for v in old}
    for r in checked:
        if r['group'] in historical_groups or r.get('sha256') in prior_sha or r.get('fingerprint') in prior_fp or (isinstance(r.get('sketch'),str) and r['sketch'] in prior_sketch):
            r['split']='quarantine';r['reasons'].append('historical source identity or fingerprint')
    # Keep research-only provenance separate; do not merge with production.
    write_manifest(root,checked);ok=[r for r in checked if r['split']!='quarantine' and not r.get('reasons')]
    counts=collections.Counter((r['split'],r['source'],r['label'],'wide' if r['bandwidth_hz']>8000 else 'limited') for r in ok)
    group_counts={k:len({r['group'] for r in ok if r['split']==k}) for k in ('train','validation')}
    result=dict(reserved_only=reserved_only,prior_metadata=digest(prior),requested=len(tasks),downloaded=len(rows),accepted=len(ok),
      counts={'/'.join(k):v for k,v in counts.items()},groups=group_counts,failed=failed,
      licenses={'CREMA-D':CREMA_LICENSE,'VCTK':'CC-BY-4.0','FSD50K':'individual CC0/CC BY'},
      provenance='Research subset; no model training or protected music; new FSD dev holdout is project-disjoint, not pretraining-disjoint.')
    atomic(root/'acquisition.json',result);print(result,flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('prior',type=Path);p.add_argument('--reserved-only',action='store_true');a=p.parse_args();acquire(a.root,a.prior,reserved_only=a.reserved_only)
