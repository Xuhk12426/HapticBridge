# Actual renderer and provider compatibility — mechanical only

Independent product branch unaffected. Research fixture generator produces deterministic nonmusical broadband bursts, signed S16LE 48 kHz stereo, 57,600 frames in 240 complete 5 ms blocks. No acquired audio, music, learned checkpoint or raw PCM committed. Stream packet timestamps were compensated offline; this is not a latency measurement or a live integration deployment.

Executed the existing actual NeuralLab reference command (shared SpatialEngine, Universal profile at identical diagnostic strength 0.35) on baseline, identity, silence, and two **untrained** separator effect branches. The identity input is byte identical to baseline. Both renderer outputs are also byte-identical SHA256 `e7f82a724486f11330507afd8ae89f3a54d5cca02554cabeeadf347b39cfe36b`. Silence output is all zero, SHA256 `2a589ae1f2fa2a6328223ff195a29c9244bec633dca49139f6f231e1d79c0eb2`. All five output lengths 230,400 bytes.

| Input | Output peak L/R (PCM16) | E active reports | F/G active reports |
|---|---:|---:|---:|
| Original baseline | 45 / 37 | 99 | 0 |
| Identity | 45 / 37 | 99 | 0 |
| Silence | 0 / 0 | 0 | 0 |
| Untrained cascade | 11 / 9 | 63 | 0 |
| Untrained direct | 15 / 12 | 73 | 0 |

Actual Java production finite playback/packet encoders exercised all 14 routes per stream (70 result rows, exit 0), simulated writer only. Legacy diagnostic filenames map `v2=baseline, clean=identity, dsp=silence, neural=cascade, v1=direct`; labels do **not** refer to different renderer generations. CSV preserves original executable output. Weak-signal quantization to zero in F/G occurred even for baseline. Earlier independent deterministic provider regression includes positive stronger signals. This test establishes transport shape/encoding compatibility and identity, not satisfactory F/G effect retention or physical fidelity. Both untrained outputs reduced energy; no conclusion about learned separation.

## Reproduction

From a fresh research checkout, build `tests/NeuralLab` in Release and use the CPU PyTorch environment from the scaffold README. Run:

```bash
set -e
# Select a NEW private directory, not inside the repository.
d=/tmp/hb-numeric-fixture
python neural/research/prototype/renderer_fixture.py "$d"
mkdir "$d/rendered" "$d/classes"
dotnet build tests/NeuralLab -c Release
for pair in 'baseline v2' 'identity clean' 'silence dsp' 'Cascade neural' 'Direct v1'; do
  set -- $pair
  dotnet tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll reference "$d/$1.pcm" "$d/rendered/$2.raw" tests/NeuralLab/static.json
done
cmp "$d/rendered/v2.raw" "$d/rendered/clean.raw"
javac --release 8 -encoding UTF-8 -d "$d/classes" $(find mobile/hypersense/src -name '*.java' ! -name SensaHdOutput.java ! -name HyperSenseOutput.java) mobile/tests/SpatialProviderAudit.java
java -cp "$d/classes" dev.kishilab.diagnostics.SpatialProviderAudit --neural "$d/rendered" > "$d/providers.csv"
```

Actual run reused the independently provenance-verified Stage 0 after-build NeuralLab, from unchanged relevant Core source. The signed fixture stream and reference input were sample-aligned; live scheduling, actual game output, precise spatial perceptual response, real hardware and expected learning quality all remain unverified.
