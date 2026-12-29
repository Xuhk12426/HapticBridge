# Bounded direct tactile probe at 1b3fd6859aa611b817324d878118f8d679600428

Reject both checkpoints. No training campaign or deployment recommended. Private cloud diagnostics only. No hardware or timing qualification. Dot's independent panel was left untouched.

## Independent inference

Run from repository checkout with the original dependencies. Use a fresh output path. IN.pcm is the mixture only, S16LE interleaved L/R 48 kHz, pre-bandlimited below 8 kHz. OBS.ev is its NeuralLab semantic-observe stream (128 float64 LE values per 240-sample stereo hop). Each independent clip is exactly 160 hops. For a 100-hop clip use tactile-observe/render and --hops 100. OUTPUT.ev is pre-bound predicted evidence and must go through the production guard with OBS.ev. Optional roles are f32 LE [clip,hop,L/R,physical/dialogue/music]. Missing/invalid clip lengths fail. No clean inputs or training files required.

```bash
P=../hb-next-env/bin/python
O=../hb-mix-out
export PATH="$PWD/../hb-mixed-sdk:$PATH" HB_DOTNET="$PWD/../hb-mixed-sdk/dotnet"
L=tests/NeuralLab
DLL="$L/bin/Release/net10.0/NeuralLab.dll"
dotnet "$DLL" semantic-observe IN.pcm OBS.ev "$L/static.json"
"$P" -B neural/mixed_infer.py "$O/paired/checkpoint.pt" IN.pcm OBS.ev OUTPUT.ev --hops 160 --roles ROLES.f32
dotnet "$DLL" semantic-render OUTPUT.ev OBS.ev OUT.raw "$L/static.json"
```

Use prototype instead of paired to test the first checkpoint. For other hop counts up to 160, preserve matching observer and renderer resets. No streaming API. Clip-start history is zero. Training uses 16 kHz fixture signals, inference takes every third sample of their bandwidth-limited 48 kHz version. The live unscreened 48 kHz stream would need causal anti-aliasing and deployment qualification. Both use the same causal 43 features and 72 V2 level, innovation and flux features. Two per-grip predictions estimate the 18 levels and 18 attacks conditioned on independent role probabilities. Pan, correlation and timing are from observation. Aggregate flux is the Euclidean norm of predicted per-side rises, appropriate to mono or duplicated mono in this experiment. No general stereo claim.

## Reproduction

Cloud Linux x64, Python 3.12.16 with Torch 2.7.1+cpu, scipy 1.18.1, soundfile 0.14.0 and numpy 2.6.0. .NET 10.0.405. Set P and PATH/HB_DOTNET as above. Use audited local roots. Base corpus is pinned to the checked-in compressed metadata. Expanded corpus is pinned by path-independent identities, split, attribution, licenses and fingerprints in mixed_continue.py, produced by Dot's final_acquire.py audit. No test assets used. Voice/effect component, hash and fingerprint overlap checks run before fitting. No raw media or weights in the patch.

```bash
set -e
export DOTNET_PROCESSOR_COUNT=1 DOTNET_CLI_TELEMETRY_OPTOUT=1
dotnet build tests/NeuralLab -c Release -m:1
D=../hb-next-data
M=../hb-next-combined/manifest.jsonl
R=../hb-mixed-reproduction
mkdir "$R"
"$P" -B neural/mixed.py train "$D" "$R/prototype"
"$P" -B neural/mixed.py evaluate "$D" "$R/prototype"
"$P" -B neural/mixed_continue.py "$M" "$R/prototype" "$R/paired"
"$P" -B neural/mixed_replay.py "$D" "$M" "$O/legacy/diagnostic" "$R/prototype" "$R/paired"
```

The historical fixture is already present. To regenerate only if absent use the existing hash-pinned CC0 Kenney mirror and held-out LibriSpeech records following ATTAINABLE.md. The original Kenney ZIP was unavailable for a mirror byte comparison.

```bash
mkdir "$O/legacy"
cp "$M" "$O/legacy/manifest.jsonl"
"$P" -B -c 'import sys; sys.path.insert(0,"neural"); import foundation; foundation.validation(foundation.Path("../hb-mix-out/legacy").resolve())'
```

## Results

