# Natural-level and corpus-exposure audit — expanded Phase 1

**Decision:** retain the verified alternating family/recording deck for the next
bounded expanded-bank learning run. It addresses the demonstrated severe
LibriSpeech underexposure without amplitude, renderer, loss, or architecture
changes. Do not add a role-specific gain or level sampler on incomplete data.

## Input and limitations

Metadata-only audit of the exact ordered frozen bank plus reviewed train-only
DnR speech, FSD effects, and PD ragtime extensions: 9.12381 hours of indexed
nonduplicated training audio, 1,685 speech, 954 effects, 69 music source rows.
There are 313 speech, 719 effects, and 20 music sampling family components.
No waveforms were newly decoded; no validation labels or model predictions used.
QA RMS/peak exists for 1,600 speech records, **zero** effects/music records.
Whole-record QA RMS is not the RMS of a randomly placed scored crop.

| Source population | Count | Whole-source RMS median | Records >= -25 dBFS |
|---|---:|---:|---:|
| Official DnR speech | 364 | -30.37 dBFS | 37 |
| Independently sourced LibriSpeech | 1,236 | -24.31 dBFS | 769 |
| Legacy speech without QA | 85 | unknown | unknown |
| Effects | 954 | unknown | unknown |
| Music | 69 | unknown | unknown |

The existing independent split and quiet-effect scope are unchanged; unchanged
uniform source gain range remains -24 to 0 dB for **every** role. No amplification,
equalization, altered activation threshold, or artificial peak normalization.

## Exact metadata provenance

Ordered input SHA-256 digests (first five are original, final three are
training-only extensions):

| Index | SHA-256 |
|---|---|
| DnR speech base | `8c52f2c02ffc2ae02ab10c93d0e76d0eed05e9b9cb656158b437d2061eafa921` |
| Effects base | `5ea504bfb4d9b313ead529e52005b7ee96d8a9d8f1120c44bfe92c74e0e1551d` |
| Legacy base | `4e834feb799a0a77b43609820c694ed065ccfa9de537618fdbf89cf4be844265` |
| LibriSpeech base | `1d636f53f06612a820333600178b50cd20295370e1a31e73cf897cd4d63c9984` |
| Music base | `019ac5e8dafea611f7f4973025f127c2d1afe7171cabe282bb4fbd444fd6cc17` |
| DnR speech extension | `97c55a91bf60a8878db1f769ed5cfa03397d2b176eabc13dc3a3e0c319410106` |
| Effects extension | `1f12fd97ad4fdba223581fd371b398bd23a4c567beac825ad9e0d6da9e3bb285` |
| PD ragtime extension | `e9fb44375df0f114a632d4c6094f84dbb2da1661446bf4cb5d54a7ad938952ce` |

Reproduce with `audit_natural_level_exposure.py`: use the same repeated
`--base-index` and `--train-index` arguments as the continuation runner,
`--checkpoint` and `--checkpoint-sha256` for the exact original evaluated
parent, and `--out` for an aggregate report. Nominal budgets default to 800
and 1,440; optionally repeat `--budget`. No audio decode or neural inference
occurs, and aggregate reports contain no recording IDs/asset paths.

## Actual prior successful training history

The original evaluated N1 update-200 checkpoint SHA-256 is
`d24c0d78005c8f817bc58df237bc7fedc08f1ab67c998d107b3f7d5a9cd180b9`.
Only its successful training draw metadata was used here, not holdout labels.
The geometric scored native crop RMS is measured before source gain; the
post-gain scored RMS is native RMS times recorded source/master gain.

| Role | Draws | Native crop RMS median | Post-gain scored RMS median | Gain median |
|---|---:|---:|---:|---:|
| Speech | 200 | -34.01 | -47.43 | -11.46 dB |
| Effects | 200 | -35.69 | -49.30 | -12.39 dB |
| Music | 50 | -21.01 | -29.73 | -9.72 dB |

All signal levels above are dBFS. LibriSpeech had only **12/200** speech draws,
post-gain median -37.15 dBFS. The actual prior scored-RMS distribution:

| dBFS stratum | Speech | Effects | Music |
|---|---:|---:|---:|
| < -45 | 112 | 113 | 5 |
| -45 to < -35 | 48 | 45 | 14 |
| -35 to < -25 | 40 | 29 | 17 |
| -25 to < -15 | 0 | 13 | 12 |
| >= -15 | 0 | 0 | 2 |

Three lower bins have common observed coverage; high-level speech was absent.
Speech native scored crop p10 was -77.10 dBFS *before* randomized attenuation.
This exposes a separate possibility of low-activity crop geometry, not proof
that every low-level training draw is invalid. Never drop quiet effects by an
absolute level rule or identify music/speech based on loudness.

## Predeclared exposure comparison

Exact new bank, original seed, immutable prior N1 training exposure keys.
Nominal draws only; actual successful updates and component coverage must
be logged. N1 keeps the original one-in-four music replay cadence.

| Nominal N1 successful-attempt budget | Role | Original family-only unique recordings | Alternating unique recordings | Alternating sampling-family components |
|---|---|---:|---:|---:|
| 800 | Speech | 441 | 695 | 313/313 |
| 800 | Effects | 730 | 584 | 509/719 |
| 800 | Music | 34 | 69 | 20/20 |
| 1,440 | Speech | 505 | 1,033 | 313/313 |
| 1,440 | Effects | 826 | 934 | 719/719 |
| 1,440 | Music | 42 | 69 | 20/20 |

At 800 draws the alternating speech arm includes **352 LibriSpeech draws**
versus 40 family-only; 241 source-QA RMS >= -25 dBFS versus 73 family-only.
At 1,440 draws it includes 628 LibriSpeech draws. The 800 budget no longer
establishes a full nominal effects-family pass because the bank was expanded
to 719 sampling families. A 1,440-attempt nominal coverage target provides at
least 720 visits to the family arm. Actual successful exposure must be checked;
do not force training continuation after a substantive failure or confuse
nominal coverage with acceptance.

## Next decision gate

Use the existing alternating deck; at 200 and 400 successful updates, evaluate
actual renderer metrics and actual sample/corpus exposure before deciding
continuation. Report actual source-corpus, level-stratum,
crop support and independent-component exposure. The data-driven alternative
if substantial low-activity or common-level imbalance persists is a **new
separately verified role-agnostic relative-activity/level deck** based on
train-only per-record and candidate-crop measurements from all roles. Do not
invent balanced cross-role source-level strata from missing QA. A relative
activity rule must preserve genuine brief, quiet effects at their measured
levels, and be tested against unchanged sampler at matched budget. This is
conditional, not an instruction to change the current trainer or gate.
