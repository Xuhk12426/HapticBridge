# Independent root-cause audit: dialogue interference

Research only. Verified starting development commit `738af1c35bd25d99234647ebe5f99710c5269c10`. The frozen panels below were already evaluated in earlier work, so this is a forensic diagnosis, **not** a new holdout, training experiment, or passing model. No change to `neural/SPEC.md`, the production observer/guard/renderer, strict acceptance thresholds, or existing frozen fixture bytes. No privileged inputs to any candidate inference.

## Controls and reproduction

Recovered the exact original private `hb-progressive-panel`, `hb-progressive-cache` and `hb-unseen-dialogue-v1` from the saved checkpoint rather than reacquiring media. Checked each input's SHA-256 and context center mapping and verified the PCM mixture equals physical reference plus independently processed nuisance control to within one PCM16 count on both panels. Independently built the real NeuralLab (.NET SDK 10.0.405, zero errors/warnings). Re-exported both clean and mixed observation fields and rendered PCM; all four frozen files in each panel were byte-for-byte identical to the originals. Independently reimplemented the existing strict arithmetic and verified all 28 and 22 measurable scores (including amplitude, shape, onset, off-event and nuisance energy) against archived reports.

`root_cause_audit.py` compares original V2, unbounded observer identity, bounded observer identity, clean-informed bound, negative extraction before the guard and after the guard, and a **privileged diagnostic** replacing the mixture-conditioned nuisance estimate with the estimate from its separate nuisance-only paired control. The last comparison localizes estimator interference; it cannot be deployed or counted as inference performance. It also measures per-grip speech-control alignment, the signed projection of the changed nuisance estimate onto the true physical waveform, waveform error, and observer evidence. No threshold tuning. Separately, `root_cause_bandwidth.py` tests the exact same speech-only recordings with or without the existing 250–2500 Hz band-limit at equal center RMS. `root_cause_resample.py` tests the full-context rational conversion without a model. All run through the unchanged actual NeuralLab where relevant.

```bash
# From repository root, set HB_DOTNET if needed; dotnet build tests/NeuralLab -c Release -m:1
# Restore exact previously exposed panels/caches from private checkpoint.
python neural/root_cause_audit.py PROGRESSIVE_PANEL AUDIT_PROG --speech-binary PINNED_DF --stems PROGRESSIVE_CACHE/stems.npy
python neural/root_cause_audit.py UNSEEN_V1 AUDIT_UNSEEN --speech-binary PINNED_DF
python neural/root_cause_bandwidth.py PROGRESSIVE_PANEL BAND_PROG PINNED_DF
python neural/root_cause_bandwidth.py UNSEEN_V1 BAND_UNSEEN PINNED_DF
python neural/root_cause_resample.py PROGRESSIVE_PANEL RESAMPLE_PROG
python neural/root_cause_resample.py UNSEEN_V1 RESAMPLE_UNSEEN
python -m unittest discover -s neural -p root_cause_audit_test.py -v
```

DeepFilterNet is the same author release v0.5.6 48 kHz Linux CLI, exact SHA-256 `70775e251eee44c0f2451a1e833326cf8bcbbe304d3e7cd12851e6fce72ef7da`, `-D` same as previous run; this is a reproduction to inspect errors, not another DeepFilterNet training/proposal. MVSEP is the exact frozen previous source estimate matrix (hash verified). Only metrics and source IDs in `neural/evidence/root-cause/`; no raw media, model or privileged assets in Git.

## Stage isolation, unchanged strict scores

| Exposed dialogue panel | V2 | Identity observer replay | Bounded identity | Bounded clean | Unbounded negative estimate | Bounded negative estimate | Paired-control estimate (privileged) |
|---|---|---|---|---|---|---|---|
| Native game captures, MVSEP | 4/8 | 4/8 | 4/8 | 8/8 | 2/8 | 2/8 | 8/8 |
| Same captures, DeepFilterNet | 4/8 | 4/8 | 4/8 | 8/8 | 4/8 | 4/8 | 6/8 |
| FSD unseen-family panel, DeepFilterNet | 7/22 | 7/22 | 7/22 | 18/22 | 4/22 | 4/22 | 8/22 |

