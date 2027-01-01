# Preliminary expanded speech data and independent nuisance evaluation

Research-only. Official DnR v3 remains the mandatory representative primary dataset; a speech stem or isolated corpus is **not** a complete representative scene. No protected music, DnR test recordings, VCTK training, production training, activation or releases are part of these scripts.

The source code and sanitized aggregate receipts here are public-repository material. The source recordings, private per-example manifests, original evaluated checkpoints, development plans, and renderer-baseline rows remain outside Git in the separately verified private recovery archives. Do not substitute synthetic files or reselect sources to make an acceptance test pass.

## Local execution layout

Use an authorized research computer, Python 3.12 + numpy/scipy/PyTorch, ffmpeg, libsndfile, curl and the actual built .NET NeuralLab renderer and Core assemblies. Source-only tests need numpy and the original metadata files, not audio inference. Restore exact private assets outside the repo, preserving the historical relative layout or using an authorized content/hash-checked restore with the same original inputs. The candidate scorer deliberately pins the original exact index bytes; do not rewrite frozen assets/indices to change their identities.

```bash
export REPO=/absolute/path/to/HapticBridge
export PRIVATE=/absolute/path/to/speech-expansion
export HANDOFF=/absolute/path/to/handoff-input
export SCRIPTS="$REPO/neural/research/prototype/expanded_data/speech"
export FIRST="$HANDOFF/expanded-first"
export ORIGINAL="$HANDOFF/dot-results/expanded-phase1-n1"
export DOTNET=/absolute/path/to/dotnet
export RENDERER="$REPO/tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll"
export PROFILE="$REPO/tests/NeuralLab/static.json"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
```

Restore the original five-index snapshot in exactly this order: `dnr-speech.json`, `effects.json`, `legacy.json`, `libri.json`, `music.json`. Candidate replay requires the exact original `config.json` and `dev-plan.json` hashes as recorded in the scorer. It fails closed on mismatches. If a source path is absolute in an immutable archived index, restore the asset at that verified path or use the original execution environment; changing the index invalidates this frozen historical replay. Any new environment/path representation is a separate explicitly reviewed protocol revision.

## Acquisition and source-index validation

The earlier DnR and LibriSpeech banks were constructed using the scripts already supplied here. With exact recovered metadata and older private manifests in the original handoff layout, the source-only commands are:

```bash
python "$SCRIPTS/build_speech_bank.py" libri --workdir "$PRIVATE" --repo "$REPO"
python "$SCRIPTS/build_speech_bank.py" dnr --workdir "$PRIVATE" --repo "$REPO" --resume-plan-sha256 ee26f88362180e0e80ac61ce604676675400a44ca7fa23fe9549990e8ba6bc26 --workers 5
python "$SCRIPTS/audit_speech_aliases.py" --workdir "$PRIVATE" --repo "$REPO" --suffix final
```

Only the original fixed authorized speech-only acquisition paths are accessed. Do not use the prior exploratory partial/final output as representative or held-out qualification. The dev-clean supplementation script is retained for reproducibility of the observed **zero eligible new readers** after strict source-family exclusions; that dataset is not needed for subsequent inference.

To reproduce the independent VCTK panel, restore the source archive receipt or use exact official range acquisition and CRC validation:

```bash
python "$SCRIPTS/vctk_speech_dev.py" --workdir "$PRIVATE" --speakers 36 --clips 3 --workers 8
python "$SCRIPTS/verify_vctk_speech_dev.py" "$PRIVATE"
```

The VCTK publisher's complete archive was not downloaded. Its official HTTP range ETag, ZIP directory identity, exact selected member CRC, local SHA256 and waveform QA establish scoped member integrity. The full-archive publisher MD5 is not a computed whole-file hash. Keep VCTK development-only; all 108 recordings are from an unseen corpus and 35 conservative independent speaker/text components, not independent recording environments.

## Reproduce the ordered training-only DnR delta

```bash
python "$SCRIPTS/build_dnr_speech_final_delta.py" --repo "$REPO" \
  --first-dir "$FIRST" --first-config "$ORIGINAL/config.json" \
  --final "$PRIVATE/dnr_speech_index.final.json" \
  --out "$PRIVATE/dnr_speech_index.train-delta-ordered.json" \
  --receipt "$PRIVATE/dnr_speech_train_delta_ordered_receipt.json"
```

Exact ordered final index SHA256: `97c55a91bf60a8878db1f769ed5cfa03397d2b176eabc13dc3a3e0c319410106`. Original already-archived index SHA `6dba728fdd7b1b52b8a87d0f57f510ecdcc9aeb7d3a84a4ad94dc343ba1a5bc5` remains untouched and contains identical canonical source rows (SHA `945c5f2f667d6cb339f90281d6d764eaf3769b336dc76fc636b7ea51dd90bbcb`). The new index binds the exact original checkpoint order; only metadata ordering changed. Both have the same data census and closure receipt. Never change an active checkpoint input list.

