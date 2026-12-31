# N3 source/time supervisor: actual recording control

This is a separate, research-only representability and renderer falsification.
Three independently recorded train-split ESC-10 CC BY WAVs (five seconds,
44.1 kHz native mono) came from the authorized preliminary source manifest:
chainsaw 19898, clock tick 21935, rain 21189. Original recording attribution
and provenance: [19898](https://freesound.org/s/19898/),
[21935](https://freesound.org/s/21935/),
[21189](https://freesound.org/s/21189/), [ESC-10 dataset](https://github.com/karolpiczak/ESC-50#esc-10-dataset).
Exact manifest SHA-256 checks were applied before decode. No heldout validation
or test partition accessed. No new source download, source audio publication,
training or production activation. These are environmental/mechanical real
recordings, not actual game captures, nor native stereo. Opposing pan, motion,
one-second quiet rain placement and -20 dB rain attenuation are deliberately
controlled transformations. No per-source normalization. The common scale
needed for headroom was 1; no clipping or global gain change.

The two fixed-input target alternatives (retain both or reduce left source
to 0.1) are explicitly declared conditional references, not an instruction
to infer a uniquely correct policy from ambiguous identical audio. The
latter is a positive control for a legitimate aggregate pan reversal, not
a recommendation to attenuate this real recording in gameplay. Render
the selected aligned PCM sum directly through actual unchanged continuous
NeuralLab reference, not a sum of independently rendered effects. The
existing per-band guard is supplied exact privileged target evidence via
the separate NeuralN3Lab research CLI. Every full, omit, and isolated
reference starts with independent fresh state. No source IDs or target
evidence are assumed available to deployment. Old synthetic diagnostic tests
still pass; product renderer and guard unchanged.

| Controlled actual source case | Target digital pan | Guard pan | Guard/target total digital power |
|---|---:|---:|---:|
| Retain both + quiet | -0.846708 | -0.846708 | 1.000000 |
| Same input, justified left reduction | +0.930693 | +0.950043 | 0.171316 |
| Moving source retained | +0.429942 | +0.429942 | 1.000000 |

The guard equals the unchanged digital target byte-for-byte in both
retain-all cases (waveform relative MSE zero). For the conditional reduction
target the unmodified baseline pan remains -0.846708 and power is 14.3249
times target, while the guard produces the desired aggregate pan sign but
loses 82.87% of digital power. Correct direction alone fails. Quiet rain's
conditional target power is 71,150,418 PCM count² under this target and
the guard retains **0.02947%**, losing its detectable onset (reference
1680 ms using 1% of reference marginal power as diagnostic threshold;
this is not an acceptance or perceptual threshold). Preplacement marginal
power zero. Without the reduction, exact retained reference/guard
rain marginal onset both 1530 ms. The rain isolated target pan is +0.997662,
but its conditional nonlinear influence pan under the retain-all mixture is
-0.506226. This is why a renderer leave-one-source-out sign is not an
isolated source direction or an additive recovered output.

Direct source/time selective gain in available aligned isolated source
evidence can realize a justified aggregate direction change while keeping
the quiet source unchanged at the PCM/reference level. The privileged
exact source sum is only an oracle demonstrating feasibility: current
aggregate separated FX does not supply all independent source instances or
the justified target gains. A single per-band common gain cannot generally
replace that source-selective operation without discarding weak concurrent
effects. Conversely, a forced global pan equality would reject the positive
control. Keep the corrected per-band guard as a baseline, not the final
enhancement mapping. Use source/time counterfactual supervision on trustworthy
aligned sources; evaluate per-source reference, temporal timing, total
digital output and conditional influence separately, not aggregate pan alone.
The next substantive learned experiment depends on reliable independently
supported source/target supervision and trustworthy separated source evidence
(or a demonstrably sufficient audio-only learned representation), as well as
grounded texture/actuator scaling. No separate renderer, no arbitrary gain
changes in production, no proof of learned Network 3 physical or stereo
generalization.

Exact scalar [receipt](n3_real_source_oracle_receipt.json), source-only
script n3_real_source_oracle.py. Actual renderer and guard both use the existing
Universal profile at strength .35. The optional research CLI rejects malformed
PCM, mismatched inputs, and output overwrite. No temporary audio retained
after successful execution. Full pipeline reproduction, using privately
supplied authorized manifest root and existing .NET 10:

    dotnet build tests/NeuralLab -c Release
    dotnet build tests/NeuralN3Lab -c Release
    python neural/research/prototype/n3_real_source_oracle.py --manifest PRIVATE_MANIFEST --root PRIVATE_SOURCE_ROOT --output PRIVATE_NEW_OUTPUT --dotnet dotnet --renderer tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll --guard tests/NeuralN3Lab/bin/Release/net10.0/NeuralN3Lab.dll --profile tests/NeuralLab/static.json

The source Time loss and separate paired texture results are linked from
[cluster_texture_pilot](../cluster_texture_pilot/README.md). Keep this
bounded N3 research arm separate from the active separation curriculum.
