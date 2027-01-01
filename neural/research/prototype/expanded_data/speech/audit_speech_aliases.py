"""Amend metadata-only family assignments without consulting audio/model scores."""
import argparse,gzip,json,sys,tarfile,re,unicodedata,os
from collections import Counter
from pathlib import Path
import build_speech_bank as b
ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--workdir",type=Path,default=b.ROOT);ap.add_argument("--repo",type=Path);ap.add_argument("--suffix",default=os.environ.get("HB_ALIAS_AUDIT_SUFFIX","corrected"));opts=ap.parse_args()
R=b.ROOT=opts.workdir.resolve();repo=b.REPO=(opts.repo or R.parent/"HapticBridge").resolve();suffix=opts.suffix
def norm(s):return re.sub(r'[^a-z0-9]+','',unicodedata.normalize('NFKD',s).casefold())
def table(s):return [list(map(str.strip,l.split('|'))) for l in s.decode().splitlines() if l and not l.startswith(';') and l.split('|')[0].strip().isdigit()]
with tarfile.open(R/'dev-other.tar.gz') as t:
    tables={name:table(t.extractfile('LibriSpeech/'+name).read()) for name in ['SPEAKERS.TXT','CHAPTERS.TXT','BOOKS.TXT']}
S={int(r[0]):r for r in tables['SPEAKERS.TXT']}; C={int(r[0]):r for r in tables['CHAPTERS.TXT']}; B={int(r[0]):r for r in tables['BOOKS.TXT']}
def aliases(s,c):
    r=C[c]; assert int(r[1])==s
    a={'librispeech-speaker:'+str(s),'librivox-reader:'+norm(S[s][4])}
    if r[4].isdigit() and int(r[4])>0:a.add('librivox-project:'+r[4])
    if r[5].isdigit() and int(r[5])>0:a.add('gutenberg-book:'+r[5])
    if norm(r[7]):a.add('audiobook-title:'+norm(r[7]))
    if r[5].isdigit() and int(r[5]) in B and norm(B[int(r[5])][1]):a.add('audiobook-title:'+norm(B[int(r[5])][1]))
    return a
def reader_aliases(ss):return set().union(*(aliases(int(r[1]),c) for c,r in C.items() if int(r[1]) in ss))
scenes,fam,originals,_,_=b.metadata()
def source_aliases(srcs):
    out=set()
    for p in srcs:
        if '/'+b.LIBRI_CORPUS+'/' not in p:continue
        m=re.fullmatch(r'(\d+)-(\d+)-\d+',Path(p).stem)
        if m and int(m[2]) in C and int(C[int(m[2])][1])==int(m[1]):out|=aliases(*map(int,m.groups()))
    return out
plan=json.load(open(R/'libri_speech_plan.json')); initial=json.load(open(R/'libri_speech_index.json'))
old_speakers={int(sp) for sp,dest in plan['speaker_splits'].items() if dest=='reserve'}
with tarfile.open(R/'hb-n1-wide-mask-fresh-dev-sources-private.tar.gz') as t:
    j=json.load(t.extractfile('fresh-wide-mask-dev/SOURCE_SELECTION_BEFORE_ACQUISITION.json'))
wide={int(r['speaker']) for r in j['rows'] if r['role']=='dx'}
mls=json.load(gzip.open(repo/'neural/evidence/source-conditioned/mls-acquisition.json.gz','rt'))
mls_sp={int(r['group'].split(':')[-1]) for r in mls['rows'] if r.get('group','').split(':')[-1].isdigit()}
held=reader_aliases(old_speakers|wide|mls_sp)|source_aliases(originals['val']|originals['test'])
all_dnr=source_aliases(set().union(*originals.values()))
historical_training={int(sp) for sp,d in plan['speaker_splits'].items() if d=='train'}
# Strictly prevent fresh dev from any previously encountered source reader,
# chapter/project or book/title (including historical excluded chapters).
dev_block=held|all_dnr|reader_aliases(historical_training)
rows=[]; excluded=Counter(); ids=set()
for r in initial['records']:
    p=r['provenance'];s=int(p['speaker']); c=int(p['chapter']); a=aliases(s,c)
    blocked=a&(held if r['split']=='train' else dev_block)
    if blocked:
        excluded[r['split']]+=1;continue
    r=dict(r);r['families']=sorted(a);r['provenance']=dict(p,project_id=C[c][4],book_id=C[c][5],project_title=C[c][7]);rows.append(r)
