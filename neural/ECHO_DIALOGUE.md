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
