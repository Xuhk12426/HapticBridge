# Actual analytic mask representability: source-derived finite range

The frozen32 actual moderate train cases and exact production renderer
profile are unchanged. Actual mixture is float32 source sum before double
analysis, exact nonzero-bin ratio (no epsilon silently changing a nonzero
bin); fixed real DC/Nyquist and shared adjacent real edge constraint
compared against independent real Nyquist and direct clean spectrum.
No optimizer or learned inference, no development/test source reads.
The historical same-panel ±0.353553 signed oracle is reused exactly.

Source-only design frozen before renderer scoring SHA336efa9ad6d193384eb4b92d07b93a8ef32f2f9c57abc8eb406ba09cb6caf198.
1,167,808 scored complex bins incl duplicate mono channels; no exact zero
or <=1e-20 squared mixture magnitude. Destructive amplitude cancellation
ratio |X|/(|D|+|F|) <=.1 in 7,878 bins/.469% clean FX spectral power,
<=.5 in102,330 bins/10.389%. Existing signed range excludes ideal mask
in14.92% bins and21.38% clean FX spectral power (13.54% in0–375Hz,
31.45% in375–820Hz,18.62% above820Hz). Required correction expansion
r*=max(0,-Re,Re-1,|Im|) under tied closure; actual clean FX energy-weighted
q97.5=1.77458016045, q99=2.78707927589, finite observed maximum749.25.
These are source-derived privileged counterfactuals, not deployed gain
settings. Extreme ratios may correspond to cancellation of real sources.

| Actual train renderer variant | Strict active | Quiet | Onsets | E / clean |
|---|---:|---:|---:|---:|
| Legacy bounded tied |436/802|117/213|44/65|.946|
| q97.5 finite tied |740/802|193/213|63/65|.9922|
| q99 finite tied |764/802|202/213|64/65|.9988|
| Unbounded tied |802/802|213/213|65/65|1|
| Unbounded independent Nyquist |802/802|213/213|65/65|1|
| Direct clean spectrum |802/802|213/213|65/65|1|

All 32 outputs across all variants are PCM legal, actual production
reference file/pipe byte parity14 streams. q97.5 mean FX WOLA error
.001116, q99 .000415 vs legacy .02602. q97.5 family-macro strict92.49%,
quiet89.99%; q99 95.35%,94.51%; individual family2 remains61/83 strict,
16/21 quiet even q99. Tied Nyquist unbounded WOLA ~1.1e-11, not a material
edge issue here. Exact cancellation cannot generally be estimated from a
mixture in actual gameplay; no claim otherwise.

**New actual evidence:** narrow existing mask closure is a material
representational limit. A finite source-derived bound can permit 90/90
on the actual train oracle, unlike the old projection and both 24-step
bounded optimization objectives. It does not imply the learned models can
estimate those masks, transfer them to unseen mixtures, handle N2/N3, preserve
stereo, or qualify POC. Next scoped controlled test may add a small
zero-initialized bounded correction on existing U-Net decoder output,
maintaining inherited outputs, shared Adam state, unchanged short context,
exact same inputs/training budget, matched extra parameter count and
initial slope where possible; actual independent fresh-source evaluation,
original PCM safety and acceptance. No unbounded runtime mask, arbitrary
amplification, global pan restriction or production change. No release.
