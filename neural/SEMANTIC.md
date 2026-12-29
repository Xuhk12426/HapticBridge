# Neural semantic foundation: isolated recognition qualification

**Status: FAILED isolated acceptance; no overlap curriculum, production training, qualified model, release, or change to live playback.** This is a corrective engineering checkpoint preserving SPEC.md and the owner's exact intent in SEMANTIC_REQUEST.md. Baseline: 6c6b30867b68766245bb1d0ce5fd7b38fa204c39. Full original requirements, 90% useful effect/quiet event retention, 15 dB dialogue and music suppression, 5 ms transient limit, hardware/compute/storage restrictions and all native, E/F/G and calibration paths remain unchanged.

## What is established

Earlier FOUNDATION.md isolates the old mask representation's failure even with clean information (23/29), and demonstrates direct tactile evidence feasibility (29/29, 24/24 strict effect clips, up to 99.97% paired contrast amplitude). The learned 7/29 same-side result and 0/24 strict clip result did not establish semantic learning. This checkpoint holds the representation constant, and tests a necessary **separate** semantic inference task before mixed-source learning.

A causal 25 ms spectral window, 5 ms hop, 40 relative log-band energy features, three level/rise features and five depthwise residual temporal layers with per-hop normalization infer independent physical, dialogue and music probabilities. The 25,091 trainable parameters and ~310 ms past convolutional receptive field avoid size escalation. The three independent sigmoid heads can represent simultaneous roles in a future curriculum; **no mixtures were trained here**. Balanced frame supervision and an active-frame-pooled clip auxiliary loss were used. Clip metrics use isolated oracle activity for pooling, exclusively as diagnostics. Per-frame precision/recall and onset/duration, separately assessed without oracle masking, are necessary qualification. The 16 kHz semantic analysis is a controlled recognition experiment, not full-spectrum classification; the original 48 kHz V2 tactile renderer remains intact.

The initial hypothesis of insufficient optimizer steps alone is falsified by 1,500 genuine updates (not the old 160): familiar-source recall reached 100%, 99.1%, 100%; unseen source recall was 75.6%, 99.5%, 14.3%. The intermediate step-300 music recall fell to 10.7% despite much lower loss and 87.5% familiar music recall. Overfitting and corpus/family shortcut learning are confirmed contributors; this does not prove all remaining neural failure causes. Native format/estimated bandwidth/duration-only logistic-like nuisance classification attained 86%, 100%, 100% role recall on the initial held-out panel. Resampling, shared randomized cutoff, PCM quantization, RMS and duration matching reduced that diagnostic to 46%, 41%, 36%; it did not eliminate all origin/genre confounds.

## Rights-audited development corpus

The pinned individual selections are sources.json (133 first sources) and expanded-sources.json (19 additions) in evidence/semantic. Archive selection is explicit in semantic_acquire.py. Each individual byte blob/hash is checked on receipt, source/family/license/credit and source hash persisted, duplicate/clipping records quarantined, no raw audio or checkpoints distributed. No externally fetched protected music. Music selections are explicit original CC0 works or public-domain compositions **and recordings**; inaccessible LOC and Wikimedia media were excluded, their metadata-only attempts logged. Artist/track rights statements, not a generic license on game code, govern each selection. Use for local development/evaluation; model redistribution clearance remains separate. No paid corpus.

| role | first train / validation | expanded train / validation | expanded unique source minutes |
|---|---:|---:|---:|
| physical | 193 / 43 | 193 / 43 | 6.05 |
| dialogue | 264 / 24 | 264 / 36 | 35.55 |
| music | 15 / 7 | 22 / 7 | 56.37 |
| total | 472 / 74 | 479 / 86 | 97.97 |

First 546 usable recordings; expanded 565, plus 13 quarantined (11 overload, 2 possible acoustic duplicate). No locked test corpus accessed. Training: Freedoom, Oculus/Meta, rubberduck effect packs; LibriSpeech dev-clean groups (speaker/project/book disjoint); Efface's public-domain original game music, three eligible supplementary code-synth Hyak tracks, new original Insraq game track, three Holizna and three Komiku individually CC0/non-AI tracks from author-uploaded FMA pages, with pinned mirror file identities. Validation: SuperTux, Minetest, disjoint LibriSpeech, Flare's real recorded NPC dialogue (Holly Daniel and Brandon Morris; exact per-file attribution in official credits), Kounine commissioned original and Juhani Junkala original CC0 music. Source-selection evidence references exact revisions and per-track license publications. The validation music consists of two independent composer families; only seven recordings. Hyak is supplementary; archive duplicate/overload filters removed three. Game dialogue is only 12 short independent NPC lines, not a comprehensive multilingual emotional game dialogue corpus. Physical labels are screened based on original asset names/metadata, not comprehensive human-perceptual annotation. The corpus is much more varied than the previous two-class pilot but **not enough to be a production dataset**, especially its six minutes of physical audio. No acquisition of commercial proprietary game files; "free to play" does not mean permitted training use. No copyrighted recordings fetched or embedded.

