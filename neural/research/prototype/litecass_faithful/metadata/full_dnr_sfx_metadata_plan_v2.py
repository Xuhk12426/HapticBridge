"""Metadata-only screening of official DnR v3 combined SFX. No audio acquisition or authorization to train."""
import collections,csv,hashlib,io,json,pathlib,re,tarfile,zipfile
root=pathlib.Path(__file__).resolve().parent
manifest=root/'recovered-metadata/netflix-metadata.tar.gz'; hf=root/'recovered-metadata/hf-pinned-metadata.json';meta=pathlib.Path('/tmp/hb-fsd-meta.zip'); gt=pathlib.Path('/tmp/hb-fsd-groundtruth.zip');v2=root/'DNR_105_PROSPECTIVE_V2.private.json';sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
expected={'netflix':(manifest,'777202b3c9d12e610c6f0c6567dbf1a0af5e81c7f02f7ccb4d6f8d390cd4fe05'),'hf':(hf,'162f218f04bb42d69905936235fedac8894a0e52a833d3daf55d7ccfd7287f8f'),'fsd_meta':(meta,'9a738e032546f9a2c6e3d04566928d04a65fb79b422cc9d78bb781723537bd19'),'fsd_groundtruth':(gt,'db2396260a7b1fb06feb6ccac71685794fc89917d71c3a8d64a1de85c2cc0ebf'),'corrected105':(v2,'718c087e1ce4ceb3536e7b7eae894dd2686ec85134272662f7476d6c753522cf')}
for k,(p,h) in expected.items(): assert sha(p)==h,(k,sha(p))
rev='24b089134ed926a364e4d165c47938cc76afbbd1'; h=json.loads(hf.read_text());assert h['id']=='kwatcharasupat/dnr-v3-multilingual' and h['sha']==rev;files={x['rfilename']:x for x in h['siblings'] if x['rfilename'].startswith('flac/')};assert len(files)==46800
exclude105={(r['split'],r['scene']) for r in json.loads(v2.read_text())['scenes']};assert len(exclude105)==105
source={};labels={}
with zipfile.ZipFile(meta) as z:
 for s in ('dev','eval'):source.update(json.loads(z.read(f'FSD50K.metadata/{s}_clips_info_FSD50K.json')))
with zipfile.ZipFile(gt) as z:
 for s in ('dev','eval'):
  for r in csv.DictReader(io.StringIO(z.read(f'FSD50K.ground_truth/{s}.csv').decode())):labels[r['fname']]=set(r['labels'].split(','))
roles=collections.defaultdict(dict)
with tarfile.open(manifest) as z:
 for m in z:
  p=m.name.split('/')
  if not m.isfile() or len(p)!=5 or p[:2]!=['multi','manifest'] or p[4] not in ('sfx_fg.csv','sfx_bg.csv'):continue
  key=(p[2],p[3]);role=p[4][:-4];assert role not in roles[key]
  rows=list(csv.DictReader(io.TextIOWrapper(z.extractfile(m),encoding='utf-8')));ids={pathlib.PurePosixPath(r['file']).stem for r in rows};assert all(re.fullmatch(r'\d+',i) for i in ids);roles[key][role]=ids
assert collections.Counter(k[0] for k in roles)=={'train':6000,'val':600,'test':1200}
assert all(set(x)=={'sfx_fg','sfx_bg'} for x in roles.values()); used={i for v in roles.values() for ids in v.values() for i in ids}; print('unique FSD',len(used),flush=True)
# Explicit exception decisions independently reviewed on actual V2 source metadata.
positive_exclusions={'366419':'transformed unidentified whistled music','121011':'music-tagged carillon performance','320309':'title explicitly harbor + music','196318':'digitized vintage vinyl excerpts with unverified original grant','196333':'digitized vintage vinyl excerpts with unverified original grant','196343':'digitized vintage vinyl excerpts with unverified original grant','196345':'digitized vintage vinyl excerpts with unverified original grant','196347':'digitized vintage vinyl excerpts with unverified original grant','178182':'third-party YouTube recordings without original permission'}
# Evidence-based exceptions only: known mechanical sound/physical disc noise, not a music performance.
mechanical={'315753','156312','156318','156322','156327','156328','156333','156337','336606','336607','336608'}
# More mechanical vinyl sources by same uploader and independently matching exact physical-noise metadata pattern (no track title or performance).
def physical_vinyl(q):
 return q.get('uploader')=='dayvonjersen' and q.get('license')=='http://creativecommons.org/publicdomain/zero/1.0/' and 'lead-ins and lead-outs from dirty/scratched records' in q.get('description','') and {'noise','crackle','static','vinyl','hiss'}<=set(q.get('tags',[]))
