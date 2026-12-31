#!/usr/bin/env python3
"""Metadata-only DnR heldout source family audit, no media acquisition or output."""
import argparse,csv,gzip,hashlib,io,json,pathlib,re,tarfile,collections,itertools,random

NETFLIX_SHA='777202b3c9d12e610c6f0c6567dbf1a0af5e81c7f02f7ccb4d6f8d390cd4fe05'
HF_SHA='02a8725dbbede1ce57088c0729e568fb879b1120adfbe0c23f0f6ae650511a3f'
REV='24b089134ed926a364e4d165c47938cc76afbbd1'
ALIASES={'22472':'monplaisir','22473':'monplaisir','19816':'monplaisir'}
FAMILIES={'PD','PDM','CC0','BY','BY-SA'}
KEYS=('music_id','artist','album','speech_path','speech_family','fx_id')
OLD={('train','002919'),('train','004453'),('val','000117'),('test','000311')}
STEMS=('mixture','speech','music','sfx','sfx_fg','sfx_bg')
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def table(p):
    with gzip.open(p,'rt',encoding='utf8') as f:return list(csv.DictReader(f))
def speech_key(path):
    parts=path.split('cass-data-cleaned/',1)[1].split('/')
    corp,base=parts[0],pathlib.PurePosixPath(path).stem
    if corp=='speech-english-slr12-librispeech-hq':fam=base.split('-')[0]
    elif 'aishell3' in corp:fam=base[:7]
    elif '-google' in corp and re.match(r'^[a-z]+_\d+_',base):fam='_'.join(base.split('_')[:2])
    elif 'aucite' in corp or 'faroese' in corp or 'german' in corp:fam=re.sub(r'[_-]?\d+$','',base)
    else:fam=base
    return corp,fam
def merged(data,scenes,attrs):
    return {(a,v) for k in scenes for a in attrs for v in data[k][a]}
def components(data,scenes,attrs):
    par={k:k for k in scenes};seen={}
    def root(k):
        while par[k]!=k:par[k]=par[par[k]];k=par[k]
        return k
    for k in sorted(scenes):
        for a in attrs:
            for v in sorted(data[k][a]):
                key=(a,v)
                if key in seen:par[root(k)]=root(seen[key])
                else:seen[key]=k
    return sorted(collections.Counter(root(k) for k in scenes).values(),reverse=True)
def stats(data,scenes):
    fields=KEYS+('corpus','fg_fx_id','bg_fx_id','fg_lufs_bin','fg_submix_lufs_bin')
    return {a:len({v for k in scenes for v in data[k][a]}) for a in fields}
def greedy(data,pool,attrs,rounds=25):
    pool=sorted(pool);bykey=collections.defaultdict(set)
    for k in pool:
        for x in merged(data,[k],attrs):bykey[x].add(k)
    adj={k:set().union(*(bykey[x] for x in merged(data,[k],attrs)))-{k} for k in pool}
    best=[];rnd=random.Random(61)
    for i in range(rounds):
        alive=set(pool);picked=[]
        while alive:
            if i==0:k=min(alive,key=lambda k:(len(adj[k]&alive),k))
            else:k=min(sorted(alive),key=lambda k:(len(adj[k]&alive)+rnd.random()*3,k))
            picked.append(k);alive-=adj[k]|{k}
        if len(picked)>len(best):best=picked
    assert len(merged(data,best,attrs))==sum(len(merged(data,[k],attrs)) for k in best)
    return best,bykey
def lp_upper(pool,bykey):
    """Bounded continuous set-packing relaxation, integer optimum <= floor."""
    try:
        from scipy.optimize import linprog
        from scipy.sparse import coo_matrix
    except ImportError:return {'status':'SciPy unavailable'}
    cols={k:i for i,k in enumerate(sorted(pool))};rr=[];cc=[]
    for row,(_,members) in enumerate(sorted(bykey.items())):
        for k in sorted(members):rr.append(row);cc.append(cols[k])
    mat=coo_matrix(([1.]*len(rr),(rr,cc)),shape=(len(bykey),len(pool))).tocsr()
    r=linprog([-1.]*len(pool),A_ub=mat,b_ub=[1.]*len(bykey),bounds=(0,1),method='highs',
             options={'time_limit':3.0})
    return {'status':int(r.status),'continuous_upper_bound':float(-r.fun) if r.success else None}
