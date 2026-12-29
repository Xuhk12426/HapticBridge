# Independent second-pass audit — 2026-12-29

Baseline `cc29fcaa55f2f7f62bc78db9545a9d2103ccf9c6`; original SPEC unchanged.
**No teacher passed, no student training or production campaign authorized.**
This review distinguishes corrections to validity/safety from measurable acoustic
improvement. Passing the tests below does not establish a working separator.

## Reproduction and falsification

* Recovered the original 48-clip held-out dialogue latent cache and 600-step
  checkpoint from the saved local checkpoint archive. All 48 row hashes and the
  complete NPY hash matched. Independently reran prediction and the actual
  production C# observer/render path through NeuralLab. The scored case digest,
  rendered output SHA-256 and all per-case strict scores matched the previously
  archived result exactly: 7/22 strict, 2/10 quiet, 0.0279 dB nuisance attenuation.
  This is not a new unseen set and not a credible suppression strategy.
* Recomputed 7,680 × 42 production input features for the exact signed PCM panel
  with Python, continuously through the C# filter bank. Max absolute discrepancy
  1.86e-9, p99 zero; energy discrepancy 2.33e-10. This rules out a large input
  feature normalization discrepancy for legacy ABI 1 on that panel, not the
  adequacy of that representation or the multibranch latent encoder.