# Metadata predicates narrow to evidence of music in the recorded material, or concrete adverse origin. Do not treat a sound *for* music, rhythmic mechanical noise, unknown creator aliases, or bare CC license as prohibition.
music_title=re.compile(r'\b(background music|music box|song|soundtrack|theme tune|melody|musical performance|carillon loop|harbor\s*\+\s*music|piano piece|orchestra)\b',re.I)
music_desc=re.compile(r'\b(?:background music (?:playing|can be heard|is audible)|music (?:playing|can be heard|is audible) (?:in|from|on)|recorded (?:a |the )?(?:song|musical performance|piece of music)|(?:whistled|whistling) (?:a )?song|(?:samples?|snippets?|excerpts?) (?:of|from) (?:a |the )?(?:song|soundtrack|music album)|music extracted from|sampled from (?:a |the )?(?:song|music track|soundtrack)|recorded from (?:a |the )?(?:radio (?:song|music)|music cd|music channel))\b',re.I)
thirdparty=re.compile(r'\b(?:digitized vinyl records|unofficial vintage vinyl|taken from various YouTube videos|ripped from (?:a |the )?(?:movie|game|film|song)|extracted from (?:a |the )?(?:commercial game|feature film|movie|video game|song|soundtrack)|sampled from (?:a |the )?(?:commercial music|commercial game|feature film|movie|video game|song|soundtrack)|recorded from (?:a |the )?(?:commercial game|movie|feature film|song|soundtrack))\b',re.I)
restrict=re.compile(r'\b(?:all rights reserved|not for commercial use|non[- ]commercial use only|no commercial use|do not use commercially|copyrighted source)\b',re.I)
def classify(i):
 if i not in source or i not in labels:return ['missing official FSD metadata or labels']
 q=source[i];l=labels[i];reasons=[]
 if q.get('license') not in ('http://creativecommons.org/licenses/by/3.0/','http://creativecommons.org/publicdomain/zero/1.0/'):reasons.append('not documented permitted CC0/BY3 source')
 if l&{'Music','Human_voice','Sound_reproduction'}:reasons.append('official label under excluded category: '+','.join(sorted(l&{'Music','Human_voice','Sound_reproduction'})))
 if i in positive_exclusions:reasons.append('specific source review: '+positive_exclusions[i])
 if i in mechanical or physical_vinyl(q):return reasons
 title=q.get('title','');desc=q.get('description','');tags={s.casefold().replace('_',' ') for s in q.get('tags',[])}
 # Natural bird song exemption, physical mechanism naming, nonmusic use in music composition.
 natural=bool(re.search(r'\b(?:bird|birdsong|bird song|songbird|whale song|frog song|animal song|cricket song)\b',title,re.I)) or bool(tags&{'bird','birdsong','birds','bird call','whale','frog','nature','animal'})
 # Need strong combined title & positive music-specific tag (unless explicit title collision). This avoids false holds for music-adjacent FX and instrument one-shots.
 if music_title.search(title) and not natural and (tags&{'music','song','melody','soundtrack','tune','carillon','piano','orchestra','musical','musical instrument','music box'} or re.search(r'background music|music box|harbor\s*\+\s*music|carillon loop|theme tune|soundtrack',title,re.I)):
  reasons.append('music performance or named music content in title/tags')
 if music_desc.search(desc) and not re.search(r'no (?:background )?music|without music|not music',desc,re.I):reasons.append('explicit described musical material')
 if thirdparty.search(desc) and not re.search(r'US Government|U\.S\. Government|public domain|CC0|CC BY|Creative Commons',desc,re.I):reasons.append('explicit third-party recording origin without stated compatible provenance')
 # NC only is not inherently prohibited for approved private study; conflict means disclosure/hold direct copy pending source disposition. Avoid generic use examples.
 if restrict.search(desc) and not re.search(r'you may use .*commercial and non-commercial|both commercially/non-commercially',desc,re.I):reasons.append('explicit conflicting restriction in source description')
 return sorted(set(reasons))
