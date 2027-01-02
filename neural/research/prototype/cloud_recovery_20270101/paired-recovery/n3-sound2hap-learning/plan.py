import hashlib,json,collections,pathlib
W=pathlib.Path.cwd(); D=W/'n3-sound2hap-nc/metadata'; O=W/'paired-recovery/n3-sound2hap-learning'
def sha(b):return hashlib.sha256(b).hexdigest()
def load(n):return json.loads((D/n).read_bytes())
a=load('prospective-panel.json');b=load('prospective-expansion-train.json');rows=[r for r in a['rows'] if r['split']=='train']+b['rows'];assert len(rows)==len({r['freesound_id'] for r in rows})==len({r['source_author'].casefold() for r in rows})==111
by=collections.defaultdict(list)
for r in rows:by[r['category']].append(r)
hfs={r['path']:r['lfs']['oid'] for n in ['selected-hf-expected.json','expansion-hf-expected.json'] for r in load(n)}
chosen=[]
for c,rs in sorted(by.items()):
 rs=sorted(rs,key=lambda r:sha(('HB-N3-PREF-LEARN-20270101|'+r['id']).encode()));n=max(1,round(len(rs)*.25)) if len(rs)>1 else 0
 for i,r in enumerate(rs):
  assert r['split'] in ('train','expansion-train') and r['esc_fold'] in (1,2,3) and r['sound2hap_license']=='CC BY-NC 4.0'
  chosen.append(dict(id=r['id'],category=c,source_id=r['freesound_id'],uploader=r['source_author'],source_license=r['original_attribution_license'],source_split=r['split'],batch=r.get('acquisition_batch'),paths=r['paths'],sha={k:hfs[v] for k,v in r['paths'].items()},role='internal-development' if i<n else 'fit'))
plan=dict(scope='NC Sound2Hap preference learning, 111 training originals only; all four candidates and two anonymous ratings; independent source/uploader groups; category-stratified metadata-hash internal development held out from fit; sealed official validation/test untouched.',seed='HB-N3-PREF-LEARN-20270101',rows=chosen,hyperparameters={'regularization_mean_logistic_l2':0.05,'soft_pair_target':'mean of four cross-rater comparisons; ties 0.5; invariant to anonymous rating ordering; primary unanimous disjoint intervals; report any disagreement and dual aligned sensitivity only descriptive','temporal_features':'causal trailing 100ms at 20ms cadence, 5s pooled descriptors; within-source comparisons only; fixed 0,+/-40,+/-100ms cross correlations averaged not max; 20-240 Hz common band separately; clip-level predictor not realtime inference; no candidate waveforms to renderer','models':['tie','algorithm only','candidate waveform features only','source-conditioned with analytic envelope/shape similarities + fixed interactions','shuffled labels control','analytic temporal shape ranking'], 'bootstrap':'10000 resamples independent dev source groups; strict pair log loss improvement and unanimous accuracy over strongest comparator; CI positive required; no hyperparameter selection on development'})
p=O/'plan.private.json';assert not p.exists();p.write_text(json.dumps(plan,indent=2,sort_keys=True)+'\n');p.chmod(0o600);print(sha(p.read_bytes()),collections.Counter(r['role'] for r in chosen));print('category counts',[(c,len(rs)) for c,rs in sorted(by.items())])
