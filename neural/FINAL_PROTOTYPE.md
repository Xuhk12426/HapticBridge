# Final-prototype campaign checkpoint (Dec 29)
Source baseline: 1b3fd6859aa611b817324d878118f8d679600428. SPEC.md unchanged.
No live model activation, signed package, public release, or production claim.

## Corpus expansion
Reproduced all 565 previously eligible source recordings. Acquired all 494
new pinned files. The combined decoded/fingerprint audit retains 1,039 usable
recordings (952 train, 87 validation); 33 records quarantined in total.
36.09 minutes physical effects (previously 6.05), 45.68 minutes genuine dialogue
(previously 35.55), 88.26 minutes music/percussion (previously 56.37).
New sources: original Warzone 2100 licensed voice/effect data (official
README-LICENSING.md, COPYING.ORIGRELEASE and COPYING.NONGPL inspected; no
music or video from this game downloaded); BigSoundBank 92 individually
dedicated CC0 foley/field/percussion recordings with each source page checked;
seven original CC0 recordings with creator-specific public-domain dedication
and pinned Git blob identity. No protected music fetched. 22 isolated
percussion recordings are supplemental ambiguous hard negatives, excluded
from isolated semantic training by default: naturally identical percussion
and physical impacts cannot be distinguished from a single sound in isolation.
They may be included only in appropriately contextualized mixtures.
Related music aliases conservatively grouped together. All source bytes remain
private. This is still a development corpus rather than production-scale data.
For exact identities, licensing and partition see
`evidence/semantic/final-sources.json`, `final-corpus.jsonl.gz`, and
`final-acquisition.json`. The compressed corpus contains metadata only,
not audio. Paths normalized to base/extra directory names.

## Fixed same-corpus hard-negative ablation
Actual reference comparison to the preceding 1,500-step combined texture
model, same 86 held-out source identities and same reference energies.
New term: 0.5 normalized BCE on physical negatives during active
speech/music, doubled weights on the first two hops. It does not penalize
frames with simultaneously labeled physical activity. Unchanged network,
features, sample distribution, optimization steps and actual renderer.

| Metric | Previous | New |
|---|---:|---:|
| Physical frame precision | 72.52% | 81.94% |
| Physical frame recall | 97.29% | 87.31% |
| Normal physical clip retention | 41/43 | 10/43 |
| Quiet physical clip retention (measurable) | 27/28 | 6/28 |
| Dialogue attenuation, hard gate | 4.05 dB | 8.91 dB |
| Music attenuation, hard gate | 2.55 dB | 4.41 dB |

This **fails** the prototype decision: nuisance attenuation increases, but
the renderer loses physical effects. The fixed predeclared diagnostic
thresholds .25, .35, .50, .65 establish the failure is not solely a threshold
calibration issue. At .25, only 26/43 normal and 17/28 quiet effects survive;
dialogue/music attenuation is 6.31/3.63 dB. No threshold tested restores
the former retention while achieving useful suppression. Thus do not
increase negative weighting or train the unchanged gate for 48 hours.
Full report and matching paired-energy comparator in evidence/semantic.

## Reproduction
```sh
python neural/semantic_acquire.py BASE --expanded
python neural/final_acquire.py BASE EXTRA COMBINED
dotnet build tests/NeuralLab -c Release -m:1 -p:UseSharedCompilation=false
python neural/semantic_train.py BASE --features texture --diverse-crops --hard-negative --steps 1500
python neural/semantic_render.py BASE --features texture
python neural/semantic_render.py BASE --features texture --quiet
python neural/final_compare.py neural/evidence/semantic/combined-render.json neural/evidence/semantic/combined-render-quiet.json BASE/semantic/render.json BASE/semantic/render-quiet.json
python neural/final_threshold_probe.py BASE
python -m unittest discover -s neural -p semantic_test.py -v
```
Reference .NET 10.0.405, Python 3.12, PyTorch 2.7.1+cpu.
10 semantic regression tests passed; NeuralLab Release build 0 warnings/errors.
Cloud CPU-only (9 logical CPU, ~9.7 GiB RAM), 20 GiB scratch at attach. No CUDA.
Cloud scratch was empty at reattachment; do not assume its lifetime is
48 hours. Retain exact checkpoints privately and pin manifests for recovery.
Local 175 GB maximum and 25 GB free D-drive policy remains unchanged.

The expanded-data correction and mixed source-conditioned candidate are
separate in-progress experiments. Full production training not started.

## Expanded-corpus isolated ablation
The same hard-negative objective on the expanded corpus (22 ambiguous
percussion recordings excluded) produced 93.6% pooled physical role
recognition and 83.1% frame precision, but only 6/43 normal and 5/28 quiet
rendered clips. On identical prior held-out recordings speech suppression
increased to 10.92 dB and music to 5.08 dB (5.62 dB including the extra
Apache Tomcat holdout). One thousand five hundred updates, same architecture.
Thus even increased genuine data did not resolve the global gating tradeoff.
No model selected on the basis of classification or declining loss.

