# Actual-source N1 compiled-streaming checkpoint (research only)

Exact trained ordinary720 N1 parent SHA-256
`71f26da8aebdb044f33377169c723db3a3619c70afa9197a91a6fc16f57926f8`,
82,086 parameters. No weight changes or new training. Generated one 2.155 s
train-only scene from legitimate already acquired speech and physical-effect
source recordings using the variable-length indexed generator (640 ms
context, 1.5 s scored span, 15 ms real tail), exact source identities and
input index hashes retained in private receipt. No held-out recordings read.
431 successive 240-sample callbacks, one CPU thread, 9 reported CPU-affinity
slots; cgroup CPU quota file was unavailable. First attempted receipt
writer failed on that unavailable file; corrected and reran without changing
the model, inputs or benchmark itself. Acquisition activity was concurrent,
so jitter is genuine shared-environment evidence, not a dedicated-device
benchmark.

| Execution | Median callback ms | P95 ms | P99 ms | Service >5 ms | Audio/service real-time factor |
|---|---:|---:|---:|---:|---:|
| Eager Stream |3.610|18.912|47.714|153/431|0.658x|
| Fixed-hop traced Stream |2.245|6.428|16.945|38/431|1.718x|
| Paced traced Stream |2.571|9.338|23.053|79/431|1.060x|

The traced fixed-frame graph uses the existing `TracedHop`, no architecture
change. Every eager/traced/paced aligned sample matched the independent
full-sequence reference to 2.794e-9 maximum absolute PCM difference. Eager
and traced per-callback output boundaries also matched exactly. Compile
cost 2.041 s; full sequence 1.293 s. The paced arm completed 369/431
callbacks past the next nominal 5 ms due time; accumulated completion
lateness median 38.76 ms, P95 488.70 ms, worst 540.30 ms. It did not meet
interactive deadlines. Service cost, scheduling backlog, and algorithmic
delay are separate: the fixed 512-point WOLA frame has a maximum 511-sample
(10.646 ms) future input requirement; 240-sample callback batching resulted
in max 15.333 ms of already-received input after the oldest emitted sample.
Neither includes renderer, transport, controller, audio capture, or physical
actuation latency.

An 80-round-trip separate process **loopback** 1,920-byte PCM exchange
(median 0.0167 ms, P95 0.0797 ms, maximum 2.0097 ms) is a transport
microbenchmark, not actual renderer or Windows IPC. Process peak RSS
724,340 KiB includes PyTorch, full sequence, decoder, model and traced
graph; not incremental per-model memory or a steady-state allocation
profile. The traced graph gave useful scoped CPU overhead reductions but
fixed-frame tracing is deprecated upstream and neither N1 alone nor
the tested shared execution environment establishes final pipeline latency.
No production activation/IPC/provider/hardware qualification.

Private receipt SHA-256:
`b1f59e0a118cbcbd69eedb8ec37d877b6d7234dd6af27fd004768d724ec7fdea`.
Reproduction (paths are local private acquisition/checkpoint inputs):

```sh
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 python audit_actual_streaming.py \
  --index <original-libristem-index> --index <effects-meta-index> \
  --checkpoint <exact-ordinary720.pt> --receipt <fresh-private-result.json>
```

Next: run the same measured stream arm on an independently qualified full
cascade including N3, isolate acquisition contention, and compare a real
bounded-queue renderer/provider integration using the existing hardware
protocol. Do not infer 5 ms service success from median or aggregate
throughput.
