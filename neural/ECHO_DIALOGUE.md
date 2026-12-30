# Reference-assisted dialogue diagnostic

One narrow test of waveform availability. Follow acoustic echo cancellation
and matching pursuit (Mallat and Zhang, 1993). Assume access to an unordered
bank of dry spoken lines, as might exist offline for a rights-cleared game.
No such bank is established for the live product. This privileged input is
the exact dry source excerpt before timing, level and reflection processing.
It is never the paired control, effect waveform or rendered target.
A deployment or blind-separation claim would be invalid.

From the repository root with Linux Python 3.12.14, Torch CPU 2.7.1,
numpy 2.5.5, scipy 1.18.1, soundfile 0.14.0 and .NET SDK 10.0.405.
Use dedicated directories outside Git and HB_DOTNET if needed.
The first Python command resumes acquisition. The second requires a fresh
PANEL and writes report.json. Retain only hashes and metrics in Git.

```sh
export OPENBLAS_NUM_THREADS=1
dotnet build tests/NeuralLab -c Release -m:1
python neural/teacher_echo.py DATA
python neural/teacher_echo.py DATA PANEL
```

The scorer uses the frozen [source inventory](evidence/echo/manifest.jsonl.gz).
Keep these uploader families reserved. One source per uploader from FSD50K
eval, prior manifests excluded by uploader and ID, then duplicate checks on
hash, fingerprint and sketch. Individual CC0 or CC BY rights. No music.
The same 16 effects each appear isolated, with direct dialogue, with one
6–25 ms reflection and with that reflection after 1% faster speech playback.
Both sources occupy the same left channel. Eight events are −4 dB and
eight −12 dB relative to speech. No stereo inference. Search all 18 dry
references at all valid lags using normalized correlation, require 0.45,
then fit an optional delayed copy via least squares if residual projection
reaches 8% of direct gain. Both thresholds fixed before scoring. Pass the
full 48 kHz residual through unchanged NeuralLab observer, mixture bound,
renderer and strict paired scoring, each control processed independently.

## Frozen result

[Full report](evidence/echo/report.json.gz). Each pair of counts gives
strict /16 and quiet strict /8. The same recordings recur across conditions.

| Condition | V2 | Bounded clean | Estimate | Speech-only reduction |
|---|---|---|---|---|
| Isolated | 16, 8 | 16, 8 | 16, 8 | silent input |
| Direct | 3, 1 | 15, 7 | 14, 6 | zero rendered control energy |
| Reflected | 5, 3 | 14, 6 | 15, 7 | 55.57 dB |
| Reflected, 1% faster | 6, 3 | 15, 7 | 6, 3 | 2.85 dB |

Direct and reflected pass the exploratory learnability gate with exact
bank coverage. All 16 direct cases selected a single tap and all 16
reflected cases two. Bounded clean is a reference, not a mathematical
maximum. The extra reflected pass (effect 6ee69fe7) crossed the 0.9
amplitude cutoff from 0.876 to 0.911 with the same zero lag.
The rate stress test fails, matching V2 on both strict and relaxed counts.
Nine of its 16 mixed inputs did not trigger subtraction.
No trained weights, no live bank access, no claim for unknown lines,
arbitrary room responses, real games or general speech extraction.
No music progression. If authorized for a later follow-up, test unknown
playback-rate alignment and missing-line rejection on fresh families
before considering any further use. Keep the present four rows frozen.

Panel SHA-256 `3c87bcd4de92c304ba5447bb2e97ef4f601d277e851d3af64ff1f741606ccd93`.
Estimated tactile PCM SHA-256
`d90ad7278986a80792f27d1216060b5b8649cbc56fd0a66ba95148b89568eb39`.
Recheck with `python -m unittest discover -s neural -p 'teacher_echo_test.py' -v`.
Both tests passed, including a missing-line numerical control.

## Bounded rate follow-up

Predeclared 99%, 100%, 101% grid. Normalize each resampled reference,
select the strongest absolute correlation across every line, lag and rate,
then apply the unchanged direct/echo fit and rejection threshold.
[Fresh inventory](evidence/echo/rate-manifest.jsonl.gz) additionally
excludes every earlier echo uploader and record. Four new speech families
remained. Each line appears once at −4 dB and once at −12 dB, using eight
distinct effects, all with reflection and exactly 1% faster playback.
Use the same environment and separate fresh paths.

```sh
python neural/teacher_echo.py --rate RATE_DATA
python neural/teacher_echo.py --rate RATE_DATA RATE_PANEL
python -m unittest discover -s neural -p 'teacher_echo_test.py' -v
```

[Measured NeuralLab evidence](evidence/echo/rate-report.json.gz). Search
retained 8/8 strict and 4/4 quiet, matching the bounded clean counts,
with 60.09 dB control suppression. V2 retained 2/8 and 0/4. Nominal-only
retained 0/8 and 0/4 with 4.78 dB suppression. All 16 independent mixture
and control inputs selected 101%. Removing the correct line (three wrong
lines left) returned all 16 waveforms exactly unchanged, as did an empty
bank. All three unit tests passed. The four families, exact excerpt bank
and on-grid speed are strong limitations. No safety claim for other banks,
off-grid rates, other processing or unknown dialogue. Offline only.