## Mixed-source candidate, independent audit
Astra High was assigned specifically to the hard learning/architecture
problem. Preserved the existing 43 causal acoustic features and 128-field
tactile boundary; added 72 per-grip V2 features and independent role heads
conditioning a 24,727-parameter direct level/rise predictor. The bounded
1,500-update curriculum used 2,560 scenes; 450 further paired updates used
640 counterfactual triplets from the expanded audit. Code and exact
reproduction instructions are in MIXED_DIAGNOSTIC.md. No agent push or live
routing change. Dot reviewed its source/checkpoint hashes, rebuilt NeuralLab,
and independently evaluated both checkpoints through unchanged production
`semantic-render` using no clean input.

The agent reproduced the historical same-side quiet oracle 29/29 and V2
6/29. Previous learned direct 7/29 and both new direct variants 2/29 and
0/29 show that the learning failure persists. Original/paired direct normal
retention 11/43 and 14/43; quiet 13/28 and 27/28; dialogue/music suppression
13.17/7.87 and 9.88/9.03 dB. In the stricter collision subset paired model
recalled 0/99 speech and 7/92 music events. Isolated recognition cannot
establish simultaneous source separation.

## Independently frozen renderer challenge
Seed 482190, 172 counterfactual pairs, physically plausible normal and
quiet effects against simultaneous speech AND music on the same grip.
Common 250–2500 Hz and varied-spectrum panels; same linear source gains
for clean/mix/control. Uses previously unseen training families from
the development validation split (not the untouched final test partition).
All comparisons use the same clean reference, exact V2 observer and router.
Measurability, paired amplitude, temporal cosine, off-window contrast, and
5 ms onset checks are predeclared. No training/tuning on this panel.

| Candidate | Strict normal/86 | strict quiet/85 | total/171 |
|---|---:|---:|---:|
| Unfiltered V2 | 26 | 0 | 26 |
| Clean-informed direct oracle | 81 | 80 | 161 |
| Reproduced old semantic gate | 1 | 0 | 1 |
| Expanded hard-negative gate | 0 | 0 | 0 |
| Astra initial direct | 0 | 1 | 1 |
| Astra paired direct | 0 | 0 | 0 |
| Astra initial hard classifier | 21 | 0 | 21 |
| Astra paired hard classifier | 16 | 0 | 16 |
| Dot fine-frequency direct (23,627 parameters) | 1 | 0 | 1 |

Fine-frequency ablation adds 32 trailing spectral bands and 32 temporal
innovations to the original causal features, reduces width so the model
is smaller, trains 1,000 updates with per-event normalized loss on
matched triplets, and retains the actual tactile renderer. Three new
deterministic tests validate causal feature/model output, quiet-event
weighting, and fail-closed paired comparison. Normal isolated 14/43,
quiet 27/28, matched suppression 14.29/8.37 dB, varied 18.57/13.15 dB
but only 9/43 physical clips. Hence finer detail alone is not a correction.
All evidence is retained in compressed JSON in
`evidence/semantic/mixed`. No raw audio/weights.

The reproduced old isolated baseline exactly matches the prior pooled
classification results, and its historical reference energy identities
match. The 172-case independent evaluator is an additional development
test, not production or physical-vibration qualification. Oracle 94.15%
does establish representation feasibility on these particular mixtures
and does not indicate that a learned model has solved semantic separation.

## Gain-shortcut diagnosis
Same physical clips fare much better at -20 dB than normal despite the
same underlying physical meaning; nuisance clips also pass at quiet levels.
This is consistent with a learned absolute gain shortcut in the training
triplets (quiet clean targets often paired with loud nuisance beds).
A dedicated final intervention matches isolated peak-level distributions
across all three roles, presents exact mix/physical/null triplets at two
shared randomized gains, and adds consistency loss to the semantic heads.
The intervention is intentionally distinct from another longer run on the
failed data/objective. It keeps the fine direct predictor and uses only
mixed audio at inference.
The gain-matched intervention completed 750 optimizer steps. On the same
matched normal/quiet isolated controls it retained 25/43 and 23/28,
respectively (9.20/6.20 dB speech/music normal attenuation; quiet
3.56/6.18 dB). This is an improvement from the fine candidate's 14/43
normal clips but a reduction from its 27/28 quiet clips and suppression.
The normal gain shortcut is partially reduced; it is not the sole cause.
Varied normal only 9/43. On the frozen simultaneous three-role panel it
retained **1/86 normal and 0/85 quiet**. In common-band quiet cases the
mean paired contrast amplitude was 36.66% of target, compared with 8.97%
for the fine candidate, but strict retained clips remained zero. Varied
quiet mean amplitude 348.77% reveals spurious background-dependent
contrast, not fidelity. Do not interpret energy or stronger vibration as
event recovery.