def occupancy(data, scenes, min_frames=4800):
    """Annotation timing sweep, not signal activity, quietness or independence."""
    results=collections.defaultdict(lambda:{'windows':0,'frames':0,'scenes':set(),'speech':set(),
                                          'music':set(),'artist':set(),'album':set(),'fg':set(),'joint':set()})
    for k in sorted(scenes):
        d=data[k]
        bounds=sorted({v for role in ('speech.csv','music.csv','sfx_fg.csv','sfx_bg.csv')
                       for x in d[role+'_times'] for v in x[:2]})
        for a,b in zip(bounds,bounds[1:]):
            if b-a<min_frames:continue
            dx,mx,fg,bg=([x for x in d[role+'_times'] if x[0]<=a and x[1]>=b]
                         for role in ('speech.csv','music.csv','sfx_fg.csv','sfx_bg.csv'))
            cats=[]
            if len(dx)==1:cats.append('single_speech')
            if len(mx)==1:cats.append('single_music')
            if len(dx)==len(mx)==1:cats.append('single_both_nuisance')
            if len(dx)==len(mx)==len(fg)==1:cats.append('single_all_three')
            if len(dx)==len(mx)==len(fg)==1 and not bg:cats.append('single_all_three_no_bg')
            if len(dx)==1 and not mx and not fg and not bg:cats.append('speech_only_no_fx')
            if len(mx)==1 and not dx and not fg and not bg:cats.append('music_only_no_fx')
            for cat in cats:
                z=results[cat];z['windows']+=1;z['frames']+=b-a;z['scenes'].add(k)
                if len(dx)==1:z['speech'].add(dx[0][2])
                if len(mx)==1:
                    z['music'].add(mx[0][2]);z['artist'].add(mx[0][3]);z['album'].add(mx[0][4])
                if len(fg)==1:z['fg'].add(fg[0][2])
                if len(dx)==len(mx)==len(fg)==1:z['joint'].add((dx[0][2],mx[0][3],fg[0][2]))
    return {cat:{k:len(v) if isinstance(v,set) else v for k,v in z.items()} for cat,z in results.items()}

