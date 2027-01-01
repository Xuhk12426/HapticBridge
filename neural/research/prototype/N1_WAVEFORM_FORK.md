# Exact native400 N1 continuation objective fork

Broad native400 improved isolated mask metrics but failed actual digital
retention (13/151 all-case, 3/6 physical cases PCM16 invalid). This bounded
diagnostic tests missing waveform/safety supervision without changing model
architecture, N2, deterministic renderer, gain policy, data selection,
acceptance thresholds or production behavior.

Restore the exact verified parent model, Adam global step 400 and RNG.
Regenerate the 560-update plan from the original seed; the first 400 must
match the parent plan byte-for-byte. The arms use only the same next 160
updates, local 1..160 = global 401..560, same measured source crops and native
attenuation, binary balanced batch4/microbatch2, same 210 selected train and
13 disclosed validation sources. Official test files are never accessed.

Control is the original central complex-STFT energy-normalized mask error.
Corrected arm adds actual differentiable shared WOLA residual waveform MSE
(normalized by true central input energy; explicit zero-input branch, no
floor on quiet positive energy) and squared positive/negative PCM rail
excursions beyond -1 / 32767/32768 over the full 14,400 samples actually
routed, including real left context. Safety penalty is peak squared + mean
top16 squared + full mean squared. No clipping, boost or signal normalization.

Initial explicit coefficients are 1 waveform and 20 PCM. A single 0.1
excursion contributes about 0.21 to the per-example loss before class
averaging. Train-only calibration uses the first two fixed continuation
updates, records each balanced microbatch's raw loss and gradient L2, and
restores RNG without optimizer updates. No validation/test audio is decoded.
Adjust an overwhelming (>10x weighted spectral mean or per-microbatch gradient ratio) coefficient
on the probe before the plan is frozen; explicitly justify an inactive or
effectively zero term (e.g. safety can become active if later output exceeds
the rail). Per-microbatch maximum ratios are also recorded; do not treat
norm averages as a full-batch gradient vector. No validation-tuned changes.

## Commands

```bash
python -m unittest test_train_n1_waveform_fork
python train_n1_waveform_fork.py --mode calibrate --root "$DATA" \
 --manifest "$MANIFEST" --selection "$SELECTION" --parent-folder "$NATIVE400" \
 --parent-checkpoint-sha256 "$PARENT_SHA" --threads 4 --output "$CALIBRATION"
```

After independent train-only calibration review, freeze the shared coefficient
decision and exact calibration SHA; use the same settings in both arms:

```bash
python train_n1_waveform_fork.py --mode train --root "$DATA" \
 --manifest "$MANIFEST" --selection "$SELECTION" --parent-folder "$NATIVE400" \
 --parent-checkpoint-sha256 "$PARENT_SHA" --threads 4 --arm control \
 --calibration "$CALIBRATION" --calibration-sha256 "$CAL_SHA" \
 --waveform-weight "$WAVE_WEIGHT" --pcm-weight "$PCM_WEIGHT" \
 --weight-decision "$TRAIN_ONLY_DECISION" --output "$CONTROL_RUN"
```

Repeat with `--arm waveform-pcm --output "$CORRECTED_RUN"`. Resume only
the identical command plus `--resume --resume-checkpoint-sha256 "$TRUSTED_CURRENT_SHA"`.
Every 25 updates preserves current checkpoint; fixed local80/160
(global480/560) evaluations preserve exact independent named snapshots,
without selecting new budgets on observed development outcomes. Each
checkpoint preserves model, optimizer, exact global step, RNG, local cursor
and history. Parent final metrics serve as the immutable initial reference.

The fork's directory format preserves the existing renderer diagnostic
fields (base trainer source_sha256, plan/selection/decoded receipts, config,
arm, local cursor, state_dict model and final metrics). The existing diagnostic renderer loader additionally validates the fork_source_sha256 against
`train_n1_waveform_fork.fork_source_sha256()` when schema is a fork, requires global step 560/local cursor160, exact
final evaluation receipt and matching immutable final snapshot. No relaxed
base identity or interim-as-complete qualification. Invalid digital
candidates receive zero credited retention; never silently clip or substitute
fallback output. No representative DnR/production GO follows from this work.