Normalized manifests are gzip-compressed evidence; unpacked SHA-256 first 9256e5a54b3a18f57fc5a65e08722b28ab43bfe6802c7c57d748eefa863e9509, expanded f11e215aaa7c2a291814af7a4c75d26fbfb01446863a5645167bfd67d49ca077. Raw manifest hash is path-dependent, preserved in metrics. Compare file hashes, partition/group, source labels and sizes after regeneration instead of requiring an identical absolute root.

## Bounded experiments

Three runs, same architecture and 1,500 CPU updates, seed 1907, one thread. The original sampler reused seven cropped examples per source. Expansion used 48 fragments per music recording and 12 per other, uniformly selected usable fragments instead of maximizing energy from 12 candidates (which favored repetitive loud motifs), with a 20% weak-level training panel. Expanded original-validation physical/music identities match the first experiment. The new Flare dialogue is separate, so aggregate dialogue recall is not directly identical in cohort. Third variant matches six of eight draws per class by common bandwidth, activity-duration and RMS strata (184 bins, 5,377 training examples in common support); remaining draws retain rare source variation. This targets residual duration/level confounding: the expanded nuisance probe still recognized music 82.1% from cutoff, duration, RMS alone. Strata matching did not establish elimination of confounds, nor was it selected as superior.

| isolated classifier | train probe physical / dialogue / music | unseen physical / dialogue / music | physical frame recall / precision | physical onset within 5 ms | final loss |
|---|---|---|---|---|---|
| first | 100 / 99.1 / 100% | 75.6 / 99.5 / 14.3% | 84.9 / 72.0% | 96.2% | .0773 |
| expanded diverse crops | 100 / 92.5 / 95.0% | 68.9 / 93.1 / 41.1% | 82.2 / 67.5% | 96.5% | .2097 |
| expanded nuisance-balanced | 80.6 / 90.8 / 98.3% | 72.4 / 88.2 / 57.1% | 79.4 / 69.3% | 96.2% | .2017 |

Frame-only independent assessment (no clean activity masking): music precision 25.1%, 17.8%, 17.0% respectively despite improved recall, demonstrating that clip-level music recognition is NOT useful semantic separation yet. Dialogue frame precision 48.9%, 56.4%, 64.6%. Expanded Flare held-out clip recall 87.5% male and 89.1% female; no claim of game-dialogue qualification. Median physical predicted/true active duration 1.02, 1.00, 1.00; duration alone hides false positives. Full learning curves, matched/varied panels, confusion matrices, per-family scores, independent all-role onset/duration/precision/recall are saved as JSON in evidence/semantic.

## Actual production Router output, not only classification

NeuralLab consumes 160-hop independent 800 ms controlled-bandwidth isolated clips via the existing V2 ObserveTactile / RenderTactile APIs; no PCM reconstruction, no path to player listening audio. Semantic probability modulates directly observed per-grip band RMS and rises; hard threshold versus continuous soft gating, with TactileEvidence.Bound and existing static routing/safety ceiling. This is a diagnostic control, **not a trained mixed-source tactile reconstruction model**. It cannot create direction in the centered recordings. Actual signed stereo PCM envelope is compared with clean unfiltered V2; clip retention requires 90–110% envelope RMS ratio, cosine shape >=.8, and first actual V2 attack crossing within ±5 ms. Quiet repeats scale original input by 0.1 (−20 dB); 15 of 43 effects fall below the reference measurability floor, leaving 28 for quiet-isolated evaluation. These are not the same-side mixed 29-event held-out fixture, and no comparable new overlap score is asserted. Raw report rows include excluded denominators, individual waveform-envelope measures, source/input/weight hashes and suppression. Comparisons use identical strength/profile on each cohort.