The final matched isolated suppression improves materially over the previous
model, but retention regresses beyond the agreed prototype tradeoff.
The independent mixed quiet score remains zero. The fail-closed training
gate validates exact checkpoint, clip IDs, reference cohort, and paired
panel identities. Both fine and gain candidates return
`credible_learnability: false`, `production_qualified: false`,
`production_started: false`. The gain script's resume guard verified the
completed checkpoint and did not restart training; no claim of a fully
qualified long-running cloud supervisor or actual interrupted resumption.
Raw learning curves, per-case results and private checkpoint identities
are preserved. No production training steps, quantization or deployment.

## Final decision and next engineering blocker
The authorized training campaign was conditional on credible improvement.
It is **not launched**: these results fail preliminary learnability, not
merely the final 90%/15 dB production targets. Bounded
optimization steps (6,700 corrective updates plus 1,500 baseline reproduction
updates) have tested different, motivated methodologies: negative weighting,
additional genuine data, multi-label source-conditioned level/rise prediction,
paired contrast supervision, fine-spectrum transient context, and gain
invariance. Running 48 hours of the same learning foundation would not be
justified by these measurements.

The confirmed bottleneck is inference from a same-side overlapping mixture,
not the clean-informed tactile boundary. The current small causal features and
source corpus do not consistently distinguish a quiet physical event from
speech/music at similar time-frequency coordinates. Additional context,
gain-independent source-specific supervision and much larger genuinely
independent recording families (especially actual gameplay effects and
dialogue/music mixes) are justified. A larger or longer model is not
justified solely by the failures. A future controlled learning experiment
could investigate a rights-reviewed pretrained audio-semantic teacher offline,
distill its evidence into the causal predictor, and compare against matched
non-neural/background-prediction controls. Audio alone can be fundamentally
ambiguous; no claim of inventing the missing physical effect or precise
position. No new external model or dataset purchased. Independent real
in-game observations and authorized source metadata may resolve otherwise
indistinguishable mixtures; physical motor qualification still requires the
owner's hardware. None of those limitations excuse calling these results
successful.

Cloud verified actual 9 logical CPUs, no CUDA, approximately 9.7 GiB RAM,
20 GiB scratch (13–15 GiB free during tests). Each bounded CPU experiment
used one thread, with measured ~7–8 GiB available system memory during later
checks. The 48-hour persistence and sufficient production data volume are
not established. Local D-drive 175/25 GB constraints remain. The available
cloud is suitable for these bounded experiments and could support further
shardwise CPU work if learnability is established; absence of GPU is not the
reason for this decision.

## Additional commands and evidence
```sh
python neural/final_mixture_eval.py freeze HELD --root COMBINED
python neural/final_mixture_eval.py score HELD --raw HELD/v2.raw --report HELD/v2.json
dotnet tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll semantic-render HELD/clean.ev HELD/observed.ev HELD/oracle.raw tests/NeuralLab/static.json
python neural/final_mixture_eval.py score HELD --raw HELD/oracle.raw --report HELD/oracle.json
python neural/final_mixture_eval.py semantic HELD --checkpoint PRIOR/semantic/isolated.pt
python neural/fine_mixed.py train COMBINED/manifest.jsonl FINE
python neural/fine_mixed.py infer HELD FINE
python neural/fine_mixed.py isolated BASE FINE
python neural/gain_mixed.py COMBINED/manifest.jsonl FINE GAIN
python neural/fine_mixed.py infer HELD GAIN --tag gain-direct
python neural/fine_mixed.py isolated BASE GAIN
python neural/final_training_gate.py GAIN/isolated.json neural/evidence/semantic/combined-render.json neural/evidence/semantic/combined-render-quiet.json HELD/gain-direct.json HELD/prior-semantic.json GAIN/checkpoint.pt GAIN/gate.json
python neural/gain_mixed.py COMBINED/manifest.jsonl FINE GAIN --resume
python -m unittest discover -s neural -p final_prototype_test.py -v
python -m unittest discover -s neural -p foundation_test.py -v
```
Tests: 10 semantic tests, 4 final-prototype tests, 8 foundation tests
all passed (the nonfinite-evidence test intentionally rejects its invalid
input). Release build produced zero warnings/errors. Causality checks,
same-case identity checks, actual production pre-bound tactile renderer
and strict paired reference evaluation executed; Windows native runtime,
actuator response, controller E/F/G hardware and locked production
test set not verified. No modifications to production playback/signing/UI.