## Executed Dot Cloud result (2027-01-01 UTC; NO-GO)

The independent preflight confirmed exact-parent lineage, current runtime
fingerprint and both weighted mean/per-microbatch calibration bounds. The
actual train-only eight-source probe produced a waveform/spectral gradient
ratio of 0.984 (maximum 1.031). PCM gradients were zero because no probe
sample crossed a rail. Preserve the predeclared 1/20 coefficients; the
explicit safety term is intended to activate on future excursions, not
change within-range audio. No development-based tuning.

Both matched 160-update arms finished with global Adam step 560, retaining
all 14 finite optimizer states, RNG and immutable evaluated snapshots at
480/560. Actual case/gain sequence identical: 320 DX, 300 FX, 20 MX draws;
all 85/124/1 selected train families exposed. Runtime actual update loop
(including interim/final evaluation and checkpoints, excluding upfront
source validation/decode) was 48.924 s control versus 107.131 s corrected.
Evaluation alone 6.047/6.462 s. Exact final checkpoints:

- Control `9055869d0b50bf31ae976ac64fea66571c0a1ef84b36e73b9dc21dce77fcdccc`
- Waveform+PCM `cabf300034b9a5ad8a4b0ecf0835e7d8c23b2213618c81e76f8ed3763c0cffe1`

| Disclosed development diagnostic | Parent 400 | Control 560 | Waveform+PCM 560 |
| --- | ---: | ---: | ---: |
| FX complex error, native | .10244 | .08163 | .06885 |
| FX residual power, native | .83616 | .85126 | .88038 |
| FX residual power, train-q10 | .43770 | .50304 | .57012 |
| DX leakage, native | .09074 | .09585 | .10665 |
| DX leakage, train-q10 | .09643 | .11471 | .12517 |
| Strict digital FX blocks (all cases) | 13/151 | 36/151 | 43/151 |
| Invalid PCM FX cases | 3/6 | 2/6 | 2/6 |
| Valid-case digital energy/clean | 148.17% | 147.41% | 147.08% |
| Digital onset within 5ms (all references) | 2/5 | 3/5 | 3/5 |
| Pure DX digital nuisance attenuation | 37.73dB | 37.70dB | 31.58dB |

The candidate outputs with overrange are rejected without clipping or
fallback credit. All overrange samples were inside the routed audio, not
only the flush suffix. Two persistent cases actually had worse excursion
counts in waveform+PCM (94/76 vs 84/57 control); the safety term activated
on only one of 160 updates (local4, raw loss .0026883). The corrected
waveform arm improved strict retention only modestly, worsened speech
leakage, and cannot independently establish a safety effect. Unchanged V2
retained 151/151 isolated FX blocks; this panel contains no qualifying quiet
renderer reference blocks. Acoustic q10 figures are not digital quiet
recall. All recordings here are matched-mono; no stereo or hardware claim.

After the cloud reset, the exact unchanged NeuralLab source was rebuilt
with publisher-SHA512-verified .NET SDK 10.0.405, profile unchanged. Replaying
the parent replicated the earlier 13/151 with the same case-level clean/V2
metrics under the rebuilt renderer. Both arms used the same rebuilt binary
and identical reference cases. Independent pass3 checked all checkpoints,
plan, calibration, snapshots, optimizer steps, actual matched crops/gains,
case hashes, reference metrics and aggregate scoring. Eight scoped tests
pass. Sanitized machine-readable aggregate `N1_WAVEFORM_FORK_RECEIPT.json`;
private checkpoint and result bundle SHA-256
`8fc96faeabf416133eae5c2b319f0043a65edc198b36a4deef204e439646661a`.

**Reject both arms.** Do not advance N2, alter runtime gain, or apply
blanket clipping. The model's unconstrained complex complement may create
sample-domain excursions; the current evidence does not establish which
mask contribution causes them. Next measure exact train-only natural
peak/crest diversity and actual component/identity-WOLA behavior before
preregistering any matched exposure correction. Only consider fixed
waveform-only versus waveform+rail training on the same natural,
role/family-balanced high-risk exposure schedule if enough legitimate data
exists. Preserve all existing acceptance thresholds; independent new data
and the official DnR mixed-scene gate remain mandatory.
