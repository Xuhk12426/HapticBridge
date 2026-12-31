# Bounded complex controlled-mechanics receipt

Independent research checkout: baseline `8afc126370f0c376522c2010b57c6d3d729f5947`; recovered comparator source tree at remote `bba6779790093699b9c66ade715485dc2026b9cb` (tree `f802344540a6ac87810c6b111633e92821e84f4b`).

Environment: cloud Linux, Python 3.12, pinned torch 2.14.1+cpu and NumPy 2.3.5; no GPU. Run single thread with `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 python -m unittest -v test_bounded_complex` from this directory. No external data, audio/music retrieval, model fitting, or deployment.

Observed run: 4 tests passed in 0.616 s, excluding interpreter startup.

| Controlled complex target (0.60 + 0.20j) | Absolute target error |
|---|---:|
| rho=0.0 | 0.333333333 |
| rho=0.25 | 0.0928414179 |
| rho=0.5 | 0 |
| rho=1.0 | 0 |

These values are from the recovered test fixture, not earlier lost-run data. They prove only that a particular target lies within the larger bounded complex representation but not the examined real-mask representation, not that the estimator can learn the correction from a mixture.

Additional measured assertions passed:
- exact spectral sum within floating tolerance and signed complex bounds at all four rho values;
- zero observed spectral input stays zero, even where hypothetical clean sources cancel; targets beyond the bound remain unrepresentable;
- rho=0 agrees with copied Direct baseline (rtol 1e-12, atol 1e-14);
- each trainable parameter tensor receives finite nonzero gradients, including all correction/logit output rows; imaginary DC/Nyquist degrees of freedom excluded;
- arbitrary chunking, reset and causal prefix equivalence; exactly absent channel remains zero; imaginary endpoints remain zero;
- actual normalized PCM overshoot of 2.1727922024257103 occurred in a constructed input despite bounded spectral correction; PCM16 checked conversion rejected it.

No semantic separation, quiet-effect retention, source-aware direction, streaming performance SLA, physical hardware, or production qualification is established. The existing direct real-mask baseline remains unchanged; this is not a Network 3 guard replacement. Representative rights-verified DnR acquisition and independent mixed-source evaluation remain required before any learned-quality claim.
