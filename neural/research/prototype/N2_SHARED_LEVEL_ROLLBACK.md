# Actual N2 train-only QA and preregistered rollback experiment

The full role-only source census measured **1,023/1,023** reviewed training
intervals (954 effects, 69 music) and **8,184/8,184** ordinary generator
windows, zero failed windows. It took 262.44 s wall time: 955 native PCM
attempts, 72 original FFmpeg calls (four exact group-parity checks plus 68
compressed-format fallbacks), 177.31 s decode, 11.56 s full-source statistics,
61.94 s geometry. No held-out media or model inference used. The exact QA DB
SHA-256 is `a4d0dca571c26b5a1fbe88e2ff01fa2710a4faf81b66debd9db791ead6de729b`;
the exact frozen private plan SHA-256 is
`fac96728c284532ec273beefe370d18f479450cae5f65c99067452cafa2d10ab`.
Aggregate evidence is `N2_SHARED_LEVEL_PLAN_RECEIPT.json`. Private QA DB and
source-identity plan do not belong in Git.

For all actual QA windows, native scored RMS medians are effects -34.95 and
music -24.89 dBFS; post-gain medians -47.60 and -37.52 dBFS. This independently
confirms a natural-level/placement confound in the expanded bank. Native
scored window counts in the five observed strata:

| dBFS | Effects | Music |
|---|---:|---:|
| < -45 | 2,187 | 9 |
| -45 to < -35 | 1,618 | 47 |
| -35 to < -25 | 2,095 | 216 |
| -25 to < -15 | 1,507 | 260 |
| >= -15 | 225 | 20 |

Each original recording occupies one median native level/occupancy stratum
based on measured windows, not eight independent samples. The shared arm
requires a minimal anti-single-family floor (three original recording keys,
two conservative independent components per role); this is only a sampling
floor, not representation or qualification. Occupancy is subdivided only
where at least two jointly supported bins exist; otherwise keep level-only.

| Frozen shared native stratum | Effects recordings/components | Music recordings/components |
|---|---:|---:|
| -35 to < -25 dBFS | 290 / 228 | 34 / 5 |
| -25 to < -15, 25–<75% occupancy | 118 / 103 | 20 / 12 |
| -25 to < -15, >=75% occupancy | 42 / 41 | 11 / 7 |

The lower common level has **32/34 historical LOC music recordings with only
five total independent components**. This remains a real corpus confound
to track, not evidence of complete matched balance. Quiet median below
-45 dBFS: 242 effect recording keys/221 components, zero music keys. Sparse
median occupancy below .25: 117 effects/61 components, zero music keys.
Do not force a match into these unsupported tails.

## Preregistered arms

Both arms start at the same **actual evaluated zero-additional-update N2
baseline**, exact original Adam200 ancestor and stored RNG. The zero-baseline
contract validates exact tensor/Adam bits and original five ordered data
indexes/renderer/dev-plan lineage. The original positive-parent continuation
contract is unchanged. Both experiments use the exact same expanded training
bank and frozen original dev plan, original N2 architecture/loss/Adam,
train seed, role cadence, renderer and acceptance gates.

- **balanced:** half unconditional existing mixed family/recording deck; half
  common-strata family/recording deck, traversing the same shared target strata
  for both roles. Within chosen original recording, fresh ordinary generator
  geometry is used; at most two same-source natural candidate placements, and
  choose the first matching native stratum. If neither natural placement
  matches, use the first valid placement rather than substitute a source,
  boost levels, or impose a hard veto. The unconditional arm retains eligibility
  for all quiet/sparse tails, not guaranteed exposure in a finite run.
- **mixed-control:** all existing unconditional mixed deck, same initial 800
  successful-update budget and 200-update actual renderer cadence. Execute
  sequentially as resources permit, not concurrently. Do not attribute quality
  differences to balance without matched control evidence.

No amplitude equalization, role-specific gain distribution, arbitrary gain
boost, renderer threshold change, fixed QA crops, or model-dependent example
filter. Shared candidate selection uses only pre-gain native measurements,
never the sampled gain, post-gain level or model output; actual gain
distributions and common mastering are logged, not presumed statistically
identical. This is not a claim the full dataset is level matched.

Nominal metadata-only source exposure from local zero at the preregistered
seed (not actual successful updates):

