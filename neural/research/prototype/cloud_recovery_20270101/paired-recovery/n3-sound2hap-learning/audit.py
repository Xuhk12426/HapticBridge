"""Independent direct data/method audit; no model optimization or held-out official media."""
import pathlib,json,csv,hashlib,collections,itertools,random
W=pathlib.Path.cwd();D=W/'n3-sound2hap-nc';O=W/'paired-recovery/n3-sound2hap-learning';p=json.loads((O/'plan.private.json').read_bytes());A=['freqshift','hapticgen','percept','pitchmatch']
by={k:[r for r in p['rows'] if r['role']==k] for k in ['fit','internal-development']};assert len(by['fit'])==81 and len(by['internal-development'])==30
for k,fn in [('source_id',str),('uploader',lambda x:x.casefold()),('id',str)]:assert not ({fn(r[k]) for r in by['fit']}&{fn(r[k]) for r in by['internal-development']})
assert all(r['source_split'] in ('train','expansion-train') for r in p['rows'])
# Exhaustively swap anonymous raters independently within each candidate pair; all 666 soft labels invariant.
counts=collections.Counter();margins=[]
def target(a,b):
 ds=[x-y for x in a for y in b];return (sum(x>0 for x in ds)+sum(x==0 for x in ds)/2)/4, min(ds)>0 or max(ds)<0
for r in p['rows']:
 q=pathlib.Path('train') if r['source_split']=='train' else pathlib.Path(f"expansion-train/batch-{r['batch']:02}")
 with (D/'private-labels'/q/'ratings.csv').open() as f: rr={x['algorithm']:(int(x['rating_1']),int(x['rating_2'])) for x in csv.DictReader(f) if x['audio_id']==r['id']}
 assert len(rr)==4 and set(rr)==set(A);counts['originals']+=1
 for a,b in itertools.combinations(A,2):
  t,d=target(rr[a],rr[b]);assert all(target(x,y)==(t,d) for x in [rr[a],rr[a][::-1]] for y in [rr[b],rr[b][::-1]])
  counts['pair_permutation_exhaustive']+=1;counts['decisive']+=d;counts['decisive_'+r['role']]+=d;counts['soft_ties']+=(t==.5)
assert counts['pair_permutation_exhaustive']==666 and counts['decisive']==289 and counts['decisive_fit']==200 and counts['decisive_internal-development']==89
for r in p['rows']:
 q=pathlib.Path('train') if r['source_split']=='train' else pathlib.Path(f"expansion-train/batch-{r['batch']:02}")
 for role,path in r['paths'].items():assert hashlib.sha256((D/'private-payload'/q/path).read_bytes()).hexdigest()==r['sha'][role];counts['publisher_sha_verified']+=1
s=json.loads((O/'summary.sanitized.json').read_bytes());assert s['rating_pair']['permutation_invariant_decisive']==counts['decisive'] and s['rating_pair']['soft_ties']==counts['soft_ties']
audit=dict(scope='train-only NC independent structural checks and exact reproducibility; no official sealed eval or physical claim',counts=dict(counts),all_group_keys_disjoint=True,fit_only_normalization_and_optimization='reviewed run.py: mu/std and pair objective mask restrict fit; source features on dev only used for scoring; fixed regularization; no category or family ID features',limitation='Algorithm identity is included in both waveform-conditioned models; fair algorithm prior comparison but cannot port directly to arbitrary native-renderer PCM lacking candidate algorithm label. No domain bridge unless separately prospectively validated. Aggregate feature diagnostic does not establish temporal causality runtime or preference reward. Actual decisive interval ordering cannot recover hidden rater identities.',reproduction_equal=(O/'summary.sanitized.json').read_bytes()==(O/'summary.first.json').read_bytes() and (O/'weights.private.json').read_bytes()==(O/'weights.first.private.json').read_bytes())
assert audit['reproduction_equal'];(O/'audit.sanitized.json').write_text(json.dumps(audit,indent=2)+'\n');print(json.dumps(audit,indent=2))