One CPU thread, 24,727 parameters, seed 9138, 1,500 updates. 2,560 scenes from 464 of 479 train recordings with 37,966 simultaneous frames. Isolated anchors, then pairs, then weaker and three-role scenes. Hard-negative replay samples the worst quartile of recent nuisance energy leaks. No physical penalty on a co-occurring positive label. On receipt of the expanded audit, continued the same weights for 450 updates with a fresh optimizer, seed 6204, 640 matched mix, physical-only and nuisance-only triplets, explicit contrast and relative amplitude objectives. 22 ambiguous isolated percussion recordings excluded. Additional music holdout scored separately. Training curves and hashes in each train.json. Updates and augmentation changed together so the incremental result cannot be attributed solely to the data. The paired probe used the earlier development results to diagnose failure. No test qualification.

| production renderer | normal kept /43 | quiet kept /28 | dialogue/music dB | old same-side /29 | strict /24 |
|---|---:|---:|---:|---:|---:|
| historical combined hard |41|27|4.05 / 2.55|unavailable|unavailable|
| historical learned direct |unavailable|unavailable|unavailable|7|0|
| V2 |43|28|0 / 0|6|1|
| prototype direct |11|13|13.17 / 7.87|2|0|
| paired direct |14|27|9.88 / 9.03|0|0|
| paired classifier hard |36|27|6.44 / 3.38|9|0|
| clean-informed direct | | | |29|24|

Normal and -20 dB quiet isolated PCM hashes match combined-render and combined-render-quiet. Retained means 90–110% RMS, cosine >=.8 and onset within 5 ms. 15/43 quiet physical references excluded below measurability. Dialogue and music dB pool squared energies on 36 and 7 matched negatives. Additional apache-tomcat single music track gave 7.26 and 8.57 dB separately. Paired direct kept 10/34 Minetest and 4/9 SuperTux. Varied panel kept 9/43 with 14.40/13.87 dB attenuation. Worst matched normal suppression was 0.19 dB dialogue and 0.24 dB music.

On the same 28 physical clips measurable at both levels, the paired checkpoint kept 3 at normal and 27 at quiet. Median output/reference amplitude changed from .642 to 1.000. On the corresponding common 11 dialogue and 5 music controls the medians changed from .344 to .967 and .291 to .991 respectively. This is consistent with a level shortcut. Physical activity in the first 10 ms was predicted on 30/36 normal dialogue and 5/7 music cases. Matched frame precision/recall was .692/.979 physical, .714/.860 dialogue and .216/.961 music. Physical first onset within 5 ms on 39/43 classifier cases yet the actual rendered attack score was 84/111, 25 without a crossing.

Mixed validation uses 43 unseen physical clips per condition with longer 3.5 kHz matched beds on the same hard-panned side. Quiet physical peak .14, normal .38, bed .55. Event-level collision requires a common fine observer bin >=25% of both respective strongest fine RMS values, plus a bed at least twice as loud in that 5 ms hop. This tests overlap in supported bands, without claiming identical spectra. Every clean attack is measured against the corresponding nuisance-only output, requiring correct side, threshold contrast, local segment RMS and ±5 ms timing. Cases, exclusions, epochs with no lag, stricter local positive contrast, background output, opposite-grip energy and paired null checks are retained in JSON. Multiple attacks per recording are correlated. Amplitude contrast is an envelope difference, not a separated waveform.

| quiet collision | speech /99 | music /92 |
|---|---:|---:|
| clean-informed |97|90|
| V2 |23|11|
| prototype |2|7|
| paired |0|7|

On all 132 quiet crossings per nuisance, paired scored 5 and 11. The stricter subsets above had 94 and 81 missing crossings. Mixed physical precision/recall was .428/.350 and .460/.526, first onset correct 1/43 and 2/43. Paired background-only attenuation was 14.51 and 16.72 dB. Normal overlap detection was 1/106 and 6/106. The historical fixture reference and both input hashes match, with 0.14% mean paired contrast amplitude for the continuation. Reproducing V2 6/29 and oracle 29/29 excludes gross fixture alignment failure. The independent role and tactile heads lose weak incremental evidence despite training contrast error dropping to .772. A follow-up should first decouple absolute level from role by matching local effect, nuisance and additive residual levels across counterfactual pairs and checking the same recordings under a common gain sweep. No further steps justified on this calibration.

Evidence in prototype/metrics.json and prototype/replay.json, paired/replay.json and both train.json files. Smoke tested mixed_infer.py on two 100-hop clips through tactile-observe and tactile-render. No provider changes, hardware test, listening changes, production training, commit or push.

