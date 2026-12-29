# Progressive acoustic interference diagnosis

Research only; no production model, student, release, or renderer changes. Existing `neural/SPEC.md` is unchanged. This experiment was frozen without model-conditioned selection from four previously captured stereo recordings of three eligible real games (Turbo, Shooter, and two Squeak sessions). It reuses actual recorded, sample-aligned source stems, not generated effects or reconstructed music. These recordings were exposed in earlier experiments: this is a controlled diagnostic **not** a new final holdout. Four physical windows are each repeated across seven conditions. Interference is added at 0 or −12 dB physical-to-nuisance RMS SNR, with identical physical amplitude and safety gain across each window's conditions. The nuisance-only paired controls run independently, never as model features. Evaluation uses the production NeuralLab observer/guard/renderer and the unchanged strict event scoring criteria, not a perceptual audio metric.

## Actual renderer results

Strict retention, out of four independent windows per condition:

| Interference | V2 | Bounded clean reference | MVSEP positive | MVSEP negative | MVSEP hybrid | Speech-specific subtraction |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Isolated | 4 | 4 | 4 | 4 | 4 | 3 |
| Dialogue 0 dB | 3 | 4 | 2 | 2 | 2 | 3 |
| Dialogue −12 dB | 1 | 4 | 0 | 0 | 0 | 1 |
| Music 0 dB | 2 | 3 | 1 | 1 | 1 | 2 |
| Music −12 dB | 1 | 4 | 0 | 0 | 0 | 1 |
| Both 0 dB | 2 | 4 | 1 | 1 | 1 | 2 |
| Both −12 dB | 1 | 4 | 0 | 0 | 0 | 1 |
| Total /28 | 14 | 27 | 8 | 8 | 8 | 13 |

At −12 dB music overlap, median both-grip physical paired contrast in the exact observer field is 49.3% of the clean field for the mixed observation, *4.7%* after MVSEP hybrid extraction, and 99.4% for the attainable clean field. Applying the observer bound to the MVSEP field changes that 4.7% negligibly. Dialogue-only quiet overlap similarly drops to 51.1% after MVSEP hybrid, versus 78.7% mixture field and 99.3% clean bound. Both quiet overlap yields 35.7%, versus 62.4% and 98.5%. Field norm is not a physical motor measurement and the paired contrast is not an independently recoverable inference input. This localizes the additional loss to acoustic extraction or representation before rendering; stronger output gain cannot recreate the missing source identity or timing.

