#!/usr/bin/env python3
"""Metadata-first isolated speech expansion; no music/mixture/test audio retrieval.

Frozen source plans are independent of waveform QA or model scoring. The DnR
representative 105-scene checklist is never modified. Parent stems remain intact,
with exclusive sample-interval records for on-demand clean target generation.
"""
import argparse, concurrent.futures, csv, ctypes, hashlib, io, json, os, pathlib, re, subprocess, tarfile
from collections import Counter, defaultdict
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent
REPO = ROOT.parent/'HapticBridge'
META_ARCHIVE_SHA = '11d53ad8829f34ba83ea5828bbf5b15cc082100083edf483e63cf9ea92715798'
NETFLIX_SHA = '777202b3c9d12e610c6f0c6567dbf1a0af5e81c7f02f7ccb4d6f8d390cd4fe05'
FROZEN_SHA = '3205cc1a3f4811167a17f109288940f8b4a4b4372331aeef6fbfc77b67535298'
REVISION = '24b089134ed926a364e4d165c47938cc76afbbd1'
HF_REPO = 'kwatcharasupat/dnr-v3-multilingual'
LIBRI_SHA='12661c48e8c3fe1de2c1caa4c3e135193bfb1811584f11f569dd12645aa84365'
LIBRI_MD5='c8d0bcc9cca99d4f8b62fcc847357931'
PRIOR_LIBRI_SHA='963e88aa8a8783dd3e6225b531a91cb80b93c9896dfd6aab11934a99ae89e62b'
LIBRI_CORPUS='speech-english-slr12-librispeech-hq'
AISHELL='speech-chinese-slr93-aishell3'
GOOGLE = {'speech-za-slr32-google':[32], 'speech-indic-slr-google':[37,43,63,66,78,79],
 'speech-javanese-slr41-google':[41], 'speech-khmer-slr42-google':[42], 'speech-sundanese-slr44-google':[44],
 'speech-catalan-slr69-google':[69], 'speech-english-slr70-google-nigerian':[70],
 'speech-spanish-slr-google':[71,72,73,74,75], 'speech-basque-slr76-google':[76],
 'speech-galician-slr77-google':[77], 'speech-burmese-slr80-google':[80],
 'speech-english-slr83-google-british-isles':[83], 'speech-yoruba-slr86-google':[86]}
# These sources have a declared grant in the official DnR wiki. Conservative
# speaker parsing is only applied to Google/Libri/AISHELL, whose names contain
# explicit IDs. Other upstream sources are not retrieved in this expansion.
RIGHTS_URL='https://github.com/kwatcharasupat/divide-and-remaster-v3/wiki/Licenses'

def digest_file(p, alg='sha256'):
    with open(p,'rb') as f:return hashlib.file_digest(f,alg).hexdigest()