Unbounded identity replay exactly equals V2 PCM on both panels, and bounded identity differs by at most one PCM16 count on native captures and zero on the FSD panel. Guarding the actual estimated negative output does not change its strict count; guard alone cannot explain the low recovery. The clean bound retains all 4/4 quiet native effects and 9/10 quiet FSD effects. Unbounded direct subtraction of the same exact estimate does not recover the missing effects either. The privileged paired-control estimate does improve native recovery, but this unavailable control waveform is not an inference route. The quieter events remain the critical challenge. The scorer measures dominant-side paired contrast; the audit additionally reports opposite-grip error as a non-gating diagnostic (do **not** interpret the historical strict score alone as comprehensive spatial accuracy).

### Root cause A: effect-dependent destructive subtraction

For native same-channel dialogue overlap the nuisance estimate changes when the physical effect is added. On quiet −12 dB native cases, median projection of the **difference between mixture-conditioned and nuisance-only estimates** onto the exact physical waveform is 0.575 for MVSEP (0.177 for DeepFilterNet). This projection is not an amplitude fraction proven to be in the actual output; it quantifies effect-aligned contamination of the nuisance estimate. Median norm of the MVSEP change is 0.863 times the effect norm. Its nuisance-only estimate residual error is only 0.039 times the quiet effect norm, yet its mixture negative-residual error is 0.864 and median paired observer-field norm is 0.490 of clean (privileged control estimate 0.988). Thus the dominant native failure is at the source estimator, before the guard and renderer, not simple fixed delay or PCM scaling. All 4 quiet native effects fail MVSEP negative; all 4 pass with the privileged control estimate.

Example traces (indices zero-based in frozen cases):

| Case | Physical source condition | Effect projection in changed nuisance estimate | Nuisance-only error / effect | Mixed residual error / effect | Observer contrast / clean norm | Bounded rendered event amplitude ratio |
|---|---|---:|---:|---:|---:|---:|
| 2 | Turbo, −12 dB, MVSEP | .851 | .028 | .868 | .211 | .0015 |
| 16 | Squeak, −12 dB, MVSEP | .850 | .040 | .859 | .176 | 0 |
| 2 | Turbo, −12 dB, DeepFilterNet | .276 | .164 | .588 | .807 | .749 |
| 23 | Squeak, −12 dB, DeepFilterNet | .112 | .143 | .357 | .903 | .881 |

For cases 2 and 16, the privileged paired-control estimate passes strict recovery; clean-informed bound passes. This is direct evidence of upstream destructive removal. It does not establish that waveform cancellation alone is uniquely identifiable from a mixture.

### Root cause B: unfamiliar dialogue rejected even when isolated

On the FSD panel the major failure is **not** the same contamination mechanism. For quiet cases, median DeepFilterNet effect-aligned contamination projection is .010, but its nuisance-only residual waveform error is 6.66 times the physical effect norm (mixed residual error 6.66). The model often returns little speech even when there is no competing effect. For example, case 1 has changed-nuisance projection .001 but isolated nuisance error / effect 6.656; observer contrast .553 and rendered relative amplitude .331. Case 11 projection .023, isolated nuisance error / effect 6.659; observer contrast .432 and rendered relative amplitude 1.908 (mis-timed/noisy output rather than faithful effect recovery). The raw model output itself fails source discrimination. Removing its small estimated speech cannot remove the main nuisance. Pair-conditioned control estimation only recovers 8/22 strict versus 7/22 V2 on this panel, and 2/10 quiet (no quiet improvement). This rules out fixing native contamination alone as a complete solution.

Paired speech-only bandwidth challenge, **same source waveforms** with equal scored-center RMS and common safe gain:

| Source | Original median estimate norm / speech norm | 250–2500 Hz matched median | Original residual norm / speech norm | Matched residual norm / speech norm |
|---|---:|---:|---:|---:|
| Native game dialogue, 8 controls | .972 | .970 | .036 | .047 |
| Previously exposed varied-band FSD controls, 12 | .280 | .0063 | .837 | .999 |