## Exact independent VCTK renderer plan

Preserve original frozen `vctk_speech_dev_index.json` SHA `ed572d76fba127dbc8c70d1d340801ac52f29774e3054459e0c7ac10f1e3ac6a`, source draw plan `vctk_speech_renderer_plan.json` SHA `bf927037e66d4ea4d78897e97c87113110db32709511b6935876310d9570bd92`, and independently measured original per-example actual renderer baseline `vctk_speech_renderer_baseline.json` SHA `3446f6b24d1dcf6250bce9b83e17c343a796f86f2f75bc287fa226c02a09d650`. The aggregate receipt is not a replacement for the per-example private baseline receipt. The scorer repeats and verifies every unfiltered baseline before candidate scoring. Baseline replays may be performed into a **new** output (wall-clock timing will differ), not overwrite the frozen original receipt.

```bash
python "$SCRIPTS/evaluate_vctk_n1_extension.py" freeze \
  --repo "$REPO" --index "$PRIVATE/vctk_speech_dev_index.json" \
  --plan "$PRIVATE/vctk_speech_renderer_plan.json"

python "$SCRIPTS/evaluate_vctk_n1_extension.py" baseline \
  --repo "$REPO" --index "$PRIVATE/vctk_speech_dev_index.json" \
  --plan "$PRIVATE/vctk_speech_renderer_plan.json" \
  --output "$PRIVATE/vctk_reproduced_baseline.json" \
  --renderer-dll "$RENDERER" --renderer-profile "$PROFILE" --dotnet "$DOTNET" --threads 1
```

Candidate scoring may be run exactly after a checkpoint has been selected using the **original** development panel, never using VCTK model outcomes to choose among models. Score the one selected evaluated checkpoint, not a later unevaluated `current.pt`. The scorer requires the exact base inputs, old dev-plan and parent/config ancestry. It writes a frozen selection receipt beside the VCTK plan before candidate inference; a different checkpoint cannot be scored against that receipt. A continuation additionally requires the exact original evaluated parent checkpoint and each exact train-only additive index in the order in its checkpoint config. Do not update pinned trainer hashes merely to make a changed checkpoint load; review and qualify changes first.

```bash
# Set CHECKPOINT to the selected exact evaluated N1 checkpoint.
# Set CHECKPOINT_SHA to its verified SHA256.
# For original checkpoint scoring, keep EXTRA empty.
EXTRA=()
# For continuation scoring, set EXACT_PARENT and repeat --additive-index
# for every exact ordered additive index recorded in continuation config:
# EXTRA=(--parent-checkpoint "$EXACT_PARENT" --additive-index "$EXACT_DELTA1" --additive-index "$EXACT_DELTA2")
python "$SCRIPTS/evaluate_vctk_n1_extension.py" score \
  --repo "$REPO" --index "$PRIVATE/vctk_speech_dev_index.json" \
  --plan "$PRIVATE/vctk_speech_renderer_plan.json" \
  --baseline-receipt "$PRIVATE/vctk_speech_renderer_baseline.json" \
  --base-index "$FIRST/dnr-speech.json" --base-index "$FIRST/effects.json" \
  --base-index "$FIRST/legacy.json" --base-index "$FIRST/libri.json" \
  --base-index "$FIRST/music.json" --original-dev-plan "$ORIGINAL/dev-plan.json" \
  --checkpoint "$CHECKPOINT" --checkpoint-sha256 "$CHECKPOINT_SHA" \
  --selection-reason 'Selected on the original evaluated dev panel before any VCTK candidate inference' \
  --output "$PRIVATE/vctk_selected_candidate_result.json" \
  --renderer-dll "$RENDERER" --renderer-profile "$PROFILE" --dotnet "$DOTNET" --threads 1 \
  "${EXTRA[@]}"
```

The ordinary stratum has 34/35 independent positive baseline components and establishes support for the unchanged 30-component minimum. Native-level results are a separate diagnostic and cannot rescue a failed ordinary gate. Per-example metrics are identical to the original trainer; the nuisance-only gate requires 15 dB pooled and independent component median, zero unsupported output in silent baseline cases, zero invalid/missing PCM cases. No physical-effects, complete Phase 1, production or representative DnR claim follows solely from this panel.

## Source-only regression tests

With exact private input files recovered, run:

```bash
HB_SPEECH_REPO="$REPO" HB_SPEECH_PRIVATE_ROOT="$PRIVATE" \
HB_SPEECH_HANDOFF_ROOT="$HANDOFF" \
python "$SCRIPTS/test_vctk_checkpoint_contract.py" -v
```

Optional overrides: `HB_SPEECH_FIRST_INDEX_DIR` and `HB_SPEECH_ORIGINAL_RUN_DIR`. If private inputs are unavailable, the suite explicitly reports **SKIP**, not a passing real-data result. If inputs are present but hashes differ, it fails. These are metadata-only contract regression tests with real frozen source-index closure and synthetic receipt shapes, not candidate inference or neural quality evaluation.