def write_json(p,d, frozen=False):
    p=pathlib.Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    s=json.dumps(d,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n'
    if p.exists() and frozen:
        if p.read_text()!=s:raise ValueError(f'frozen plan differs: {p}')
        return
    tmp=p.with_name(p.name+'.tmp');tmp.write_text(s);os.replace(tmp,p)

def canon(f):
    if f.startswith(LIBRI_CORPUS+'/') or f.startswith(LIBRI_CORPUS+':'):
        return 'librispeech-speaker:'+f[len(LIBRI_CORPUS)+1:]
    if f.startswith('speech-') and '/' in f:return f.replace('/',':',1)
    return f

def parse_family(path):
    if '/cass-data-cleaned/' not in path:return None
    cp=path.split('/cass-data-cleaned/',1)[1].split('/',1)[0]; stem=pathlib.PurePosixPath(path).stem
    if cp==LIBRI_CORPUS:
        m=re.fullmatch(r'(\d+)-\d+-\d+',stem)
        return (canon(cp+':'+m[1]),cp,'en','CC BY 4.0',[12]) if m else None
    if cp==AISHELL:
        m=re.fullmatch(r'(SSB\d{4})\d{4}',stem)
        return (cp+':'+m[1],cp,'zh','Apache-2.0',[93]) if m else None
    if cp in GOOGLE:
        m=re.fullmatch(r'([a-z]+)_(\d+)_\d+',stem)
        return (cp+':'+m[1]+'_'+m[2],cp,m[1],'CC BY-SA 4.0',GOOGLE[cp]) if m else None
    return None

def old_exposure():
    train=set();held=set();paths=set()
    paths_json=list((REPO/'neural/research/prototype').glob('*MANIFEST.json'))+[ROOT.parent/'handoff-input/media/hb-poc4-authorized-source-audio/manifest_event_crops_active.json']
    for p in paths_json:
        if not p.exists():continue
        for r in json.loads(p.read_text()).get('sources',[]):
            if r.get('role') not in ('speech','dx'):continue
            f=canon(r['family']);(train if r.get('split')=='train' else held).add(f)
            pr=r.get('provenance',{})
            if isinstance(pr,str):
                try:pr=json.loads(pr)
                except ValueError:pr={}
            if isinstance(pr,dict) and pr.get('upstream_source_path'):paths.add(pr['upstream_source_path'])
    return train,held,paths

def metadata():
    p=ROOT/'hb-dnr-frozen-metadata-recovered.tar.gz'; assert digest_file(p)==META_ARCHIVE_SHA
    with tarfile.open(p) as t:
        def b(name):return t.extractfile('handoff-input/dnr-frozen-metadata/'+name).read()
        n=b('netflix-metadata.tar.gz'); h=json.loads(b('hf-pinned-metadata.json'));f=b('candidate.json')
    assert hashlib.sha256(n).hexdigest()==NETFLIX_SHA and hashlib.sha256(f).hexdigest()==FROZEN_SHA
    assert h['id']==HF_REPO and h['sha']==REVISION
    files={x['rfilename']:x for x in h['siblings']}; assert len(files)==len(h['siblings'])
    scenes={};fam=defaultdict(set); originals=defaultdict(set)
    with tarfile.open(fileobj=io.BytesIO(n)) as a:
        for m in a:
            k=m.name.split('/')
            if not(m.isfile() and len(k)==5 and k[4]=='speech.csv'):continue
            split,scene=k[2:4]; rows=[]
            for e in csv.DictReader(io.TextIOWrapper(a.extractfile(m),encoding='utf-8')):
                key=parse_family(e['file']);start=int(e['start_sample']);stop=start+int(e['length_sample']);assert 0<=start<stop<=2880000
                rows.append(dict(key=key, start=start,stop=stop,source_path=e['file'],source_segment_start=int(e['segment_start_sample']),authored_lufs=float(e['lufs'])))
                if key:fam[split].add(key[0]); originals[split].add(e['file'])
            scenes[split,scene]=rows
    return scenes,fam,originals,files,json.loads(f)

def build_dnr_plan(train_limit,dev_limit):
    scenes,fam,originals,files,frozen=metadata();previous_train,previous_held,seen_paths=old_exposure()
    avoid_scenes={(r['split'],r['scene']) for r in frozen['scenes']}
    # Explicit previous sealed/evaluated official illustrative val scene.
    avoid_scenes.update({('val','000117'),('val','000233'),('val','000025')})
    # All candidate official test families remain excluded, not just 105 panel.
    exclude_train=fam['test']|fam['val']|previous_held
    exclude_dev=fam['test']|fam['train']|previous_train|previous_held
    out={}; candidates={}
    for source_split,dest_split,limit,exclude in [('train','train',train_limit,exclude_train),('val','dev',dev_limit,exclude_dev)]:
        items=[]
        for (split,sid),rows in scenes.items():
            if split!=source_split or (split,sid) in avoid_scenes:continue
            # Whole-stem rights and train/holdout scope must independently pass.
            if not rows or any(r['key'] is None or r['key'][0] in exclude for r in rows):continue
            events=[]
            for i,r in enumerate(rows):
                if r['stop']-r['start']<38400 or r['source_path'] in seen_paths:continue
                if any(r['start']<s['stop'] and r['stop']>s['start'] for j,s in enumerate(rows) if j!=i):continue
                family,corpus,lang,license_,slr=r['key'];events.append({**{k:v for k,v in r.items() if k!='key'},'family':family,'corpus':corpus,'language_source_code':lang,'upstream_license':license_,'upstream_slr':slr})
            if not events:continue
            p=f'flac/{split}/{sid}/speech.flac'; mf=files[p]
            assert mf['size']==mf['lfs']['size'] and re.fullmatch('[0-9a-f]{64}',mf['lfs']['sha256'])
            items.append({'official_split':split,'scene':sid,'split':dest_split,'publisher_path':p,'bytes':mf['size'],'sha256':mf['lfs']['sha256'],'events':events})
        allfam={e['family'] for s in items for e in s['events']}; allsrc={e['source_path'] for s in items for e in s['events']}; candidates[dest_split]={'stems':len(items),'families':len(allfam),'unique_originals':len(allsrc),'exclusive_event_count':sum(len(s['events']) for s in items)}
        selected=[]; seen_family=set();seen_source=set();lang_count=Counter()
        # Novel family priority, then distinct original recording, rare source
        # language codes. No waveform/qualification outcome in selection.
        for _ in range(min(limit,len(items))):
            def score(s):
                es=[e for e in s['events'] if e['source_path'] not in seen_source]
                fs={e['family'] for e in es}; ls={e['language_source_code'] for e in es}
                return (len(fs-seen_family),sum(1/(1+lang_count[l]) for l in ls),len({e['source_path'] for e in es}),sum(e['stop']-e['start'] for e in es),-int(s['scene']))
            item=max(items,key=score);items.remove(item)
            # Keep at most one event per original recording globally within the
            # split to avoid counting repeated placement as independent audio.
            events=[]
            for e in sorted(item['events'],key=lambda e:(-(e['stop']-e['start']),e['source_path'],e['start'])):
                if e['source_path'] in seen_source:continue
                seen_source.add(e['source_path']);seen_family.add(e['family']);lang_count[e['language_source_code']]+=1;events.append(e)
            if not events:continue
            item['events']=events;selected.append(item)
        out[dest_split]=selected
    tr={e['family'] for s in out['train'] for e in s['events']};dv={e['family'] for s in out['dev'] for e in s['events']}
    assert not tr&dv and not tr&fam['test'] and not dv&fam['test']
    plan={'scope':'official DnR speech-only preliminary train/dev; no representative qualification or test audio','metadata_archive_sha256':META_ARCHIVE_SHA,'frozen_panel_sha256':FROZEN_SHA,'official_revision':REVISION,'candidate_inventory':candidates,'train_limit':train_limit,'dev_limit':dev_limit,'excluded_all_official_test_families':len(fam['test']),'source_family_counts_by_original_split':{k:len(v) for k,v in fam.items()},'previous_train_families':sorted(previous_train),'previous_held_families':sorted(previous_held),'previous_source_count':len(seen_paths),'selected':out}
    write_json(ROOT/'dnr_speech_plan.json',plan,True)
    for split, ss in out.items():print('PLAN',split,'stems',len(ss),'families',len({e['family'] for s in ss for e in s['events']}),'distinct',sum(len(s['events']) for s in ss),'seconds',round(sum(e['stop']-e['start'] for s in ss for e in s['events'])/48000,2),'bytes',sum(s['bytes'] for s in ss),flush=True)
    return plan

class SFInfo(ctypes.Structure):
    _fields_=[('frames',ctypes.c_longlong),('samplerate',ctypes.c_int),('channels',ctypes.c_int),('format',ctypes.c_int),('sections',ctypes.c_int),('seekable',ctypes.c_int)]
SF=ctypes.CDLL('libsndfile.so.1')
SF.sf_open.argtypes=[ctypes.c_char_p,ctypes.c_int,ctypes.POINTER(SFInfo)];SF.sf_open.restype=ctypes.c_void_p
SF.sf_readf_int.argtypes=[ctypes.c_void_p,ctypes.POINTER(ctypes.c_int32),ctypes.c_longlong];SF.sf_readf_int.restype=ctypes.c_longlong
SF.sf_close.argtypes=[ctypes.c_void_p];SF.sf_close.restype=ctypes.c_int

def decode(path, expected_rate, expected_frames=None, expected_subtype=None):
    inf=SFInfo();h=SF.sf_open(os.fsencode(path),0x10,ctypes.byref(inf))
    if not h:raise ValueError(f'cannot decode {path}')
    try:
        if inf.channels!=1 or inf.samplerate!=expected_rate or inf.frames<=0:raise ValueError(f'wrong audio format {path}')
        if expected_frames is not None and inf.frames!=expected_frames:raise ValueError(f'wrong frame count {path}')
        if expected_subtype is not None and inf.format&0xffff!=expected_subtype:raise ValueError(f'wrong bit-depth {path}')
        x=np.empty(inf.frames,dtype='<i4');n=SF.sf_readf_int(h,x.ctypes.data_as(ctypes.POINTER(ctypes.c_int32)),inf.frames)
        if n!=inf.frames:raise ValueError(f'incomplete decode {path}')
        return x
    finally:SF.sf_close(h)

def qa(x, rate):
    y=x.astype(np.float32)/2147483648.; frame=rate//20;n=len(y)//frame
    rms=float(np.sqrt(np.mean(y*y)));peak=float(np.max(np.abs(y)));rail=float(np.mean(np.abs(y)>=0.99996948))
    active=float(np.mean(np.sqrt(np.mean(y[:n*frame].reshape(n,frame)**2,axis=1))>=1e-4)) if n else 0.
    if peak==0 or active==0 or rail>0.0001:return None
    return {'pcm_s32le_sha256':hashlib.sha256(x.tobytes()).hexdigest(),'rms':rms,'peak':peak,'active_50ms_fraction_ge_minus80dbfs':active,'rail_fraction':rail,'duration_seconds':len(x)/rate}

def summarize(records):
    s={}
    for split in sorted({r['split'] for r in records}):
        rr=[r for r in records if r['split']==split];s[split]={'recordings':len(rr),'unique_families':len({r['family'] for r in rr}),'seconds':round(sum(r['qa']['duration_seconds'] for r in rr),3),'source_codes':dict(Counter(r['language_source_code'] for r in rr)), 'ranges':{k:[float(np.min([r['qa'][k] for r in rr])),float(np.median([r['qa'][k] for r in rr])),float(np.max([r['qa'][k] for r in rr]))] for k in ['rms','peak','active_50ms_fraction_ge_minus80dbfs']}}
    return s

def build_libri():
    a=ROOT/'dev-other.tar.gz'; assert digest_file(a)==LIBRI_SHA and digest_file(a,'md5')==LIBRI_MD5
    p=ROOT/'hb-dataset-expansion-librispeech-selected-private.tar.gz';assert digest_file(p)==PRIOR_LIBRI_SHA
    with tarfile.open(p) as t:old=json.load(t.extractfile('LIBRISPEECH_SELECTED_RECEIPT.json'))
    split={r['speaker']:('train' if r['split']=='train' else 'reserve') for r in old['files']}; train_f=set(split);names=[];sex={}
    with tarfile.open(a) as t:
        for m in t:
            if m.isfile() and m.name=='LibriSpeech/SPEAKERS.TXT':
                for line in t.extractfile(m).read().decode().splitlines():
                    if line.startswith(';') or '|' not in line:continue
                    parts=[x.strip() for x in line.split('|')];sex[parts[0]]=parts[1]
            elif m.isfile() and re.fullmatch(r'LibriSpeech/dev-other/\d+/\d+/\d+-\d+-\d+\.flac',m.name):
                x=pathlib.PurePosixPath(m.name); sp,chap,_=x.stem.split('-'); assert sp==x.parts[2] and chap==x.parts[3]
                names.append((m.name,sp,chap,m.size))
    speakers={r[1] for r in names}; assert len(names)==2864 and len(speakers)==33 and train_f<=speakers
    scenes,fam,originals,files,frozen=metadata(); dnr_libri={f.removeprefix('librispeech-speaker:') for fs in fam.values() for f in fs if f.startswith('librispeech-speaker:')};previous_train,previous_held,seen=old_exposure()
    assert not speakers&dnr_libri
    for sp in speakers-train_f:split[sp]='dev'
    assert not {f'librispeech-speaker:{sp}' for sp in speakers if split[sp]=='dev'}&(previous_train|previous_held)
    plan={'scope':'LibriSpeech dev-other custom preliminary split, not official ASR eval; historical eight dev speakers reserved; nine previously unused speakers new dev','archive_sha256':LIBRI_SHA,'publisher_md5':LIBRI_MD5,'speaker_splits':split,'all_source_count':len(names),'source_member_sizes':names,'speaker_sex':{sp:sex.get(sp,'unknown') for sp in speakers}}
    write_json(ROOT/'libri_speech_plan.json',plan,True)
    rows=[]; rejects=[];seen_pcm={}; count=0
    with tarfile.open(a) as t:
        for m in t:
            if not (m.isfile() and m.name.endswith('.flac')):continue
            x=pathlib.PurePosixPath(m.name); sp,chap,_=x.stem.split('-'); dest=split[sp]
            if dest=='reserve':continue
            raw=t.extractfile(m).read();assert len(raw)==m.size
            path=ROOT/'libri'/dest/sp/x.name;path.parent.mkdir(parents=True,exist_ok=True)
            sha=hashlib.sha256(raw).hexdigest()
            if path.exists():assert digest_file(path)==sha
            else:path.write_bytes(raw)
            pcm=decode(path,16000,expected_subtype=2);q=qa(pcm,16000)
            if q is None:rejects.append({'member':m.name,'reason':'zero/silent/rail QA'});continue
            if q['pcm_s32le_sha256'] in seen_pcm:rejects.append({'member':m.name,'reason':'exact PCM duplicate','of':seen_pcm[q['pcm_s32le_sha256']]});continue
            seen_pcm[q['pcm_s32le_sha256']]=m.name
            rows.append(dict(id='librispeech:'+x.stem,role='speech',family='librispeech-speaker:'+sp,split=dest,path=str(path.resolve()),sha256=sha,sample_rate=16000,samples=len(pcm),channels=1,rights={'license':'CC BY 4.0','attribution':'Panayotov et al. 2015, LibriSpeech','source_url':'https://openslr.org/12/'},provenance={'archive_sha256':LIBRI_SHA,'member':m.name,'speaker':sp,'chapter':chap,'speaker_sex':sex.get(sp,'unknown')},language_source_code='en',qa=q));count+=1
            if count%250==0:write_json(ROOT/'libri_speech_index.partial.json',{'records':rows,'summary':summarize(rows),'rejects':rejects});print('LIBRI decoded',count,flush=True)
    result={'scope':'actual source decode/QA; custom speaker-disjoint train/dev','records':rows,'summary':summarize(rows),'rejects':rejects,'plan_sha256':digest_file(ROOT/'libri_speech_plan.json')}
    write_json(ROOT/'libri_speech_index.json',result);print('LIBRI COMPLETE',result['summary'],flush=True)


def acquire_dnr(plan,workers):
    def one(s):
        p=ROOT/'dnr'/s['official_split']/s['scene']/'speech.flac';p.parent.mkdir(parents=True,exist_ok=True)
        expected=(s['bytes'],s['sha256']); actual=lambda x:(x.stat().st_size,digest_file(x))
        if p.exists() and actual(p)!=expected:raise ValueError(f'existing pinned file mismatch {p}')
        if not p.exists():
            tmp=p.with_suffix('.partial');u=f'https://huggingface.co/datasets/{HF_REPO}/resolve/{REVISION}/{s["publisher_path"]}'
            if s['official_split'] not in ('train','val') or not u.endswith('/speech.flac'):raise ValueError('blocked acquisition scope')
            result=subprocess.run(['curl','-fsSL','--retry','1','--retry-delay','1','--max-time','90','--max-filesize',str(s['bytes']+1024),u,'-o',str(tmp)],capture_output=True,text=True)
            if result.returncode:return [],[{'publisher_path':s['publisher_path'],'reason':'retrieval failure','status':result.returncode,'detail':result.stderr[-250:]}]
            if actual(tmp)!=expected:raise ValueError('publisher checksum mismatch '+str(tmp))
            os.replace(tmp,p)
        pcm=decode(p,48000,2880000,3);rows=[];reject=[]
        for e in s['events']:
            q=qa(pcm[e['start']:e['stop']],48000)
            if q is None:reject.append({'publisher_path':s['publisher_path'],'source_path':e['source_path'],'reason':'zero/silent/rail QA'});continue
            id_='dnr-speech-'+s['official_split']+'-'+s['scene']+'-'+str(e['start'])
            rows.append(dict(id=id_,role='speech',family=e['family'],split=s['split'],path=str(p.resolve()),sha256=s['sha256'],sample_rate=48000,samples=len(pcm),channels=1,source_start_sample=e['start'],source_end_sample=e['stop'],rights={'dataset_license':'CC BY-SA 4.0','upstream_license':e['upstream_license'],'upstream_source_urls':[f'https://openslr.org/{i}/' for i in e['upstream_slr']],'license_evidence':RIGHTS_URL},provenance={'official_revision':REVISION,'publisher_path':s['publisher_path'],'publisher_bytes':s['bytes'],'source_path':e['source_path'],'annotation_start':e['start'],'annotation_end':e['stop'],'source_segment_start':e['source_segment_start'],'authored_lufs':e['authored_lufs'],'corpus':e['corpus'],'attribution':'Watcharasupat et al., Divide and Remaster v3, with listed upstream corpus attribution'},language_source_code=e['language_source_code'],qa=q))
        return rows,reject
    records=[];rejects=[];pcm_seen={};finished=0
    # Development plan is frozen before all decoding; interleave train and dev
    # to allow a meaningful early index without waiting designated train first.
    ss=[];a=iter(plan['selected']['train']);b=iter(plan['selected']['dev'])
    while True:
        more=False
        for i in (a,a,a,b):
            item=next(i,None)
            if item is not None:ss.append(item);more=True
        if not more:break
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        # Ordered futures prevent network completion from perturbing record order.
        for s,(rows,reject) in zip(ss,pool.map(one,ss)):
            for r in rows:
                q=r['qa']['pcm_s32le_sha256']
                if q in pcm_seen:rejects.append({'id':r['id'],'reason':'exact PCM duplicate','of':pcm_seen[q]});continue
                records.append(r);pcm_seen[q]=r['id']
            rejects.extend(reject);finished+=1
            print('DNR',finished,'/',len(ss),s['official_split'],s['scene'],'usable',len(rows),'rejected',len(reject),flush=True)
            if finished%4==0:write_json(ROOT/'dnr_speech_index.partial.json',{'records':records,'summary':summarize(records),'rejects':rejects,'processed_stems':finished,'plan_sha256':digest_file(ROOT/'dnr_speech_plan.json')})
    result={'scope':'actual official DnR speech-only expanded decoded corpus; preliminary learning, no representative qualification','records':records,'summary':summarize(records),'rejects':rejects,'processed_stems':finished,'plan_sha256':digest_file(ROOT/'dnr_speech_plan.json')}
    write_json(ROOT/'dnr_speech_index.json',result);print('DNR COMPLETE',result['summary'],flush=True)


def main():
    global ROOT,REPO
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['plan','libri','dnr']);p.add_argument('--workdir',type=pathlib.Path,default=ROOT);p.add_argument('--repo',type=pathlib.Path);p.add_argument('--train-stems',type=int,default=130);p.add_argument('--dev-stems',type=int,default=35);p.add_argument('--workers',type=int,default=4);p.add_argument('--resume-plan-sha256',help='reuse an exact independently frozen DnR plan');a=p.parse_args();ROOT=a.workdir.resolve();REPO=(a.repo or ROOT.parent/'HapticBridge').resolve()
    if a.mode=='libri':build_libri()
    else:
        if a.resume_plan_sha256:
            path=ROOT/'dnr_speech_plan.json';assert digest_file(path)==a.resume_plan_sha256
            plan=json.loads(path.read_text());assert plan['metadata_archive_sha256']==META_ARCHIVE_SHA and plan['frozen_panel_sha256']==FROZEN_SHA and plan['official_revision']==REVISION
            # Resume only exact previously frozen plans. Recheck all pinned
            # manifest paths/bytes/hashes before any new acquisition.
            _,_,_,files,_=metadata()
            for ss in plan['selected'].values():
                for item in ss:
                    path=item['publisher_path'];assert item['official_split'] in ('train','val') and path==f"flac/{item['official_split']}/{item['scene']}/speech.flac"
                    mf=files[path];assert item['bytes']==mf['size']==mf['lfs']['size'] and item['sha256']==mf['lfs']['sha256']
        else:plan=build_dnr_plan(a.train_stems,a.dev_stems)
        if a.mode=='dnr':acquire_dnr(plan,a.workers)
if __name__=='__main__':main()