| diagnostic | normal physical retained / mean amplitude | quiet physical retained / mean amplitude | normal dialogue / music attenuation dB |
|---|---|---|---|
| clean unfiltered V2 (reference) | 43/43 / 100% | 28/28 / 100% | 0 / 0 |
| first hard | 38/43 / 94.9% | 15/28 / 71.0% | 4.80 / 1.87 |
| expanded hard | 38/43 / 94.3% | 23/28 / 93.2% | 4.86 / 2.21 |
| balanced hard | 36/43 / 91.8% | 12/28 / 64.5% | 4.84 / 2.71 |
| first soft | 27/43 / 86.7% | 7/28 / 48.5% | 6.13 / 2.50 |
| expanded soft | 19/43 / 80.9% | 7/28 / 64.7% | 7.16 / 3.37 |
| balanced soft | 7/43 / 71.5% | 3/28 / 43.0% | 7.28 / 4.30 |

The targeted data/crop correction improves quiet-isolated retention by eight clips (53.6% → 82.1%) while retaining the same 38/43 normal effects. The nuisance-balanced experiment improves clip-level music recognition versus initial by 42.9 percentage points, but regresses quiet response and music frame precision. Soft suppression sacrifices too many cues; no candidate reaches the 15 dB normal noise targets or 90% event retention. Reject all, including expanded hard. The old 7/29 same-side learned baseline cannot directly be compared with these isolated cases; same-side and same-frequency mixed-source verification remains **not performed** because the owner explicitly requires isolated qualification first.

## Reproduction and integrity

Python 3.12, NumPy 2.3.5, PyTorch 2.7.1 CPU, SciPy, soundfile 0.14, .NET 10.0.405. The initial and expanded source lists are final authoritative selections; unavailable records are not downloaded. Use separate managed scratch roots to keep checkpoints separate, retain >=25 GB free on local training machine, existing Guard and SPEC ceilings. No production flag.

```sh
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
dotnet build tests/NeuralLab -m:1 -c Release
python neural/foundation_test.py
python neural/semantic_test.py
D=/path/to/isolated-first
python neural/semantic_acquire.py "$D"
python neural/semantic_train.py "$D" --steps 1500
python neural/semantic_render.py "$D"
python neural/semantic_render.py "$D" --quiet
python neural/semantic_train.py "$D" --assess "$D/semantic/isolated.pt" --assessment-output "$D/semantic/assessment.json"
E=/path/to/isolated-expanded
python neural/semantic_acquire.py "$E" --expanded
python neural/semantic_train.py "$E" --steps 1500 --diverse-crops
python neural/semantic_render.py "$E"
python neural/semantic_render.py "$E" --quiet
python neural/semantic_train.py "$E" --assess "$E/semantic/isolated.pt" --assessment-output "$E/semantic/assessment.json"
# Retain the prior report/checkpoint before overwriting the private run output.
mkdir -p "$E/expanded-checkpoint"
cp "$E"/semantic/{isolated.json,isolated.pt,render.json,render-quiet.json,assessment.json} "$E/expanded-checkpoint/"
python neural/semantic_train.py "$E" --steps 1500 --diverse-crops --balance-nuisance
python neural/semantic_render.py "$E"
python neural/semantic_render.py "$E" --quiet
python neural/semantic_train.py "$E" --assess "$E/semantic/isolated.pt" --assessment-output "$E/semantic/assessment.json"
```

Initial run executed before frame-role strengthening; independent frozen checkpoints were re-scored with new validation-only assessment afterward. All three old and new gates failed, so the strengthening does not change any acceptance result. Future training now requires frame precision/recall for all three roles as well as existing clip and physical-onset gates. No checkpoint can enable live inference. Verification: NeuralLab targeted build 0 warnings/0 errors; 8 foundation tests (including expected invalid input rejection), 9 semantic invariants, all passed. Three initial bounded experiments and six initial actual-renderer evaluations completed; additional feature experiments below. No Windows, GPU, Android, physical actuators, actual real-game haptic behavior or live ONNX deployment verified.

## Acceptance and next action

