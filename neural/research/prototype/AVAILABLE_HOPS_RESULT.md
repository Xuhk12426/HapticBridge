# Already-available T=1/T=2 causal hop optimization

The 5 ms renderer callback is 240 input samples; the existing WOLA STFT
requires 128-sample hops. Most callbacks contain two complete, available
frames. There is no requirement to run two separate model calls or wait for
new audio: a causal T=2 forward over already-captured frames and the existing
persistent cache is equivalent to two T=1 forwards. This is a research-only
optimization of execution overhead, not architectural change or reduction
of the 511-sample maximum WOLA future input requirement.

`traced_available_hops.py` uses separate fixed T=1/T=2 traces, preserves the
original cache structure and validates input/state geometry. It stages at
most 640 samples (512+128); persistent analysis samples remain <512.
For long caller chunks it consumes bounded complete-frame groups without
copying the full chunk into the calculation buffer. The original sequential
WOLA synthesis accumulation, output timestamps, flush and reset semantics
remain unchanged. Temporary and persistent tensor sizes are bounded by
2-frame geometry (apart from unavoidable returned output proportional to
the caller input extent). This is **not** an allocation-free implementation.

Three numeric tests passed: future second-frame perturbations cannot change
the first spectral output; irregular, 0-length, and 4097-sample calls preserve
full sequence and timestamp parity; reset and shared-graph state isolation
passed. Tests use a small randomly initialized fixture only, not neural
learning evidence.

## Actual ordinary720 trained N1 A/B

Exact checkpoint SHA
`71f26da8aebdb044f33377169c723db3a3619c70afa9197a91a6fc16f57926f8`.
Same actual train-only speech/effects generated input in both arms: 2.155 s,
431 consecutive callbacks; one CPU thread, counterbalanced order on every
callback. Active unrelated training was co-loaded. Meta effect index grew
since the previous individual stream audit; this is a **fresh matched-input
A/B**, not a comparison across the prior receipt. No test assets or new
training. Full-sequence and live T1/T2 maximum absolute differences
5.9605e-8. Output timestamps and sample counts matched at every callback.

| Metric | T1 fixed graph | T1/T2 available |
|--|--:|--:|
| Median callback |2.675 ms|2.214 ms|
| P95 |4.356 ms|4.237 ms|
| P99 |8.421 ms|8.027 ms|
| Mean |2.851 ms|2.892 ms|
| Maximum |14.376 ms|202.575 ms|
| Service >5 ms |18/431|14/431|

T1/T2 had 54 one-hop calls and 379 two-hop calls (including terminal flush)
instead of 812 one-hop calls; measured staging never exceeded 640 samples.
Median improved 17.24%, P95 and P99 slightly improved, but mean did not
improve due to a severe 202.575 ms co-loaded outlier. This supports reduced
typical model-call overhead and exact causal geometry; it **does not**
establish a paced deadline, a 5 ms qualified full cascade, a calibrated
hardware latency, or renderer integration. The measured process peak RSS
707,020 KiB includes PyTorch, both traces, source data and full-sequence
reference, not dedicated steady-state model allocation. Need isolated
repetition, full actual N1/N2/N3 cascade, allocation and actual bounded queue
qualification before runtime adoption. No deployment changes.

Private reproducibility receipt SHA-256:
`02e1dc9a2776e309f3acedbb686f272832829150f9718f9ee93df329b75bfb32`.

```sh
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 python audit_available_hops.py \
  --index <speech-train-source-index> --index <actual-effects-index> \
  --checkpoint <exact-ordinary720.pt> --receipt <fresh-private-receipt.json>
```
