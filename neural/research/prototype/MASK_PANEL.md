# Clean-informed mask checks on the frozen speech and effects panel

**Decision.** Restore a signed real correction as well as an imaginary one.
With absent music constrained to zero, the corrected head recovers 133/196
strict quiet renderer blocks. The current imaginary-only correction recovers
98/196. Jointly supervise the intermediate residual and the absent source.
A better effects-only score can conceal a large false music estimate.

| Privileged projection | −18 dB /45 | −12 dB /61 | −6 dB /90 | All /196 | Mean relative FX waveform error |
|---|---:|---:|---:|---:|---:|
| Mixture through V2 | 1 | 1 | 7 | 9 | 3.917 |
| Historical real | 3 | 9 | 24 | 36 | .341 |
| Historical bounded signed | 24 | 41 | 68 | 133 | .116 |
| Subband real | 3 | 9 | 24 | 36 | .341 |
| Current cascade or direct, music absent | 10 | 27 | 61 | 98 | .169 |
| Current direct, unconstrained music | 12 | 34 | 65 | 111 | .159 |
| Current cascade, unconstrained music | 24 | 51 | 75 | 150 | .101 |
| Signed subband cascade, music absent | 24 | 41 | 68 | 133 | .116 |

[Receipt with per-pair results](MASK_PANEL_RECEIPT.json). The frozen
validation panel requested 24 fixed DX+FX crop pairs at each level.
7, 10 and 15 were gain-feasible, respectively. Clean-only support follows
the historical 5 ms digital RMS threshold and acoustic quiet criteria.
A strict block requires a stereo RMS vector error at most 10% of the
reference norm. The three historical totals and each stratum reproduced.
The same 12 validation FX recordings can recur across levels. These are
dependent, matched-mono observations. No training, blind evaluation,
model activation, spatial fidelity or perceptual qualification.

## What the parameterization can express

Let X be the observed spectrum, D the dialogue mask and M the music mask
on the actual residual. The FX multiplier is (1−D)(1−M). A non-silent
residual with zero music requires M=0. Then the complex cascade permits
a real part in [0,1] and an imaginary part in [−.5,.5]. The direct head
can realize the same values with opposite dialogue and FX imaginary
components and zero music. Endpoints of sigmoid, softmax and tanh are
limiting values. Finite logits in the tests approximate them to tolerance.
The script uses the closure, real DC and Nyquist, and the required shared
real value for the two highest bins. The shared value minimizes combined
squared spectral error, weighted by observed energy. Silent observed bins
remain silent.

With music free, direct centering of three bounded imaginary values extends
the FX range to [−2/3,2/3]. For desired FX imaginary value b choose raw
imaginary components (−.75b,−.75b,.75b) before mean subtraction. The
cascade instead admits a product of two complex rectangles. As a simple
counterexample, two purely imaginary residual multipliers i√.2 yield
−.2 at an interior bin. This necessarily reallocates energy to music.
The constructive search alternates four constrained least-squares updates
from three starts and retains the better of these and the music-absent
solution per bin, jointly for the tied top pair. No global optimum claimed.
In that construction the per-pair false music to clean FX RMS ratio
averaged **1.437** over the full crops including context and guard. This
ratio depends on the particular factorization. Neither score is a bound
on nonlinear rendered fidelity.

The proposed signed head adds (.5/√2) times tanh of separate real and
imaginary logits to a sigmoid base. Its residual permits real values
[−.354,1.354] and imaginary [−.354,.354], rounded. This recovers the
historical projection under the new Nyquist tie. All estimates use the
clean target as privileged information with unconstrained per-frame logits.
No evidence here establishes capacity, optimization or generalization.

## Reproduce

Build the research NeuralLab CLI including reference-pipe. Set PATH for
dotnet and PYTHONPATH for the CPU torch environment. Run from this folder.

```bash
python -m unittest test_mask_panel -v
lab=../../../tests/NeuralLab
python mask_panel.py /tmp/panel "$lab/bin/Release/net10.0/NeuralLab.dll" "$lab/static.json" > /tmp/mask-panel.json
```

The pipe first checks 480 blocks byte-for-byte against fresh reference
file renders across two resets. The tests inject logits into the real
subband output convolutions and check decoded FX and mixture conservation.
They also exercise impossible cancellation recovery, a negative product,
and the Nyquist tie. All three tests passed.