def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--research-dir',type=pathlib.Path,required=True);a.add_argument('--netflix-metadata',type=pathlib.Path,required=True);a.add_argument('--hf-metadata',type=pathlib.Path,required=True);a.add_argument('--output',type=pathlib.Path,required=True);args=a.parse_args()
    if sha(args.netflix_metadata)!=NETFLIX_SHA or sha(args.hf_metadata)!=HF_SHA:raise ValueError('metadata digest mismatch')
    p=args.research_dir
    meta=json.loads(args.hf_metadata.read_text())
    if meta['sha']!=REV:raise ValueError('pinned revision mismatch')
    hf={x['rfilename']:x for x in meta['siblings'] if x['rfilename'].startswith('flac/')}
    with (p/'DNR_102_CANDIDATE_SCENES.csv').open() as f:
        frozen_rows={(x['split'],x['scene']):x for x in csv.DictReader(f)}
    frozen=set(frozen_rows)
    if collections.Counter(k[0] for k in frozen)!={'train':60,'val':12,'test':30}:raise ValueError('frozen candidate counts mismatch')
    tr={x['fma_track_id']:x for x in table(p/'DNR_SOURCE_MANIFEST.tracks.csv.gz')}
    data={};fgcounts=collections.Counter()
    for x in table(p/'DNR_SOURCE_MANIFEST.scenes.csv.gz'):
        k=x['split'],x['scene_id'];ids=set(x['music_source_ids'].split(';'))
        if k not in frozen|OLD and (k[0] not in {'val','test'} or not ids or any(i not in tr or tr[i]['license_family'] not in FAMILIES for i in ids)):continue
        arts={ALIASES.get(tr[i]['artist_id'],tr[i]['artist_id']) for i in ids}
        if arts&{'','-1'}:continue
        d=data[k]=collections.defaultdict(set);d['music_id']=ids;d['artist']=arts;d['album']={tr[i]['album_id'] for i in ids}-{'','-1'}
    with tarfile.open(args.netflix_metadata) as tf:
        for m in tf:
            parts=m.name.split('/');k=tuple(parts[2:4])
            if len(parts)!=5 or k not in data or not m.isfile() or parts[4] not in ('speech.csv','music.csv','sfx_fg.csv','sfx_bg.csv'):continue
            d=data[k]
            for e in csv.DictReader(io.TextIOWrapper(tf.extractfile(m),encoding='utf-8')):
                ep=e['file'];start=int(e['start_sample']);end=start+int(e['length_sample'])
                if parts[4]=='speech.csv':
                    corp,fam=speech_key(ep);d['corpus'].add(corp);d['speech_path'].add(ep);d['speech_family'].add(corp+'/'+fam)
                    d.setdefault('speech.csv_times',[]).append((start,end,corp+'/'+fam,None,None))
                elif parts[4]=='music.csv':
                    ident=str(int(pathlib.PurePosixPath(ep).stem.split('_')[0]))
                    artist=ALIASES.get(tr[ident]['artist_id'],tr[ident]['artist_id'])
                    d.setdefault('music.csv_times',[]).append((start,end,ident,artist,tr[ident]['album_id']))
                else:
                    x=pathlib.PurePosixPath(ep).stem;d['fx_id'].add(x)
                    d.setdefault(parts[4]+'_times',[]).append((start,end,x,None,None))
                    if parts[4]=='sfx_fg.csv':
                        fgcounts[k]+=1;d['fg_fx_id'].add(x)
                        d['fg_lufs_bin'].add(str(int(float(e['lufs'])//8)))
                        d['fg_submix_lufs_bin'].add(str(int(float(e['submix_lufs'])//8)))
                    else:d['bg_fx_id'].add(x)
    split={s:{k for k in frozen if k[0]==s} for s in ('train','val','test')}
    assert set(data)>=frozen|OLD
    audit={}
    for s,c in split.items():
        audit[s]={'scene_count':len(c),'foreground_annotations':sum(fgcounts[k] for k in c),'unique_keys':stats(data,c),
                  'components':{a:components(data,c,[a]) for a in KEYS+('fg_fx_id','bg_fx_id')},
                  'combined_components':components(data,c,KEYS)}
    cross={}
    for a,b in itertools.combinations(split,2):
        cross[a+'-'+b]={x:len(merged(data,split[a],[x])&merged(data,split[b],[x])) for x in KEYS}
    history={}
    for k in sorted(OLD):
        history['/'.join(k)]={s:{x:sorted(v for _,v in merged(data,[k],[x])&merged(data,c,[x])) for x in KEYS} for s,c in split.items()}
    feasibility={}
    for s in ('val','test'):
        excluded=merged(data,frozen-split[s],KEYS)
        pool={k for k in data if k[0]==s and k not in OLD and not (merged(data,[k],KEYS)&excluded)}
        full,bykey=greedy(data,pool,KEYS)
        fg,_=greedy(data,pool,('fg_fx_id',))
        frozen_full,_=greedy(data,split[s],KEYS)
        frozen_fg,_=greedy(data,split[s],('fg_fx_id',))
        feasibility[s]={'eligible_pool':len(pool),'full_key_disjoint_greedy':len(full),'full_key_relaxation':lp_upper(pool,bykey),
                       'fg_disjoint_greedy':len(fg),'frozen_full_key_disjoint':len(frozen_full),'frozen_fg_disjoint':len(frozen_fg),
                       'frozen_fg_disjoint_ids':[k[1] for k in frozen_fg]}
    # Preserve original test30, choose at least 3 additional original-test-FG-disjoint scenes.
    # Conservatively exclude optional old training scene 004453's known keys too.
    exclusion=merged(data,split['train']|split['val']|{('train','004453')},KEYS)
    original_fg=merged(data,split['test'],('fg_fx_id',))
    original_fx=merged(data,split['test'],('fx_id',))
    source_nuisance=('artist','album','speech_family','corpus')
    proxies=('fg_lufs_bin','fg_submix_lufs_bin')
    seen_n=merged(data,split['test'],source_nuisance)
    seen_p=merged(data,split['test'],proxies)
    # Ensure new foreground does not recur even as background in original test, and
    # original foreground does not recur as background in additions.
    original_fg_ids={v for _,v in original_fg};original_fx_ids={v for _,v in original_fx}
    extra_pool={k for k in data if k[0]=='test' and k not in frozen|OLD and not(merged(data,[k],KEYS)&exclusion)
                and not(data[k]['fg_fx_id']&original_fx_ids) and not(data[k]['fx_id']&original_fg_ids)}
    supplements=[];supplement_details=[]
    for _ in range(3):
        if not extra_pool:raise ValueError('insufficient independent foreground supplements')
        def utility(k):
            # Prefer novel nuisance corpus, family, artist and album evidence, then
            # uncovered LUFS proxy bins and source means. No model or acoustic labels.
            n=merged(data,[k],source_nuisance)-seen_n
            return (sum(3 if a=='corpus' else 1 for a,_ in n),
                    len(merged(data,[k],proxies)-seen_p),len(data[k]['fg_fx_id']),-int(k[1]))
        k=max(extra_pool,key=utility);supplements.append(k);d=data[k]
        files={}
        for stem in STEMS:
            path=f'flac/{k[0]}/{k[1]}/{stem}.flac';v=hf[path];files[stem]={'path':path,'bytes':v['size'],'sha256':v['lfs']['sha256']}
        supplement_details.append({'split':k[0],'scene':k[1],'files':files,'compressed_bytes':sum(v['bytes'] for v in files.values()),
            'new_nuisance_keys':dict(collections.Counter(a for a,_ in merged(data,[k],source_nuisance)-seen_n)),
            'new_lufs_proxy_bins':sorted(merged(data,[k],proxies)-seen_p),'unique_keys':stats(data,[k]),
            'foreground_annotations':fgcounts[k],'foreground_recording_ids':sorted(d['fg_fx_id']),
            'source_rights_status':'metadata candidate; no audio retrieved; independent rights and acoustic/source-family checks remain'})
        seen_n|=merged(data,[k],source_nuisance);seen_p|=merged(data,[k],proxies)
        # Explicitly forbid any cross foreground-vs-other FX repeat among new scenes.
        extra_pool={r for r in extra_pool-{k} if not(data[r]['fg_fx_id']&d['fx_id']) and not(data[r]['fx_id']&d['fg_fx_id'])}
    augmented=split['test']|set(supplements)
    primary={('test',x) for x in feasibility['test']['frozen_fg_disjoint_ids']}|set(supplements)
    if len(primary)<30 or len(components(data,primary,['fg_fx_id']))!=len(primary):raise ValueError('primary foreground cluster floor failed')
    assert not (merged(data,augmented,KEYS)&exclusion)
    receipt={'scope':'metadata-only research planning; no source-rights clearance, audio, learned outcome, or statistical independence guarantee',
      'revision':REV,'neflix_metadata_sha256':NETFLIX_SHA,'hf_metadata_sha256':HF_SHA,'frozen_csv_sha256':sha(p/'DNR_102_CANDIDATE_SCENES.csv'),
      'frozen_audit':audit,'cross_split_known_intersections':cross,'historical_scene_overlap':history,'packing_feasibility':feasibility,
      'supplements':supplement_details,'primary_scene_ids':sorted(k[1] for k in primary),'frozen_secondary_all30':sorted(k[1] for k in split['test']),
      'primary_and_secondary_overlap':len(primary&split['test']),'augmented_test_total':len(augmented),
      'primary_fg_components':components(data,primary,['fg_fx_id']),'augmented_fg_components':components(data,augmented,['fg_fx_id']),
      'primary_known_key_components':components(data,primary,KEYS),'primary_unique_keys':stats(data,primary),
      'role_annotation_occupancy':{'minimum_frames':4800,'sample_rate':48000,
          'primary':occupancy(data,primary),'frozen_secondary':occupancy(data,split['test']),
          'primary_nuisance_components':{'speech':components(data,primary,('speech_path','speech_family')),
            'music':components(data,primary,('music_id','artist','album')),
            'joint':components(data,primary,('speech_path','speech_family','music_id','artist','album'))}},
      'occupancy_limitations':'Published annotation intervals only, >=100ms and split on all role starts and ends. Counts are correlated; single active source is annotation identity, not measured acoustic activity. Quiet measured after authorized decode. Frames are summed interval duration, not independent trial counts.',
      'augmented_unique_keys':stats(data,augmented),'compressed_105_candidate_bytes':sum(int(x['compressed_bytes']) for x in frozen_rows.values())+sum(x['compressed_bytes'] for x in supplement_details),
      'limitations':['Known metadata identifiers and speaker heuristics only; source-family/near-duplicate audit and actual quiet-event acoustic coverage required after authorized decode.',
      'Shared nuisance sources are blocked conditions; do not treat all scenes or all foreground annotations as independent. Use source-family-clustered nuisance analyses and independent physical effect families.',
      'Primary 30 and frozen secondary 30 intentionally overlap; not two independent evaluation panels.',
      'Official mono DnR cannot establish stereo/spatial quality. Separate authorized stereo evidence required.',
      'Rights and actual representative acoustic gating remain independent. No production statistics from this receipt.']}
    args.output.write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n')
    print(json.dumps({k:receipt[k] for k in ('supplements','primary_scene_ids','primary_and_secondary_overlap','primary_fg_components','augmented_fg_components','primary_known_key_components','primary_unique_keys','compressed_105_candidate_bytes')},indent=2))
if __name__=='__main__':main()
