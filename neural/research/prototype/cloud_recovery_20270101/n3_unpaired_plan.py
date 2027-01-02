"""Freeze commercial-compatible unpaired TRAIN-only N3 acoustic evidence plan."""
from pathlib import Path
import sys,json,hashlib
from collections import defaultdict,Counter
W=Path.cwd();sys.path.insert(0,str(W/'HapticBridge/neural/research/prototype'))
from on_demand_curriculum import SourceBank,canonical,digest
from continue_expanded_curriculum import conservative_components,corpus_identity
from recording_deck_curriculum import recording_identity
r=json.loads((W/'paired-recovery/roster400.private.json').read_bytes())
base=[W/'handoff-input/expanded-first'/f'{n}.json' for n in ('legacy','libri','dnr-speech','effects','music')]
by={digest(x.read_bytes()):x for x in base};base=[by[h] for h in r['binding']['base_index_sha256']]
adds=[W/'speech-expansion/dnr_speech_index.train-delta-ordered.json',W/'effects-work/hb-effects-train-addon-500plus-20270101.json',W/'music-expansion-2/ragtime-bank-train-only-restored.json']
bank=SourceBank.from_indexes([*base,*adds],cache_bytes=0)
rec=json.loads((W/'paired-recovery/selected-recovery-receipt.private.json').read_bytes());found=rec['verified_paths']
comp=conservative_components(bank);eligible=[]
for x in bank.rows:
 if x.role!='effects' or x.split!='train' or not x.path.is_file():continue
 if found.get(str(x.path.relative_to(W)))!=x.sha256:continue
 if x.provenance.get('rights') not in ('CC0-1.0','CC-BY-3.0','CC-BY-4.0'):continue
 n=((x.end-x.start)*48000+x.sample_rate-1)//x.sample_rate
 if n<54240:continue # 126 * 240 history +100 *240 scored
 eligible.append(x)
assert len(eligible)==250
groups=defaultdict(list)
for x in eligible:groups[comp[x.id]].append(x)
assert len(groups)==241
seed=2027010141;defkey=lambda *x:digest(canonical([seed,*x]))
by_corpus=defaultdict(list)
for g,xs in groups.items():by_corpus['+'.join(sorted({corpus_identity(x) for x in xs}))].append(g)
monitor=set()
for corpus,gs in by_corpus.items():
 ordered=sorted(gs,key=lambda g:defkey('split',corpus,g))
 monitor.update(ordered[::5])
rows=[]
for x in sorted(eligible,key=lambda r:r.id):
 n=((x.end-x.start)*48000+x.sample_rate-1)//x.sample_rate;length=min(n//240*240,102240)
 # fixed aligned native crop; no amplitude-based selection.
 start=int(defkey('window',x.id)[:16],16)%((n-length)//240+1)*240
 group=comp[x.id]
 rows.append(dict(id=x.id,sha256=x.sha256,path=str(x.path.relative_to(W)),group=group,recording=recording_identity(x),corpus=corpus_identity(x),rights=x.provenance['rights'],
   split='internal-monitor' if group in monitor else 'fit',native_channels=x.channels,native_sample_rate=x.sample_rate,source_seconds=x.seconds,window_start_48k=start,window_samples_48k=length,score_start_frames=126))
plan=dict(scope='commercial-compatible TRAIN-only acoustic representation pretraining; no tactile target, no N3 activation',seed=seed,
 index_sha256=[x['sha256'] for x in bank.indexes],recovery_receipt_sha256=digest((W/'paired-recovery/selected-recovery-receipt.private.json').read_bytes()),
 bridge_sha256='e47754d188f2e802e30fd60e31aeda5b63d2650515aac72d3b46899e5e1188e4',
 renderer_sha256=digest((W/'renderer-recovery-exact/HapticBridge/tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll').read_bytes()),
 rows=rows,design='all 250 exact explicit CC0/BY native eligible train originals, group-stable monitor, native contiguous 1.13–2.13s no per-source boost or normalization; true history 126 frames, score >=100; actual continuous renderer evidence, exact identity render parity per source; invalid PCM/geometry documented not replaced. Native stereo preserved.')
p=W/'paired-recovery/n3-unpaired-plan.private.json';p.write_bytes(canonical(plan));p.chmod(0o600)
print(digest(p.read_bytes()),len(rows),len(groups),Counter(r['split'] for r in rows),Counter(r['corpus'] for r in rows))