flagged={i:classify(i) for i in sorted(used)};flagged={i:v for i,v in flagged.items() if v};print('flagged source IDs',len(flagged),'reason incidences',collections.Counter(a for v in flagged.values() for a in v),flush=True)
# Verify exact official scene SFX role path/checksum.
eligible=[];excluded=[];direct={};summary=collections.Counter();excluded_reason=collections.Counter();total_bytes=collections.Counter()
for (split,scene),rs in sorted(roles.items()):
 p=f'flac/{split}/{scene}/sfx.flac';q=files[p];assert q['size']>0 and re.fullmatch(r'[0-9a-f]{64}',q['lfs']['sha256']);ids=rs['sfx_fg']|rs['sfx_bg'];bad=sorted(ids&set(flagged));row={'split':split,'scene':scene,'path':p,'bytes':q['size'],'sha256':q['lfs']['sha256'],'official_revision':rev,'fg_source_count':len(rs['sfx_fg']),'bg_source_count':len(rs['sfx_bg']),'unique_source_count':len(ids)}
 if (split,scene) in exclude105:excluded.append({**row,'status':'corrected105_cloud_scope','flagged_ids':';'.join(bad),'reasons':'corrected V2 cloud collection; no duplicate local acquisition'});summary[(split,'cloud_v2')]+=1;continue
 if bad:
  reasons=sorted({x for i in bad for x in flagged[i]});excluded.append({**row,'status':'external_retrieval_hold','flagged_ids':';'.join(bad),'reasons':'; '.join(reasons)});summary[(split,'external_hold')]+=1;excluded_reason.update(reasons)
 else:eligible.append(row);summary[(split,'eligible')]+=1;total_bytes[split]+=row['bytes']
assert len(eligible)+len(excluded)==7800 and not ({(r['split'],r['scene']) for r in eligible}&exclude105)
def outcsv(p,rows):
 with p.open('x',encoding='utf-8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
out=root/'DNR_FULL_ROLE_SFX_LOCAL_ELIGIBLE_V2.csv';eout=root/'DNR_FULL_ROLE_SFX_LOCAL_EXCLUDED_V2.csv';sout=root/'DNR_FULL_ROLE_SFX_SOURCE_FLAGS_V2.private.json';rout=root/'DNR_FULL_ROLE_SFX_LOCAL_RECEIPT_V2.json'
outcsv(out,eligible);outcsv(eout,excluded)
with sout.open('x',encoding='utf-8') as f:json.dump({'source_count':len(used),'flagged':{i:{'reasons':rs,'title':source.get(i,{}).get('title'),'uploader':source.get(i,{}).get('uploader'),'license':source.get(i,{}).get('license'),'labels':sorted(labels.get(i,set()))} for i,rs in flagged.items()}},f,indent=2,ensure_ascii=False)
receipt={'scope':'metadata-only official combined SFX retrieval candidate triage; no training/distribution/blanket legal clearance; no protected music external retrieval; unknowns/false-negative risks remain, actual source or access contradiction overrides candidacy; exclude 105 cloud scenes','revision':rev,'official_file_base':'https://huggingface.co/datasets/kwatcharasupat/dnr-v3-multilingual/resolve/'+rev+'/','metadata_pins':{k:digest for k,(p,digest) in expected.items()},'official_sources':{'dnr':'https://arxiv.org/html/2407.07275v2#S2.SS4','fsd':'https://zenodo.org/records/4060432','hf':'https://huggingface.co/datasets/kwatcharasupat/dnr-v3-multilingual/tree/'+rev},'full_count':7800,'eligible':len(eligible),'excluded':len(excluded),'split_status':{s:{k:summary[s,k] for k in ('eligible','external_hold','cloud_v2')} for s in ('train','val','test')},'eligible_bytes':dict(total_bytes),'flagged_unique_sources':len(flagged),'unique_source_ids':len(used),'scene_exclusion_reason_counts':dict(excluded_reason),'retrieval_rule':'Use exact approved role path only, no music/mixture, verify SHA-256 and size; do not bypass explicit denial, do not train; keep test sealed (hash-only); candidate does not certify every underlying grant. Metadata exclusions are external acquisition holds, not automatically legal disqualification.','output_sha256':{'eligible_csv':sha(out),'excluded_csv':sha(eout),'source_flags_json':sha(sout)}}
with rout.open('x',encoding='utf-8') as f:json.dump(receipt,f,indent=2);f.write('\n')
print(json.dumps(receipt,indent=2),flush=True);print('receipt SHA',sha(rout),flush=True)