| owner requirement | actual disposition |
|---|---|
| Preserve 6c6b308 and SPEC, E/F/G native/calibration/Qwen/limits | implementation preserved; no live-provider changes; focused direct-boundary regressions pass. |
| Rights-reviewed diverse corpus, eligible game assets | expanded 565, actual game effects and Flare dialogue, genuine CC0 music; source identities/rights recorded. Still limited breadth, especially true game dialogue, sustained effects, music creators and annotation. |
| Remove shortcuts | native format shortcut reduced with common preprocessing; duration/level residual measured. Matching intervention helps music clip scores but worsens physical performance. Not eliminated. |
| Isolated recognition, onset/duration/intensity | actual training and independent held-out/frame/renderer assessments executed; acceptance **failed**. |
| Multi-label simultaneous learning, quiet same-frequency/same-side | independent role heads implemented; mixed curriculum **blocked by requested isolated gate**. Do not interpret success on clean oracle as learned results. |
| Investigate architecture and sufficient optimization | confirmed overfitting and residual nuisance confounding with three revisions at 1500 steps, identical model size. Scoped Astra High feature ablation completed and independently rendered; normal retention improved, isolated gate still failed (see subsequent section). |
| Connect semantics to controller signal, no listening changes | actual pre-routing evidence diagnostic wired to real Router; all candidates rejected; full learned source-conditioned tactile reconstruction and deployment unqualified. |
| Production training readiness | NO. Preserve deterministic original V2/native path, no full campaign; no public release, signing key, stable branch, or production updater change. |

Next work should be evidence-led: add independent diverse real speech, percussive and non-percussive natural/game music and physical effect families, strengthen common-source or within-origin multi-role data and semantic ground truth; independently evaluate a suitable compact causal representation (rather than raising size blindly). Do not optimize the new design to this tiny exposed validation set or call it a locked test. A larger, new disjoint external development/acceptance cohort must be frozen before further model selection. Train simultaneous role and tactile conditioned heads only after independent isolated role precision/recall and actual isolated retention/suppression qualify; preserve clean-informed direct evidence, actual renderer and original SPEC targets. The current evidence does not justify the 48-hour campaign.

## Astra High feature-only escalation, independently rendered

Native subagent launch was rejected by the backend; the existing authorized neural-haptics Codex/Dot task accepted Astra 6.3 High and completed the scoped feature ablation. It changed **only** the 43 features, keeping the 25,091 parameter TCN, first data/crops, seed, sampler, loss and isolated validation cohort. It independently reproduced every original confusion matrix and physical frame/onset result before optimization, then executed one 1,200-step 42.9-second CPU experiment. Dot reviewed the new code, independently verified shape, finite/silence and no-future dependencies, and observed that the original 40-band bank had two empty low-frequency filters (indices 1 and 4). New representation uses 16 populated log bands, 16 spectral concentration/persistence measures, four autocorrelation ranges, four waveform-shape measures and original three level/rise features, with causal trailing 25/40 ms windows and up to 65 ms persistence comparison. The neural parameter count did not increase; per-hop runtime still needs native benchmarking.

| held-out clip recall | original matched / varied | feature-only matched / varied |
|---|---:|---:|
| physical | 75.0 / 76.2% | 94.2 / 97.1% |
| dialogue | 99.0 / 100% | 96.9 / 100% |
| music | 17.9 / 10.7% | 50.0 / 71.4% |
| physical frame recall | 86.9 / 83.6% | 96.0 / 97.1% |
| physical frame precision | 73.6 / 71.0% | 77.9 / 81.5% |
| physical onset within 5 ms | 98.3 / 94.2% | 99.4 / 95.9% |

Independent same-step 1,000-update comparison corroborates feature improvement (physical 73.3% → 97.4%, music 33.9% → 71.4%; physical onset 97.4% → 95.9%). The most important remaining defect is semantic ambiguity at audio onset: within the first 10 ms of isolated nonphysical activity, this model activated physical on 109/112 music frames and 321/377 dialogue frames. Past-only evidence cannot uniquely identify all transients within 5 ms. After 50 ms, false music physical activation improved 63.1% → 24.6%, but dialogue worsened 5.2% → 6.8%. Music frame precision 28.5% matched / 49.1% varied. Thus **not qualified** despite large recognition gains. No baked-in permission to invent class from ambiguous acoustic observations.

Dot independently ran this checkpoint through real NeuralLab V2, with the same input PCM hashes as first-run comparisons. Hard gate: **42/43 (97.7%) normal effects** at 98.5% mean amplitude and **24/28 (85.7%) quiet isolated effects** at 94.4% mean amplitude, versus original 38/43 and 15/28. Normal dialogue/music attenuation 4.65/2.45 dB, below 15 dB; soft gate 35/43 normal and 10/28 quiet, 6.22/3.11 dB. Candidate rejected for deployment. Artifacts alternative-comparison.json (original Astra evidence SHA-256 941fd451d74867cfee9b342e4cd58d9c354ecfc788cc526f3957114e69737b82), alternative-render.json and alternative-render-quiet.json. Dot adapted semantic_alternative.py for reproducible CLI paths and pinned source identities (historical code SHA inside original report); the tested actual feature math is unchanged.