The independent 48 kHz author-released DeepFilterNet 0.5.6 binary (https://github.com/Rikorose/DeepFilterNet/releases/tag/v0.5.6, Linux x86_64 musl SHA256 `70775e251eee44c0f2451a1e833326cf8bcbbe304d3e7cd12851e6fce72ef7da`) was a deliberate negative-control alternative, not an added product architecture. Subtract its delay-compensated speech estimate on the private haptic path; no tuning or clean references at inference. Native-stereo controls aligned at zero samples (speech cosine 0.967–0.9995); dialogue suppression 27.84/40.88 dB, both-source 24.22/19.98 dB, music suppression <1 dB. Physical strict retention is identical to V2 on dialogue-only, not an improvement. A 36-second repeated-background diagnostic inspired by [Rafii/Pardo REPET-SIM](https://ismir2012.ismir.net/event/papers/583_ISMIR_2012.pdf) achieved 0/8 music-only strict, 1/8 relaxed, 6.55 dB nuisance attenuation: repeated vehicle/mechanical activity cannot safely be presumed music. Reject this method. Neither method warrants integration or extra training.

## Previously unused source-family speech diagnostic

The official FSD50K evaluation partition was screened using the existing pinned metadata, individual CC0/CC BY eligibility and category exclusion of music/mixed speech. Excluded every previously observed FSD uploader and record ID before downloading. 64/64 individual recordings acquired, 63 accepted (31 physical / 32 speech), 56 uploader families with no overlap against 2,219 previously audited eligible sources; 646 seconds. One rejected by audit. Exact and fingerprint/sketch duplicate comparison was performed against the previous manifest; near-duplicate acoustic vectors were not available after the cloud restart. Unknown pretraining exposure prevents claiming independent foundation pretraining. The separate deterministic 24-pair dialogue-only panel uses matched sample bandwidth tiers and same-side overlap, 22 measurable, ten quiet. V2 7 strict, 2 quiet, 10 relaxed; bounded reference 18 strict, 9 quiet, 20 relaxed. The speech-specific subtraction failed to transfer: stereo input 4 strict, 1 quiet, 7 relaxed, 0.70 dB attenuation; treating the identical hard-pan inputs as one active mono channel (a diagnostic, not a qualification rerun) yielded 4 strict, 1 quiet, 8 relaxed, 0.70 dB. The previously successful speech removal on native stereo is not robust across source families. Do not train on these reserved recordings or select production settings from these results. Music and full-game final validation remain separately required.

Reproducible commands (from repository root; build NeuralLab first and set `HB_DOTNET`):

```bash
python neural/teacher_interference_diagnosis.py freeze PANEL TURBO_CAPTURE SHOOTER_CAPTURE SQUEAK_CAPTURE SQUEAK_HARD_CAPTURE --count 1
python neural/teacher_interference_diagnosis.py run PANEL CACHE DNR_WEIGHTS --threads 3
python neural/teacher_interference_diagnosis.py repetition PANEL REPEAT_RESULT TURBO_CAPTURE SHOOTER_CAPTURE SQUEAK_CAPTURE SQUEAK_HARD_CAPTURE
python neural/established_acquire.py PRIOR_CORPUS RESERVED_EVAL --fsd 32 --reserved-eval
python neural/teacher_source_conditioned.py panel RESERVED_EVAL DIALOGUE_PANEL --count 24 --split validation --seed 202612295 --nuisance-role dialogue --matched-bandwidth
# DeepFilterNet: convert each context row to PCM16 stereo WAV (000.wav etc.),
# invoke the pinned CLI with -D -o ENHANCED_DIR and the input WAV paths.
python neural/teacher_interference_diagnosis.py speech-residual PANEL ENHANCED_DIR RESULT DEEP_FILTER_BINARY
```

The compressed evidence in `neural/evidence/interference/` stores metrics, source IDs, hashes and case metadata; raw media, model weights and private captures are excluded from Git. Full original matches, captures and feature caches stay private. The purpose is to reject unsupported pathways before adding architecture, not to qualify a model. A fresh family/game final gate remains mandatory.

## Completed direct-latent training and blind-separation control

The existing direct latent head completed all 600 optimizer updates on the exact recovered 128-pair training cache. No cache was restarted; all recovered feature rows passed their recorded SHA-256, and the final selected 600-update checkpoint was evaluated through the unchanged renderer. Training strict went 0→46→46→48→50→51→51 at 0/100/200/300/400/500/600 updates, matching but not surpassing V2's 51/114. Dev strict 0→1→1→2→3→2→3/21 (V2 4/21) with zero strict quiet recall at every checkpoint. Final dev attenuation 11.82 dB, but final quiet median amplitude ratio 3.09 indicates poor nuisance discrimination (not better strength fidelity). The selected model then obtained 8/28 strict, 0/12 quiet, 11/28 relaxed and 7.74 dB attenuation on the four-window gameplay-role panel. On the new uploader-disjoint speech-only evaluation it obtained 7/22 strict, 2/10 quiet and 10/22 relaxed (exactly V2), with 0.028 dB aggregate attenuation. Reject all-role latent. Learning an output mask from the final decoder latent does not recover the missing physical information on these experiments.

A fundamentally different model was tested only for source availability, prior to any classification or training of an adapter: the official [FUSS dry universal separator](https://zenodo.org/records/3743844), 102,324,048-byte baseline model archive, SHA256 `49f49e9a9ce3bf78771418c342b031c770e0f0604cbf580eb474593af0589529` (publisher MD5 `aca2b32125659a420bd5c307e2505e43`), TF 2.18.1 CPU graph restore. Unlike cinematic role separation it estimates four unordered sources. For the same 28 cases, evaluate all 16 subsets of its outputs via the actual observer and choose, using clean knowledge, one fixed subset per grip/clip minimizing tactile-field error. Controls are deliberately zero for this optimistic diagnostic; the reported artificial suppression floor is **not** achieved by inference. This diagnostic choice is not a rigorous mathematical upper bound over arbitrary reconstruction; it tests whether a simple source-selection strategy can recover the physical effect. The model yielded only 8/28 strict, 0/12 quiet, 12/28 relaxed even with the idealized source selection. A resampling-only clean reference (48→16→48 kHz) retained 27/28 and 12/12 quiet. Thus low bandwidth alone does not explain the failure on these windows, although the model's 8 kHz analysis ceiling would violate final full-spectrum coverage. No classifier, student or deployment adapter was trained for FUSS. This rejects another existing foundation without adding production complexity.

```bash
python neural/teacher_mvsep_latent.py fit TRAIN TRAIN_CACHE DEV DEV_CACHE OUTPUT --steps 600 --threads 4 --rise-policy observed-rise-legacy
python neural/teacher_mvsep_latent.py evaluate PANEL PANEL_CACHE OUTPUT/best.pt PANEL_SCORE --threads 3
# Isolated research environment: tensorflow-cpu==2.18.1, numpy, scipy.
python neural/teacher_blind_source_bound.py infer PANEL OFFICIAL_FUSS_DRY_EXTRACTED_MODEL BLIND_CACHE --threads 3
# Main Torch environment, same NeuralLab renderer as above:
python neural/teacher_blind_source_bound.py score PANEL BLIND_CACHE
```

## Progressive training correction: harder dialogue mixtures

A second direct-latent run used the identical architecture, optimizer budget (600 updates), frozen foundation and original cached pairs, but only isolated and dialogue-only training difficulties (0 and 1), without training on music mixtures. Selected the fixed final checkpoint *before* inspecting its reserved speech score, rather than selecting on evaluation. It scored 7/22 strict, 2/10 quiet, 10/22 relaxed, 0.004 dB attenuation: no improvement over V2. This isolates a real coverage discrepancy. Original 26 dialogue-only training pairs had physical-to-dialogue SNR median **+4.78 dB**, range −10.65 to +23.42 dB; the reserved speech panel median **−10.28 dB**, range −16.48 to −4.08 dB. The original curriculum's easier dialogue examples do not cover the user's quiet-effect target. This is a concrete mismatch, not proof that SNR alone explains every failure.

A targeted training-data correction retains the 52 original isolated/dialogue pairs and reuses their 104 verified byte-identical cached latent rows. It cross-matches the exact previous training-only speech controls to independent physical windows (same side and source bandwidth tier), adding 52 stronger speech mixtures at −4 and −12 dB. Exact physical center samples are retained, while context is reconstructed from the prior paired PCM difference (1-count quantization uncertainty). New 104-pair panel, same renderer, architecture and training budget; no prior heldout FSD source used for training. The new reserved FSD evaluation partition is disjoint by uploader from both earlier manifests: 64 downloaded, 62 accepted (31 physical, 31 speech), 55 additional uploader families, 415.86s. The 24-pair panel has 19 measurable effects and eight quiet. The actual new training SNRs agree with requested levels to less than 0.001 dB.

| Identical new untouched-family speech evaluation | Strict /19 | Quiet /8 | Relaxed /19 | Suppression |
| --- | ---: | ---: | ---: | ---: |
| V2 | 10 | 4 | 13 | 0 dB |
| Bounded clean reference | 17 | 7 | 19 | exact clean control |
| Prior role-only fixed final checkpoint | 9 | 3 | 12 | 1.96 dB |
| Strong-overlap corrected fixed final checkpoint | 6 | 1 | 11 | 2.36 dB |

Both candidates used identical optimizer settings and 600 updates; training source coverage was the intended change. On the strengthened training panel V2 retains 60/97 strict, bounded reference 93/97, corrected head 58/97 strict, with 15.68 dB nuisance reduction. At −12 dB the corrected head retains just 6/25 versus 5/25 V2 and 23/25 oracle. On the repeated gameplay diagnostic it retains 7/28 overall (0/12 quiet), dialogue-only 1/8 vs V2 4/8, and 5.29 dB aggregate suppression. Thus the documented coverage mismatch was real, but correcting it did **not** resolve learnability/generalization. Do not select another checkpoint on the reserved test. Do not train a student or start production training. A higher-capacity teacher with genuine acoustic separation ability and transfer remains necessary, not simply more output layers or another threshold.

```bash
python neural/teacher_mvsep_latent.py fit TRAIN TRAIN_CACHE DEV DEV_CACHE SPEECH_ONLY --steps 600 --threads 5 --train-difficulty 0 1 --rise-policy observed-rise-legacy
python neural/teacher_interference_diagnosis.py strengthen-dialogue TRAIN TRAIN_CACHE REMIX REMIX_CACHE
python neural/teacher_mvsep_latent.py cache REMIX DNR_WEIGHTS REMIX_CACHE --threads 5 --batch 4
python neural/teacher_mvsep_latent.py fit REMIX REMIX_CACHE DEV DEV_CACHE REMIX_HEAD --steps 600 --threads 5 --rise-policy observed-rise-legacy
python neural/teacher_mvsep_latent.py evaluate FRESH FRESH_CACHE REMIX_HEAD/step-0600.pt SCORE --threads 4
```

Final cloud regression: `python -m unittest discover -s neural -p '*test*.py' -q` with .NET 10.0.405, CPU Torch 2.7.1, ONNX Runtime and psutil installed: 102 tests run, zero failures/errors, one skipped. Earlier missing-tool/dependency failures were resolved; the unchanged NeuralLab compiled successfully. Scope is model research; none of these tests establishes Windows execution or physical tactile fidelity. No change to `neural/SPEC.md` (SHA256 `045a098a6703ef8276cbcfde3686b3d9daf0b05986a565b441978afb56d4b023`).