| Draw budget | Arm | FX recording keys/components | FX quiet-tail keys | FX sparse-tail keys |
|---|---|---:|---:|---:|
| 400 | balanced | 301 / 269 | 46 | 30 |
| 400 | mixed-control | 358 / 326 | 89 | 32 |
| 800 | balanced | 499 / 432 | 89 | 48 |
| 800 | mixed-control | 628 / 545 | 163 | 62 |

Both arms nominally cover all 69 music recording keys/20 independent
components by 400 draws. Balanced reduces FX family/tail exposure in finite
budget; do not claim a complete family pass. The 400-update intermediate
assessment and every subsequent checkpoint must examine actual successful
source/corpus/component exposure, actual native/post-gain RMS, occupancy,
matching versus requested strata, source gain/common master gain, quiet/sparse
tail active support and novel components since last checkpoint, alongside
the unchanged actual renderer metrics.

If the balanced arm regresses physical/quiet/onset retention or shows no
joint evidence of recovery and music suppression, do not promote it on
aggregate acoustic loss or pooled attenuation. Preserve all checkpoints and
use the matched control to diagnose, with unchanged full stage/production
acceptance. No proof-of-concept GO, production training, or architecture
replacement follows solely from this experiment.

## Exact CLI

From `neural/research/prototype` with original Python/Torch environment;
set local paths to the exact verified assets:

```bash
PYTHON=python
BANK=/path/to/frozen-expanded-first
BASELINE=/path/to/preserved-original-zero-N2.pt
ANCESTOR=/path/to/original-Adam200-cascade.pt
DEV_PLAN=/path/to/original-N2-dev-plan.json
RENDERER_DLL=/path/to/original/NeuralLab.dll
RENDERER_PROFILE=/path/to/original/static.json
QA_DB=/path/to/exact-completed-N2-QA.sqlite
OUT=/path/to/new-private-balanced-run
DOTNET=dotnet

args=(
  --allow-zero-baseline-research
  --baseline "$BASELINE"
  --baseline-sha256 ea85edd9ed3eb248e3edc2548ee8ee9b3c8c4f32e222084fc7df63c09213ab0a
  --ancestor "$ANCESTOR"
  --ancestor-sha256 5d5a113d643f207fc07573d7f4332dc8d29c78b31f7685fc36810db99e91ae0e
  --parent-dev-plan "$DEV_PLAN"
  --base-index "$BANK/dnr-speech.json"
  --base-index "$BANK/effects.json"
  --base-index "$BANK/legacy.json"
  --base-index "$BANK/libri.json"
  --base-index "$BANK/music.json"
  --train-index /path/to/reviewed-dnr-speech-train-extension.json
  --train-index /path/to/reviewed-effects-train-extension.json
  --train-index /path/to/reviewed-ragtime-train-extension.json
  --renderer-dll "$RENDERER_DLL" --renderer-profile "$RENDERER_PROFILE" --dotnet "$DOTNET"
  --qa-db "$QA_DB"
  --qa-sha256 a4d0dca571c26b5a1fbe88e2ff01fa2710a4faf81b66debd9db791ead6de729b
  --level-plan-sha256 fac96728c284532ec273beefe370d18f479450cae5f65c99067452cafa2d10ab
  --updates 800 --check-every 200
)
"$PYTHON" train_n2_rollback_levels.py "${args[@]}" --design balanced --output "$OUT" --validate-only
# Only after independent review/authorization and resource availability:
"$PYTHON" train_n2_rollback_levels.py "${args[@]}" --design balanced --output "$OUT"
# Matched control: same args, separate private directory, run sequentially.
# "$PYTHON" train_n2_rollback_levels.py "${args[@]}" --design mixed-control --output /path/to/control
# Recovery: same exact args + design/output, pinned --resume-sha256.
```

Both actual validate-only commands passed on the exact source banks, QA database,
plan and zero baseline. Their configurations differed only in design,
selection schema and candidate geometry bound. No model forward/training
was launched by that validation. The helper binds code, QA DB, plan and
ancestor/RNG/Adam; original dev evaluation and checkpoint publication
functions are reused. `balance.json` and `exposure.json` record the realized
training evidence; the original renderer produces the actual evaluation.
Ten model-free plan/sampler/zero-contract regression tests passed.