assert not set().union(*(set(r['families']) for r in rows if r['split']=='train'))&set().union(*(set(r['families']) for r in rows if r['split']=='dev'))
out={'scope':'preliminary speech-only; corrected metadata alias audit before latest training/validation; no frozen DnR test','records':rows,'summary':b.summarize(rows),'source_index_sha256':b.digest_file(R/'libri_speech_index.json'),'previous_plan_sha256':b.digest_file(R/'libri_speech_plan.json'),'historical_dev_speakers':sorted(old_speakers|wide),'other_prior_mls_speakers':sorted(mls_sp),'excluded_by_metadata_alias':dict(excluded),'prior_exclusion_alias_counts':{'held':len(held),'dev_block':len(dev_block)}}
b.write_json(R/f'libri_speech_index.{suffix}.json',out,True)
print(json.dumps({k:v for k,v in out.items() if k!='records'},indent=2))
# Audit new DnR intervals against all recoverable historical private manifests.
from collections import defaultdict
paths=list((R.parent/'handoff-input').rglob('*manifest*.json'))
prior_held=set();prior_train=set();previous_paths=set()
for p in paths:
    try:
        j=json.load(open(p)); rr=next((j[k] for k in ('records','sources','rows','files') if isinstance(j.get(k),list)),[])
    except (AttributeError,ValueError,KeyError):continue
    for r in rr:
        if not isinstance(r,dict) or r.get('role') not in ('speech','dx'):continue
        fams=r.get('families') or ([r['family']] if r.get('family') else [])
        (prior_train if r.get('split')=='train' else prior_held).update(b.canon(f) for f in fams)
        pr=r.get('provenance',{})
        if isinstance(pr,str):
            try:pr=json.loads(pr)
            except ValueError:pr={}
        if isinstance(pr,dict):
            for k in ('upstream_source_path','source_path'):
                if pr.get(k):previous_paths.add(pr[k])
for k in [('val','000117'),('val','000233'),('val','000025')]:
    prior_held.update(r['key'][0] for r in scenes.get(k,[]) if r['key'])
native_held=reader_aliases(old_speakers|wide|mls_sp)
dnr_dev_block=native_held|reader_aliases(historical_training)|source_aliases(originals['train']|originals['test'])
dnr_train_block=native_held|source_aliases(originals['val']|originals['test'])
source_index=R/'dnr_speech_index.json'
if not source_index.exists():source_index=R/'dnr_speech_index.partial.json'
orig=json.load(open(source_index));dnr_rows=[];denied=Counter();libri_pcm={r['qa']['pcm_s32le_sha256'] for r in rows}
for r in orig['records']:
    sp=r['split'];p=r['provenance'];sf=r['family']
    if sf in prior_held or (sp=='dev' and sf in prior_train) or p['source_path'] in previous_paths:
        denied[sp+':prior_source_or_speaker']+=1;continue
    a={sf}
    if p['corpus']==b.LIBRI_CORPUS:
        m=re.fullmatch(r'(\d+)-(\d+)-\d+',Path(p['source_path']).stem)
        if not m or int(m[2]) not in C or int(C[int(m[2])][1])!=int(m[1]):
            denied[sp+':unverified_librispeech_alias']+=1;continue
        a|=aliases(*map(int,m.groups()))
        if a&(dnr_train_block if sp=='train' else dnr_dev_block):
            denied[sp+':reader_book_project_alias']+=1;continue
    if r['qa']['pcm_s32le_sha256'] in libri_pcm:
        denied[sp+':cross_corpus_exact_pcm_duplicate']+=1;continue
    r=dict(r);r['families']=sorted(a);dnr_rows.append(r)
tr=set().union(*(set(r['families']) for r in dnr_rows+rows if r['split']=='train'))
dv=set().union(*(set(r['families']) for r in dnr_rows+rows if r['split']=='dev'))
assert not tr&dv,sorted(tr&dv)
# Overlapping speaker/parent groups for clustered evaluation.
def component_sizes(rr):
    groups={};parent={}
    def find(x):
        parent.setdefault(x,x)
        while parent[x]!=x:
            parent[x]=parent[parent[x]];x=parent[x]
        return x
    def join(x,y):parent[find(x)]=find(y)
    for r in rr:
        a=['stem:'+r['sha256']]+r['families']
        for f in a[1:]:join(a[0],f)
    for r in rr:groups.setdefault(find('stem:'+r['sha256']),[]).append(r['id'])
    return sorted(map(len,groups.values()),reverse=True)
audit={'scope':'DnR preliminary speech-only with metadata-only old exposure and audiobook aliases; never frozen representative test','records':dnr_rows,'summary':b.summarize(dnr_rows),'source_index_sha256':b.digest_file(source_index),'source_index_final':source_index.name=='dnr_speech_index.json','historical_manifest_count':len(paths),'historical_held_family_count':len(prior_held),'historical_training_family_count':len(prior_train),'excluded':dict(denied),'unique_parent_stems':{s:len({r['sha256'] for r in dnr_rows if r['split']==s}) for s in ('train','dev')},'dev_independent_components':component_sizes([r for r in dnr_rows if r['split']=='dev'])}
b.write_json(R/f'dnr_speech_index.{suffix}.json',audit,True)
print(json.dumps({k:v for k,v in audit.items() if k!='records'},indent=2))