The narrowband exposure exacerbates domain failure in unfamiliar recordings, but same treatment does not erase native dialogue. This is not universal bandpass corruption. Speech-vs-whispering and recording provenance/duration are confounded: 12 original common-band cases contain six Speech and six Whispering labels, median retained speech norm .00223 and .00117 respectively; original varied-band cases contain seven Speech and five Whispering labels, .145 and .103 respectively. No claim that speech subtype alone explains the error. The matched control proves domain sensitivity and identifies the necessary next diagnostic: a candidate must extract unfamiliar speech alone across these conditions before mixed-input behavior is evaluated. Ground-truth nuisance-only measurements are not privileged inference inputs.

### Resampling control

Actual full-context 48→44.1→48, 48→32→48, and 48→16→48 no-model conversion, using the existing rational resampler. Native clean event retention 8/8 for every round trip; V2 mixed strict remains 4/8 at every rate. FSD clean retention 22/22 at 44.1 kHz, 21/22 at 32 kHz, 18/22 at 16 kHz; mixed V2 remains 7/22 for all three. Thus the 44.1k/32k conversion alone does not account for the previously observed separation collapse. 16k does lose full-spectrum physical information and is not a production replacement. Resampling does not prove that internal model timestamps/phase are correct: those still merit an Astra audit. Per-case alignment, residual and scores are included in evidence.

## Concrete fixture corrections (not a recovered teacher)

1. Historical `teacher_source_conditioned.panel` reported whole 2.4-second context SNR as `snr_db`, not the 0.8-second scored PCM center. On the first FSD dialogue panel, scored center actual median −10.28 dB versus historical context median −19.89 dB, with context-to-center differences 2.23–17.93 dB. Normal/quiet source gains and original scoring were correct; this was a **metadata** error, not the cause of the model's observed failures. New panel creation records both exact quantized scored-center `snr_db` and `context_snr_db`; undefined silence is represented by `null`. Existing frozen files, scores, and hashes remain unchanged.
2. Original matched-tier selector cycles `i % len(pool)` despite a changing bandwidth-tier pool; 24 supposedly family-held-out cases actually use only 13 distinct effect uploader families and 13 distinct dialogue uploader families (all independently held out, but repeated within the panel). This reduces effective independent coverage. New `--unique-families` opts into unique families **per role**, same matched-bandwidth eligibility with explicit exhaustion error rather than silent wrap, preserving historical default and frozen reproduction. The existing two FSD reserved manifests have sufficient families for 24 unique-role-pair cases in a feasible-tier check. Do not use these exposed sources for new final evaluation; use new reserved recording families. Add this option when generating future reserved panels and report unique family counts alongside cases. Keep band-limited stress tests, while label/recording subtypes and varied-band performance must be reported separately.
3. New five-case audit regression verifies unchanged strict formula, wrong-grip diagnostic (non-gating), phase-aware per-grip alignment, exact measured SNR and signed-PCM safe arithmetic, unused tier selection and real NeuralLab panel generation on eight synthetic **fixture test signals only** (not a dataset/model evaluation). The code and metadata tests do not weaken the original gate.

## Focused handoff to independent Astra audit

Do not repeat the already rejected estimators, role-mask training, or range of arbitrary output layers. Challenge the audit and reproduce the exact-stage trace on exposed fixtures; construct fresh unique-family estimates and predeclare varied vs matched bandwidth, ordinary speech vs whispering, and RMS/SNR conditions without using exposed heldouts to select parameters. Verify the candidate can actually recover unfamiliar **nuisance-only speech** (not merely suppress the output) before mixed-source trials. Independently verify its mixture-conditioned nuisance estimate does not absorb the effect when compared with separate nuisance-only source controls as diagnostic traces. A different pretrained foundation or targeted retraining is justified only if it resolves these acoustic conditions, not merely output scaling. Preserve all strict retention/quiet/suppression criteria and no privileged inference inputs. Any reference-assisted path remains separate research with an exact-game asset dependency; it cannot qualify a general teacher. No student or production campaign; progress to music only after the independent dialogue gate passes.

Cloud regression after these research-only fixture changes: 112 tests run, 111 passed, one skipped; zero failures/errors. .NET build clean. `neural/SPEC.md` SHA-256 remains `045a098a6703ef8276cbcfde3686b3d9daf0b05986a565b441978afb56d4b023`.
