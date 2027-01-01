# Supplemental N2 music development and actual nuisance support

The third independent development acquisition is **22 / 22** exact historical instrumental recordings, 3,946.71 s and 56,255,726 source bytes. `THIRD_MUSIC_DEV_PLAN.json` binds named composers/performers, matrix, original recording date, separate historical score publication evidence, official publisher URL and hash. `THIRD_MUSIC_DEV_RECEIPT.json` binds actual native decode and private archive hashes. Exact previous source rows and component identity were preserved; the known dev music cohort grew 14 → 36 components. Historical stereo encodes are not verified native spatial stereo. These are distinct historical contributor families, not 36 different capture domains. No model was scored in the acquisition.

## Actual unchanged renderer support

A single ordinary, role-independent, isolated draw was frozen for each new second/third original before baseline rendering. The unchanged deterministic renderer measured all 25 draws. Neither the source selection nor the draw gain was changed after baseline outcomes. The original first music input-baseline receipt was independently reused; it was not rerendered. N1's original input baseline is the same unchanged renderer input as N2's music nuisance baseline.

- First frozen panel: 22 existing music draws, 11 conservative components, 10 positive input-baseline components.
- Second addition: 3 / 3 positive components.
- Third addition: 20 / 22 positive components, 2 silent cases; all 22 drawn and rendered.
- Combined support: **33 / 36 positive components** across 47 total existing plus added draws. This meets the original ≥30 support floor only. It is **not** a suppression pass, POC GO, or representative DnR evidence.

Exact immutable frozen draws and actual baseline receipt: `MUSIC_SECOND_THIRD_DEV_FROZEN_DRAWS.json`, `MUSIC_DEV_BASELINE_SUPPORT_RECEIPT.json`. `verify_music_dev_baseline_support.py` reproduces source-only support with exact input indexes, the prior evaluated N1 receipt and frozen plan, and the same renderer. Its output is an independent baseline check, not model inference.

## One preselected N2 candidate

Before evaluating the 25 added cases, select exactly one actual evaluated N2 checkpoint using the previously authorized first-panel protocol only. Save a separate candidate-selection JSON and its SHA-256 before any supplemental score. Required fields:

```
{
  "schema": "HB-N2-MUSIC-EXTENSION-CANDIDATE-1",
  "stage": "n2",
  "checkpoint_sha256": "<exact selected evaluated checkpoint SHA>",
  "selected_global_step": 400,
  "base_index_sha256": ["<five exact original ordered index hashes>"],
  "additive_train_index_sha256": [],
  "supplemental_panel_sha256": "0cf21e7ae90e36cebea455d90b9f97ba612ddbd38317e2718fa007446ca1790b",
  "supplemental_candidate_scores_accessed_before_selection": false,
  "selection_basis": "<actual predeclared first-panel selection rationale>"
}
```

Replace the example update by the actual selected global update. A continuation must supply the exact evaluated parent SHA and state and the exact ordered additive train-index hashes. Original trainer candidates must have no additive indexes. The scorer validates exact original/continuation architecture, renderer, lineage and optimizer step, source split and original recording identity closure, original music score coverage and baseline energies, and all 25 frozen supplemental source/renderer hashes. Use `--validate-only` first (no model inference). Run the actual one-candidate score only after training is not contending for CPU. Do not use the supplemental outcome to select another candidate or tune on this same cohort.

```sh
python score_n2_music_extension.py --help
# Pass --base-index five times, --train-index for each authorized additive
# train index if applicable, --supplemental-index exactly twice (second dev,
# third dev), the selected actual checkpoint and frozen first N2/N1 dev plans,
# selection receipt and hash, renderer paths, and fresh output directory.
# Continuation requires --parent-checkpoint and its SHA as additional inputs.
# --validate-only performs contracts only; omit it for the single actual score.
```

The candidate result keeps the original existing 22 scores, 3 second and 22 third supplemental scores separately, then reports the 47-case combined group count, pooled/median-family attenuation, silent-baseline false activation and invalid/missing checks using the unchanged metric. It never promotes a model, changes a renderer, runs training, or claims full Phase 1 pass from music nuisance alone. Five metadata-only contract tests and actual original evaluated N2 200 checkpoint's 22-row baseline reuse binding passed without running inference.
