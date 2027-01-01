"""Source-only fresh widening diagnostic panel; no decoding/model scores.
Uses pinned official ESC-10 nonmusic subset and already verified LibriSpeech
dev-other archive. Excludes full official DnR source IDs and historical
recording/uploader/book/project aliases. Output is PRIVATE; no audio in Git.
"""
import argparse,csv,gzip,hashlib,io,json,re,tarfile,urllib.parse,urllib.request,wave
from pathlib import Path

ESC_REV='33c8ce9eb2cf0b1c2f8bcf322eb349b6be34dbb6'
DNR_SHA='777202b3c9d12e610c6f0c6567dbf1a0af5e81c7f02f7ccb4d6f8d390cd4fe05'
LIBRI_SHA='12661c48e8c3fe1de2c1caa4c3e135193bfb1811584f11f569dd12645aa84365'
LIBRI_MD5='c8d0bcc9cca99d4f8b62fcc847357931'
SEED='HB-wide-mask-fresh-2027'
CATS=('chainsaw','clock_tick','crackling_fire','helicopter')
def sha(b):return hashlib.sha256(b).hexdigest()
def norm(x):return re.sub(r'[^a-z0-9]','',urllib.parse.unquote(str(x)).casefold())
def rank(cat,key):return sha((SEED+'/'+cat+'/'+str(key)).encode())
def canon(x):return (json.dumps(x,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
def readmeta(p):return json.loads(p.read_text())
def filehash(p,algo):
    h=hashlib.new(algo)
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def metadata_paths(base,repo):
    root=base/'dataset-expansion';h=repo/'neural'
    return [base/'media/hb-poc4-authorized-source-audio/manifest_event_crops_active.json',root/'MODERATE_DIVERSITY_MANIFEST.json',
            root/'EXTERNAL_DEV_PANEL_METADATA.json',root/'esc10-train/TRAIN_CANDIDATES_RECEIPT.json',root/'esc10-sealed/SEALED_RECEIPT.json',
            *sorted(h.glob('research/prototype/PRELIMINARY*MANIFEST.json')),*sorted(h.glob('research/prototype/PRELIMINARY*SOURCE_RECEIPT.json'))]

def dnr_ids(m):
    p=m/'dnr-metadata.tar.gz'
    if p.stat().st_size!=15222452 or filehash(p,'sha256')!=DNR_SHA:raise ValueError('DnR publisher metadata identity drift')
    fx=set();speech=set()
    with tarfile.open(p) as t:
        for mb in t:
            if not mb.isfile() or not mb.name.endswith(('/speech.csv','/sfx_fg.csv','/sfx_bg.csv')):continue
            for e in csv.DictReader(io.TextIOWrapper(t.extractfile(mb),encoding='utf8')):
                path=e['file']
                if '/effects-fsd50k/' in path:fx.add(Path(path).stem)
                elif '/speech-english-slr12-librispeech-hq/' in path:speech.add(Path(path).stem)
    if (len(fx),len({s.split('-')[0] for s in speech}))!=(16320,331):raise ValueError('Incomplete official exclusion metadata')
    return fx,speech

def prior_fx(base,repo,inputs):
    root=base/'dataset-expansion';ids=set();owners=set()
    for n in ('fsd50k-acquisition','fsd-speech-acquisition'):
        p=repo/'neural/evidence/source-conditioned'/f'{n}.json.gz'
        j=json.load(gzip.open(p,'rt'))
        for r in j['rows']:
            ids.add(r['dataset_id'].split('-')[-1]);owners.add(norm(r['group'].split(':')[-1]))
    for p in inputs:
        text=p.read_text()
        for owner,ident in re.findall(r'(?i)(?:freesound\.org/(?:people/([^/]+)/sounds/|s/))(\d+)',text):
            ids.add(ident)
            if owner:owners.add(norm(owner))
        ids.update(re.findall(r'(?:fx-dnr-event-|esc10-(?:recording-)?|external-esc-|exp-esc-|esc10/\d-)(\d+)',text))
        owners.update(norm(o) for o in re.findall(r'(?:fsd-uploader:|esc10-uploader-)([^"\\,;]+)',text))
    for path in ('esc10-train/TRAIN_CANDIDATES_RECEIPT.json','esc10-sealed/SEALED_RECEIPT.json'):
        for r in readmeta(root/path)['files']:ids.add(str(r['original_freesound_id']));owners.add(norm(r['attribution']))
    owners|={norm(x) for x in ('Felix Blume','Dsw4','DrTrumpet')}
    return ids,owners

def esc_plan(m,dnr,prior,owners):
    tree=readmeta(m/'esc-tree.json')
    if tree.get('truncated') or not isinstance(tree.get('tree'),list):raise ValueError('Incomplete publisher tree')
    listing={r['path']:r for r in tree['tree']}
    for local,remote in [('esc-LICENSE','LICENSE'),('esc50.csv','meta/esc50.csv')]:
        b=(m/local).read_bytes();z=listing[remote]
        if len(b)!=z['size'] or hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()!=z['sha']:raise ValueError('Pinned ESC metadata blob mismatch')
    lic={}
    for line in (m/'esc-LICENSE').read_text().splitlines():
        z=re.match(r'- \[(\d+-\d+-[A-Z])\.ogg\]: clip derived from (.*?) \((https?://.*?)\) by (.*?) \[([^\]]+)\]$',line)
        if z:lic[z[1]]=z.groups()[1:]
    for key,l in lic.items():
        if key.split('-')[1] in prior:owners.add(norm(l[2]))
    candidates={cat:[] for cat in CATS}
    for r in csv.DictReader((m/'esc50.csv').open()):
        cat=r['category'];k='-'.join(r['filename'].split('-')[:3]);l=lic.get(k)
        if cat not in candidates or r['esc10']!='True' or not l or l[3] not in ('CC0','CC-BY'):continue
        if r['src_file'] in dnr|prior or norm(l[2]) in owners:continue
        if re.search(r'\b(?:music|song|voice|talking|speech|people|crowd|radio|announcement|loop|synth)\b',l[0],re.I):continue
        candidates[cat].append((r,l))
    result=[];chosen=set()
    for cat,rs in candidates.items():
        eligible=[z for z in rs if norm(z[1][2]) not in chosen]
        if not eligible:raise ValueError('No independent source for '+cat)
        r,l=min(eligible,key=lambda x:rank(cat,x[0]['filename']))
        chosen.add(norm(l[2]));p='audio/'+r['filename'];z=listing[p]
        result.append({'id':'wide-dev-esc-'+r['src_file'],'role':'fx','path':'fx/'+r['filename'],
             'families':['freesound-recording:'+r['src_file'],'freesound-uploader:'+norm(l[2])],
             'family':'freesound-uploader:'+norm(l[2]),'split':'val','category':cat,'publisher_git_blob_sha1':z['sha'],
             'publisher_bytes':z['size'],'publisher_url':f'https://raw.githubusercontent.com/karolpiczak/ESC-50/{ESC_REV}/{p}',
             'original_freesound_id':r['src_file'],'original_title':l[0],'original_source_url':l[1],
             'original_author':l[2],'original_license':l[3],'dataset_license':'ESC-10 CC BY 3.0',
             'provenance':f'Official ESC-10 category {cat}, original recording {l[0]} by {l[2]} {l[3]}, {l[1]}, dataset CC BY 3.0, pinned revision {ESC_REV}. Metadata-only evidence; waveform content and digital support not yet assessed.'})
    return result,{cat:len(rs) for cat,rs in candidates.items()},len(owners)

def table(s):return [list(map(str.strip,l.split('|'))) for l in s.splitlines() if l and not l.startswith(';') and l.split('|')[0].strip().isdigit()]
def libri_plan(base,repo,inputs,dnr):
    root=base/'dataset-expansion';archive=root/'dev-other.tar.gz'
    if archive.stat().st_size!=314305928 or filehash(archive,'sha256')!=LIBRI_SHA or filehash(archive,'md5')!=LIBRI_MD5:raise ValueError('Exact publisher archive identity mismatch')
    metadata={};members=[]
    with tarfile.open(archive,'r|gz') as tf:
        for m in tf:
            if m.isfile() and m.name.endswith(('CHAPTERS.TXT','BOOKS.TXT','SPEAKERS.TXT')):
                metadata[Path(m.name).name]=tf.extractfile(m).read()
            elif m.isfile() and m.name.endswith('.flac'):
                sp,ch,_=Path(m.name).stem.split('-');members.append((int(sp),int(ch),m.name,m.size))
    if len(members)!=2864:raise ValueError('Publisher archive member count drift')
    C={int(r[0]):r for r in table(metadata['CHAPTERS.TXT'].decode('utf8'))}
    S={int(r[0]):r for r in table(metadata['SPEAKERS.TXT'].decode('utf8'))}
    K={int(r[0]):r for r in table(metadata['BOOKS.TXT'].decode('utf8'))}
    used_sp={int(s.split('-')[0]) for s in dnr};used_ch={int(s.split('-')[1]) for s in dnr}
    selected=readmeta(root/'LIBRISPEECH_SELECTED_RECEIPT.json')['files'];existing={int(x['speaker']) for x in selected}
    used_sp|=existing;used_ch|={int(x['chapter']) for x in selected}
    for p in inputs:
        text=p.read_text()
        for sp,ch in re.findall(r'(?<!\d)(\d{1,5})-(\d{3,7})-\d{4}(?!\d)',text):
            s,c=int(sp),int(ch)
            if c in C and int(C[c][1])==s:used_sp.add(s);used_ch.add(c)
        used_sp.update(int(s) for s in re.findall(r'librispeech[-_:]speaker[:_-](\d+)',text,re.I))
    # Earlier multilingual LibriSpeech acquisitions are also known LibriVox
    # reader IDs. Conservatively exclude them even across language domains.
    j=json.load(gzip.open(repo/'neural/evidence/source-conditioned/mls-acquisition.json.gz','rt'))
    for r in j['rows']:
        s=r.get('group','').split(':')[-1]
        if s.isdigit():used_sp.add(int(s))
    for cid,r in C.items():
        if int(r[1]) in used_sp:used_ch.add(cid)
    projects=set();books=set();titles=set()
    for c in used_ch:
        if c not in C:continue
        r=C[c];projects.add(r[4]);books.add(r[5]);titles.add(norm(r[7]))
        if r[5].isdigit() and int(r[5]) in K:titles.add(norm(K[int(r[5])][1]))
    names={norm(S[s][4]) for s in used_sp if s in S}
    reserve=sorted({s for s,_,_,_ in members}-existing)
    if len(reserve)!=9:raise ValueError('Unexpected reserve size')
    eligible={};excluded={}
    for s in reserve:
        if s in used_sp or norm(S[s][4]) in names:excluded[str(s)]='prior speaker alias';continue
        for c in sorted({z[1] for z in members if z[0]==s}):
            r=C[c];bt=norm(K[int(r[5])][1]) if r[5].isdigit() and int(r[5]) in K else ''
            if r[4] in projects or r[5] in books or not bt or norm(r[7]) in titles or bt in titles:continue
            eligible.setdefault(s,[]).append(c)
        if s not in eligible:excluded[str(s)]='prior audiobook project/book/title family'
    result=[];picks=set();bks=set();aliases=set()
    for sex in ('F','M'):
        used=0
        for s in sorted(eligible,key=lambda x:rank('speaker-'+sex,x)):
            if S[s][1]!=sex:continue
            choices=[c for c in eligible[s] if C[c][4] not in picks and C[c][5] not in bks and norm(C[c][7]) not in aliases and norm(K[int(C[c][5])][1]) not in aliases]
            if not choices:continue
            c=min(choices,key=lambda x:rank('chapter',x));r=C[c];bt=K[int(r[5])][1]
            # Preserve deterministic medium-size utterance selection without
            # opening waveforms; closest to historical 150kB compressed target.
            options=[v for v in members if v[0]==s and v[1]==c]
            _,_,path,size=min(options,key=lambda v:(abs(v[3]-150000),rank('member',v[2])))
            name=Path(path).name;families=['librispeech-speaker:'+str(s),'librivox-project:'+r[4],'gutenberg-book:'+r[5],
                'librivox-project-title:'+norm(r[7]),'gutenberg-title:'+norm(bt)]
            result.append({'id':'wide-dev-ls-'+str(s),'role':'dx','path':'dx/'+name,'families':families,'family':families[0],'split':'val',
                'speaker':s,'sex':sex,'chapter':c,'project_id':r[4],'book_id':r[5],'project_title':r[7],'book_title':bt,
                'publisher_archive_sha256':LIBRI_SHA,'publisher_archive_md5':LIBRI_MD5,'publisher_member':path,'publisher_bytes':size,
                'source_license':'LibriSpeech CC BY 4.0; source public-domain audiobook as documented by corpus',
                'provenance':f'Official LibriSpeech dev-other exact archive member {path}, Panayotov et al. (2015), https://openslr.org/12/, CC BY 4.0. Reader ID {s}, chapter {c}, LibriVox project {r[4]}, Gutenberg book {r[5]}, distinct project/title/book families; no waveform scores.'})
            picks.add(r[4]);bks.add(r[5]);aliases|={norm(r[7]),norm(bt)};used+=1
            if used==2:break
        if used!=2:raise ValueError('Fewer than two eligible speakers of sex '+sex)
    audit={'reserve_speakers':reserve,'eligible_speaker_chapters':{str(k):v for k,v in eligible.items()},'excluded_speakers':excluded,
           'prior_speaker_count':len(used_sp),'prior_chapter_count':len(used_ch),'prior_project_count':len(projects),'prior_book_count':len(books),
           'embedded_publisher_metadata_sha256':{k:sha(v) for k,v in metadata.items()}}
    return result,audit,archive

def save_once(path,raw):
    if path.exists():
        if path.read_bytes()!=raw:raise ValueError('Different existing frozen file')
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as f:f.write(raw)

def fetch(panel,archive,root):
    for r in panel:
        if r['role']!='fx':continue
        p=root/r['path']
        if p.exists():b=p.read_bytes()
        else:
            req=urllib.request.Request(r['publisher_url'],headers={'User-Agent':'HapticBridge research nonmusic reference'})
            b=urllib.request.urlopen(req,timeout=60).read(r['publisher_bytes']+1)
        if len(b)!=r['publisher_bytes'] or hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()!=r['publisher_git_blob_sha1']:raise ValueError('Official ESC Git blob mismatch')
        with wave.open(io.BytesIO(b)) as w:
            if (w.getnchannels(),w.getframerate(),w.getnframes(),w.getsampwidth())!=(1,44100,220500,2):raise ValueError('Unexpected ESC header')
        save_once(p,b);r['sha256']=sha(b);r['bytes']=len(b)
    wanted={r['publisher_member']:r for r in panel if r['role']=='dx'}
    seen=set()
    with tarfile.open(archive,'r|gz') as tf:
        for mb in tf:
            if mb.name not in wanted:continue
            r=wanted[mb.name]
            if not mb.isfile() or mb.size!=r['publisher_bytes']:raise ValueError('Unexpected FLAC member size')
            raw=tf.extractfile(mb).read(mb.size+1)
            if len(raw)!=mb.size or raw[:4]!=b'fLaC' or raw[4]&127!=0:raise ValueError('Invalid FLAC header')
            bits=int.from_bytes(raw[18:26],'big')
            if ((bits>>44)&0xfffff,(bits>>41)&7,(bits>>36)&31)!=(16000,0,15):raise ValueError('Unexpected native FLAC header')
            save_once(root/r['path'],raw);r['sha256']=sha(raw);r['bytes']=len(raw);seen.add(mb.name)
    if seen!=set(wanted):raise ValueError('Incomplete selected archive members')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--base',type=Path,required=True);p.add_argument('--repo',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();m=a.output/'metadata';inputs=metadata_paths(a.base,a.repo)
    dnr,speech=dnr_ids(m);prior,owners=prior_fx(a.base,a.repo,inputs);fx,counts,owner_count=esc_plan(m,dnr,prior,owners)
    dx,libri,archive=libri_plan(a.base,a.repo,inputs,speech)
    pairs=list(map(list,zip(sorted([v['id'] for v in dx],key=lambda s:rank('pair-dx',s)),sorted([v['id'] for v in fx],key=lambda s:rank('pair-fx',s)))))
    panel=dx+fx
    selection={'scope':'Frozen source-only supplemental development. No training or representative DnR or official test. Exact distinct four pairs; no substituting infeasible source or model-dependent choice.',
       'seed':SEED,'rows':panel,'pairs':pairs,'prior_input_sha256':{str(p.relative_to(a.base)) if p.is_relative_to(a.base) else str(p.relative_to(a.repo)):filehash(p,'sha256') for p in inputs},
       'metadata_sha256':{s:filehash(m/s,'sha256') for s in ('dnr-metadata.tar.gz','esc50.csv','esc-LICENSE','esc-tree.json')},
       'source_exclusions':{'full_dnr_fx_ids':len(dnr),'full_dnr_librispeech_speakers':len({s.split('-')[0] for s in speech}),
           'known_prior_fx_ids':len(prior),'normalized_prior_fx_authors':owner_count,'eligible_esc_categories':counts,'librispeech':libri},
       'waveform_decodes':0,'model_inference':0}
    save_once(a.output/'SOURCE_SELECTION_BEFORE_ACQUISITION.json',canon(selection))
    fetch(panel,archive,a.output)
    selection['source_selection_sha256']=filehash(a.output/'SOURCE_SELECTION_BEFORE_ACQUISITION.json','sha256')
    selection['raw_files_sha256_verified']=True
    save_once(a.output/'FRESH_DEV_PROTOCOL.json',canon(selection))
    print('protocol',filehash(a.output/'FRESH_DEV_PROTOCOL.json','sha256'),pairs,flush=True)
if __name__=='__main__':main()
