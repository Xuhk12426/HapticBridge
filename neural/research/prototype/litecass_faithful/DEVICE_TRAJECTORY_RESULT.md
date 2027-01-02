# Matched 25-update CPU/CUDA research result (2027-01-01)

**Both original equivalence gates failed. No canonical migration or product qualification.**

Canonical validated CPU cursor 1100 (SHA-256 `97b70d83d8935ec48712b602274402b13f49547df0237a03db0fc75afd753d7b`) remained immutable. The actual 25 matched disposable updates used exact original batch-2 order, input tensors, optimizer state, LiteCASS-K8 geometry, objective and LR schedule. Zero of 25 original strict steps passed, nine of 25 prospective steps passed. The first prospective failures occurred at update 1107 (gradient cosine), then 1115 (moments), 1118 (relative updates), 1121 (BN), and 1122 (output). All joint/role loss and integer Adam/BN counters passed; cumulative displacement comparisons also passed (overall .020503, N1 .016210, N2 .029842, limit .03). GPU mean update 0.424366 s versus CPU 2.86386 s, 6.75x including startup; peak CUDA memory 1.160 GB allocated, 1.273 GB reserved; laptop host guards passed. Private receipt SHA-256 `3c49ce6bd4427444d99b3536e52245991aeba69c0427cba1d30769111f4ae2ca`.

## Subsequent same-CPU DEV inspection (diagnostic only)

The qualifying evaluator remains fail-closed. Independently reviewed separate diagnostic evaluator from commit `5122c50e30bc5133375b9c9af07c7d41ad647328` passed all three focused tests and evaluated both endpoints on all 132 original DEV segments (12 scenes), same pinned CPU runtime, unchanged model, loss, and existing metric functions/perceptual scoring. No model update or held-test decode. Actual wall 383.278 s; aggregate/per-scene coverage and supports equal. The private full receipt SHA-256 is `de81a124f18848fea1e82ecbb93fe9a8d7728b4b6efd92a84777281605b17566`.

| Metric | CPU | CUDA (both evaluated on CPU) | Absolute comparison |
| --- | ---: | ---: | --- |
| Waveform L1 objective | 0.0338636332 | 0.0338430331 | PASS, 0.061% relative |
| SI-SDRi dialogue / music / SFX, dB | 2.75136 / 2.70641 / 2.58859 | 2.76164 / 2.71705 / 2.58787 | PASS, max .01064 dB |
| SFX ITD absolute error, us | 3059.8169 | 3089.3308 | FAIL, +29.5139 us vs 20.8 us |
| PESQ | 1.385995 | 1.406484 | FAIL two-sided, +.020489 improvement vs .01 |
| STOI | .75875787 | .75875816 | PASS |

Both aggregate-weighted and scene-macro SFX ITD margins failed; all other role measures passed (SDR max absolute difference .014353 dB, ILD .009059 dB, ICC .0006911). Largest paired per-scene difference: SDR .112809 dB, SI-SDR .081952 dB, ILD .060466 dB, ITD 352.273 us, ICC .004060; worst per-scene relative objective difference .4862%. Per-scene values are inspection data, not newly constructed gates.

## Independent interpretation and decision

Same-state prior diagnostic established native FP32/Adam arithmetic accounts for measured extreme coordinate deltas; different-state gradients after divergent updates are not same-state backend fidelity tests. This does not erase either failed gate. The absolute PESQ margin correctly fails despite improvement; spatial ITD genuinely worsened and must not be dismissed as harmless. ITD is a discrete cross-correlation argmax, but no evidence here establishes that ambiguity explains individual changes. Objective, separation, stereo-level and intelligibility differences are otherwise very small. No backend implementation defect was demonstrated.

Independent reviewer recommends any further GPU work only as a distinct, explicitly approved provisional research continuation, with unchanged training methodology, prospective one-sided useful-quality regression control, complete original validation, and rollback to the protected CPU checkpoint. No retrospective reclassification; no weakening of original acceptance requirements or production activation. The canonical CPU run was resumed from 1100 toward its next natural validated boundary (1200) independently while awaiting the user's separate provisional experiment decision.