* Tested a different, falsifiable hypothesis: the official DeepFilterNet
  0.5.6 [stage-selection code](https://github.com/Rikorose/DeepFilterNet/blob/v0.5.6/libDF/src/tract.rs#L643)
  hard-zeros estimated gains below the minimum local SNR.
  On the exact saved dialogue-only FSD panel, default -15 dB vs predeclared
  -100 dB gave **identical residual and rendered PCM SHA-256**; 10,151 traced
  frames in each arm, minimum reported -15 dB, 4/22 retained, 1/10 quiet in both.
  It is not a useful correction for this panel; do not repeat it as a training
  strategy. Rounded trace values alone cannot prove precise threshold behavior,
  but byte-identical outputs directly disprove a meaningful difference here.
* Previous stage tracing remains relevant: source estimator can fail on
  nuisance alone and can contaminate its estimate with physical effects.
  Resampling/alignment controls were not sufficient to explain these losses.
  Paired controls and clean sources are diagnostic only and are never supplied
  to the model at realistic inference.

## Confirmed deficiencies and corrections

1. **Production safety:** the legacy gain-mask campaign previously selected
   the best model even when all its acoustic quality gates failed, checking
   only timing-like errors before a 36-hour fit. The legacy campaign and its
   production entry point now fail closed before expensive work. Smoke/
   research runs remain available. Replacement requires a genuinely successful
   mixed-source teacher and causal student, not flipping an arbitrary flag.
2. **Source-role mismatch:** curated manifests use physical/dialogue/music,
   whereas legacy sampler/preflight used effect/environment; the semantic
   reader silently threw away older effect/environment items. Canonicalized
   roles in readers without altering frozen source manifests or guessing
   environmental provenance. The preflight still requires explicitly labeled
   environment data. Audit and training readers reject nonboolean eligibility,
   invalid confidence, absent license and unknown partitions where applicable;
   private records also go through bound-rights verification. Semantic readers now check locked-test source group/hash/fingerprint against train/validation from metadata alone without decoding or hashing test assets. FSD acquisition
   preserves official labels in future records. No expansion of music rights.
3. **Scoring validity:** a case digest alone did not ensure matching per-case
   metadata/ordering/energies; inconsistent claimed strict flags, nonfinite
   metrics or improved relaxed scores masking strict deterioration could pass.
   The exploratory comparison validates row identity, metrics and recomputes
   strict flags, requires increased strict total AND quiet retention, and
   compares directional accuracy when both results provide it. Historical
   metrics remain distinct; no production threshold changed.
4. **Directional blind spot:** the archived strict paired score considered
   only intended grip. New reports separately measure resolvable clean-active
   frame direction (5% dominance criterion; muted/tied predictions fail) and
   off-grip relative error. They retain the original strict metric for
   comparable results. This is paired nonlinear contrast, not proof of
   true source separation or perceived location. Full 95% deployment
   direction target is still unqualified.
5. **Fixture overflow:** paired fixture int16 addition could wrap if both
   components overlap and sum out of range. Checked int32 addition rejects
   clipping rather than silently changing input or acceptance. Existing
   hard-panned test is unchanged; not a demonstrated explanation of recent
   teacher failures.
6. **Dataset risk:** source metadata shows 1,068 train dialogue recordings
   (0 native stereo, 727 at or below 8 kHz), 950 physical (145 stereo,
   162 at or below 8 kHz) and 69 music (69 stereo, 7 families).
   Validation used only 5 dialogue, 3 physical, 5 music families. This supports
   confound risk, not a causal proof or proof of genuine game diversity.
   Matching bandwidth controls remove one shortcut but not domain, recording
   duration, content or pretraining exposure. The historical manifest union
   contains 4,918 snapshot rows, 2,516 unique digest values, 596 group values;
   historical partition changes must not be interpreted as leakage inside one
   manifest. Each training/evaluation identity needs its own independent audit.
   Existing approximate fingerprint uses first ten seconds and cannot guarantee
   detection of edited fragments, remastered versions or cross-provider source
   families. Original acquisition licenses are manifest-reviewed, not an
   independent legal opinion or blanket license to distribute model weights.
7. **Learning and architecture:** reviewed frozen latent pooling, bounded
   level/rise field, training-only normalization, active/inactive losses and
   validation selection. Same-bin clean amplitudes can exceed the mixed
   observer due to phase cancellation; bounded oracle measures achievable
   information under the evidence guard rather than promising exact recovery.
   Existing noncausal teacher embeddings include lookahead; they cannot be
   deployed unchanged. Legacy gain mask is not the new direct tactile ABI.
   Training-only paired controls are not privileged at inference; the model
   must recover latent physical activity from the mixture itself. Evidence
   still supports an acoustic generalization bottleneck but does not uniquely
   identify whether source recognition, hidden time geometry, supervision,
   distribution shift or ambiguity dominates.

## Scope and independent acceptance status

All 39 named sections of SPEC are mapped below. Section coverage is not
verification of every requirement; the accompanying machine-readable index
lists the clause text and line ranges conservatively as reviewed/open unless
specific evidence is identified. A failed quality gate is not an environment
blocker. The final 90% retention/quiet, 15 dB suppression, 10 dB resolvable
mixture suppression, 95% direction, ≤5 ms transient, ≤10% intensity distortion,
2 ms inference P99, <5 ms block P99, zero listening changes/nonfinite/silence
and native regression criteria remain unchanged.

| SPEC | Source and evidence | Status and remaining acceptance |
|---|---|---|
| 1 | TRACKER, LOCAL, RUNTIME, this review | Partial; no production strategy/model |
| 2 | TactileEvidence.cs, semantic-render, foundation | Digital representation scoped; actual tactile fidelity open |
| 3 | root-cause, interference, grip evidence | Failed mixed event/suppression; native hardware open |
| 4 | Core/Spatial, NeuralLab, RUNTIME, docs/2.7.0_FULL_SPECTRUM_VALIDATION.md | Source traced; native WASAPI/provider hardware deferred |
| 5 | RUNTIME, Core Neural route, Qwen profiler docs | Distinct code paths; actual integrated gameplay/model lifecycle open |
| 6 | SOURCE_CONDITIONED, TEACHER, AUDIOSEP, ROOT_CAUSE_AUDIT | Multiple measured comparisons, no verified viable separator |
| 7 | models.py, semantic_train, teacher_mvsep_latent, teacher_source_adapter | Candidates implemented; all learned gates failed |
| 8 | foundation, TactileEvidence.cs, direct latent | Clean direct-path feasibility scoped; learned inference unresolved |
| 9 | SPATIAL_DIALOGUE, ECHO_DIALOGUE, pan, root-cause | Lateral cues only; mono/same-side ambiguity, no invented 3D |
| 10 | DATA, data.py, established_acquire, fma_cc0_acquire | Bounded eligible subsets; DnR/full breadth and actual gameplay incomplete |
| 11 | data_steam.py, data_test | Portable permission inventory tests; real Steam data deferred |
| 12 | corpus-summary, data-review | Class/domain/language imbalance and limited genuine games remain |
| 13 | data.py, semantic_train.py, mix.py, new tests | Metadata, duplicate/silence/clip checks; labels and near-duplicates not exhaustive |
| 14 | reserve_eval, corpus, fixture_integrity | Family partition checks; upstream teacher training exposure unknown |
| 15 | local_guard, local_test | Storage limits tested arithmetically; full Windows campaign unverified |
| 16 | mix, teacher_source_conditioned, fixture_integrity | Reproducible mixtures; genuine stereo, movement, dense gameplay remain limited |
| 17 | train, balanced_loss, teacher_basic_fit, exact latent replay | Controlled memorization possible; unseen generalization failed |
| 18 | local_preflight, LOCAL | Spec hardware known; real RTX 2080 qualification deferred |
| 19 | local_guard, local supervisor | Practical guard tests; actual thermals/power/CPU/VRAM deferred |
| 20 | local_preflight, fixture-validation, test_pipeline | Legacy preflight only; new deployment ABI absent |
| 21 | production_readiness, train, evaluate | Fail-closed; campaign intentionally not launched |
| 22 | local_guard, LOCAL | Budget scaffolding; 48-hour production run prohibited pending gate |
| 23 | train.restore, local_test, test_pipeline, saved replay | Legacy torn checkpoints tested; new teacher resume automation incomplete |
| 24 | local.py, local.ps1, LOCAL | Local supervisor scaffold; full adaptive production operation unverified |
| 25 | DOT, TRACKER, this review | Human/agent checkpoint workflow; no additional Astra allowance used |
| 26 | models.py, runtime evidence | Legacy ONNX variants only; direct causal student export unimplemented |
| 27 | evaluate.quality_gates, final_mixture_eval, this review | Targets preserved; quality failed; physical and runtime acceptance open |
| 28 | NeuralLab, replay, source-conditioned, root-cause | Actual renderer comparisons; nonlinear contrast limitation; no complete unseen-game suite |
| 29 | HapticBridge.Neural, Core/Spatial, NeuralLab, RUNTIME | Legacy deterministic fallback exists; direct learned runtime not qualified |
| 30 | RUNTIME, portable/mobile/provider logs | Existing functionality retained; platform/hardware regression not requalified |
| 31 | docs/2.7.0 frontend evidence, RUNTIME | Existing UI/host status; no released neural controls or production model |
| 32 | DATA, source-conditioned, second-pass evidence | Cloud artifacts and tests available; not complete production prep |
| 33 | local_guard, LOCAL, saved checkpoint restore | Exact checkpoint restored; full data transfer/academic licensing not qualified |
| 34 | root-cause, second-pass, tests | Independent falsification and defect fixes; acoustic strategy not proven |
| 35 | DOT_INDEPENDENT_REVIEW, SECOND_PASS_AUDIT | Independent cloud checks; native acceptance open |
| 36 | LOCAL, production_readiness | Old local command must not start obsolete campaign; new handoff pending |
| 37 | runtime-evidence, local.py | Reproducible research; no qualified candidate package |
| 38 | this matrix, regression suite, evidence hashes | Audit identifies unresolved items; not completion certification |
| 39 | SPEC and this conclusion | Not met; no production readiness |

## Focused escalation after reset

Do not request another general architecture survey or repeat naive speech
subtraction, gain-only masks, previously tested curricula, or -100 dB
DeepFilterNet threshold. Independently reconcile the mixture→pretrained
hidden-feature timing geometry (centered pads, convolution stride, frequency
bins, temporal pooling) with the exact 5-ms observer. Test whether physical
signal remains in hidden activations by a paired perturbation diagnostic using
fixed clean references only for analysis. If feature information exists,
design a targeted trainable extraction objective and compare against a matched
direct acoustic-feature control under identical family-disjoint training.
If it does not, correct the feature path rather than increasing head size.
Use exact saved 48-clip FSD panel only for reproduction, not model selection;
reserve new independent groups before choosing a candidate. The new score must
improve strict recovery and quiet recovery and suppress nuisance by >=6 dB
for the exploratory gate (production targets unchanged), with actual renderer
direction and off-grip metrics, no privileged inference, no full run.
Reproduction: `teacher_mvsep_latent.py evaluate PANEL CACHE CHECKPOINT OUT
--threads 3`; `teacher_df_stage_audit.py PANEL OUT BINARY`; exact hashes and
results in `evidence/second-pass`. The same-side source-identification problem
is fundamentally underdetermined in some mixtures; distinguish that from
correctable feature/supervision failures.

## Fresh reserved dialogue check

Reserved FSD official evaluation metadata against the union of all available
prior manifest snapshots (SHA in fresh acquisition report). 52 eligible
candidate downloads, 50 accepted after duplicate/quality checks, 46 physical
and 4 dialogue; previously used uploader families left only four eligible
dialogue recordings in this partition. This is a deliberately small second
falsification panel, **not a statistically representative final evaluation**.
No training/selection used it. Matching bandwidth tier and different families
per role, seed 202612297, exactly four same-side mixtures, two quiet.
Unfiltered V2: 0/4 strict, 0/2 quiet, clean-bounded reference 3/4 and 2/2;
quiet V2 paired relative amplitude median 0.00549. Full rerender matched all
four saved files and the independent strict scorer, closure within one PCM
count. -15 vs -100 dB DeepFilterNet again identical input-to-render paths:
0/4 and 0/2 in both arms, 1,828 traced frames with no reported value below
-15. No acoustic improvement claimed. The one bounded reference miss retained
76.63% amplitude and passed timing, shape and off-event criteria; clean input
alone is the reference, the evidence bound may suppress partially cancelled
bins. Added a diagnostic-only semantic-redistribute replay mode using the already existing per-grip total broad/fine energy guard, with the same 160-hop clip reset as semantic-render (the previous tactile-redistribute command resets every 100 hops, an unfair comparison for this panel). On the fresh panel the clean-informed alternative retained **4/4 versus 3/4**, quiet 2/2 unchanged, direction 27/27 resolvable frames; the failed case amplitude improved **76.63% to 95.24%** without increasing aggregate bank energy above measured mixture energy. This isolates a separate per-band bound limitation on this case. The alternative uses privileged clean estimates only as a diagnostic; no model recovery or production safety qualification is established, and the default guard is unchanged. No gain boost or acoustic-training improvement claimed. Further changes must preserve safety and be evaluated before deployment.
Fresh source metadata and hashed metrics only, no audio or model weights in Git.

## Reproduction commands and tests

From repo root on Linux using SDK 10.0.405, CPU PyTorch 2.7.1, NumPy, SciPy,
SoundFile, ONNX Runtime, Demucs and the pinned DeepFilterNet binary:

```sh
dotnet build tests/NeuralLab -m:1 -c Release
python neural/teacher_df_stage_audit.py SAVED_FSD_PANEL OUT /path/to/deep-filter-0.5.6
python neural/teacher_mvsep_latent.py evaluate SAVED_FSD_PANEL CACHE STEP_0600_PT REPLAY --threads 3
dotnet tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll features SAVED_FSD_PANEL/mixed.pcm TRACE.f32
python neural/established_acquire.py PRIOR_MANIFEST_DIR RESERVED --reserved-eval --fsd 48
python neural/teacher_source_conditioned.py panel RESERVED FRESH --count 4 --split validation --seed 202612297 --matched-bandwidth --unique-families --nuisance-role dialogue
python neural/teacher_df_stage_audit.py FRESH ALT_OUT /path/to/deep-filter-0.5.6
python neural/root_cause_audit.py FRESH ROOT_OUT
dotnet tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll semantic-redistribute FRESH/clean.ev FRESH/observed.ev FRESH/redistribute.raw tests/NeuralLab/static.json
(cd neural && python -m unittest discover -p '*test*.py')
```

Full Python neural suite: 119 tests, 118 passing, one skip (local/hardware
environment). A deliberately invalid evidence case printed a C# exception as
expected; the overall suite exited 0. Original SPEC SHA-256
`045a098a6703ef8276cbcfde3686b3d9daf0b05986a565b441978afb56d4b023`.
Final NeuralLab build with previously restored dependencies (--no-restore): 0 errors, 0 warnings. Initial restore failed due to restricted NuGet migration write path; retry with existing dependencies passed. No production start, no new Astra call, no local laptop execution.