To reproduce after first-run baseline:
```sh
python neural/semantic_alternative.py --root "$D" --out "$D/feature-alternative"
python neural/semantic_render.py "$D" --checkpoint "$D/feature-alternative/alternative.pt" --report "$D/feature-alternative/comparison.json" --features texture --tag alternative-render
python neural/semantic_render.py "$D" --checkpoint "$D/feature-alternative/alternative.pt" --report "$D/feature-alternative/comparison.json" --features texture --tag alternative-render --quiet
```

## Combined texture and diversified data: final bounded trial

After independently confirming the feature-only result and crop diversity result, Dot performed one combined 1,500-update isolated run (same 25,091 weights, expanded corpus, diverse training crops, new texture features). This tests whether the two evidence-supported corrections complement one another, not a model-size/step escalation. Unseen pooled physical/dialogue/music recall **95.9%, 95.1%, 85.7%** (first 75.6%, 99.5%, 14.3%). Family-balanced 96.4%, 94.1%, 87.5%. Actual physical-frame recall 97.3%, precision 72.5%, onset within 5 ms 96.8%; music frame recall 95.0%, precision only 25.5%, dialogue frame recall 98.2%, precision 59.2%. This establishes that semantic features substantially improve clip recognition and retention but the model still over-activates roles. Frozen, exposed validation threshold sweep at 19 thresholds (0.05–0.95) found **no point** achieving >=90% physical frame precision, recall and onset. Best minimum of precision/recall 84.88%; at threshold .80, precision 80.2%, recall 92.8%, onset 93.9%. Calibration or threshold tuning alone cannot rescue this candidate on these cases.

Independent actual Router results:

| combined feature + data | normal effect clips | quiet isolated effect clips | normal dialogue / music attenuation |
|---|---|---|---|
| hard | **41/43 (95.3%)**, 99.09% mean amplitude | **27/28 (96.4%)**, 98.53% mean amplitude | 4.05 / 2.55 dB |
| soft | 29/43, 91.39% mean amplitude | 13/28, 80.36% mean amplitude | 5.56 / 3.43 dB |

The hard candidate meets the isolated physical-effect clip target within this measured cohort (normal and weak-level repeats), but one weak effect is missed and 15 original weak references are below digital measurability; no claim about those. The actual suppression target remains far below 15 dB. Neural recognition by itself is not source-separated haptic inference, and the 90% quiet same-side overlapping gate remains untested in this round, not passed. Therefore retain the feature implementation as a promising research correction and reject all weights for deployment. Do not repeat old architectures or blindly enlarge training effort. A future objective needs genuinely diverse longer-context semantic supervision and specifically onset-aware negative evidence with independently measured physical preservation. Separate physical activity and reconstruction heads remain the preferred direction; no mixture learning until the required isolated gates pass.

Reproduce after saving previous expanded checkpoints:
```sh
python neural/semantic_train.py "$E" --steps 1500 --diverse-crops --features texture
python neural/semantic_render.py "$E"
python neural/semantic_render.py "$E" --quiet
python neural/semantic_train.py "$E" --assess "$E/semantic/isolated.pt" --assessment-output "$E/semantic/assessment.json"
python neural/semantic_gate.py "$E/semantic/assessment.json" "$E/semantic/render.json" "$E/semantic/render-quiet.json"
```

The final fail-closed curriculum gate combines frozen checkpoint/manifest, semantic panel and frame checks, same-ID normal/quiet real-renderer retention, and 15 dB suppression; cannot qualify production. All five recorded candidate gates are false. Evidence in combined-isolated.json, combined-frame-assessment.json (including threshold frontier), combined-render.json, combined-render-quiet.json, combined-gate.json and other corresponding candidate files. Dot directly executed four bounded training runs, independently verified Astra's single feature-only training result, ran ten real Router render evaluations (five normal/quiet pairs), eight original foundation and nine added semantic tests. Final additional source attribution and explicit public-domain checks successfully revalidated 546/565 records; no protected music, proprietary SDK, production keys, local inference or hardware testing. All changes remain on the development branch; no live activation, full 48-hour run, or public release justified.
