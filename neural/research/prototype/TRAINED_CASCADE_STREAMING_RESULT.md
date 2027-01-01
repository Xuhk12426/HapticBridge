# Full trained N1/N2 actual streaming benchmark: co-loaded NO-GO

**Executed architecture-only research benchmark**, not completion of the neural POC. Exact N1 evaluated200 (global 920) and N2 evaluated200 (global 400), 164,172 combined parameters; source-only pinned actual mixed stereo scene 2.815 s, 563 input blocks at 5 ms. The N2 head receives actual N1 residual. No N3 or product/device route. Exact final receipt SHA256 `3b402633602121ef217a6e292da51b9673a51119f9909ed8aab0a56975b85ee6`.

Although the benchmark was launched with the dedicated-CPU flag after the two original training runs, an unrelated 8-worker FSD selective acquisition/hash/WAV verification job remained active; its archive summary may have ended before graph tracing. **This is a co-loaded run**, not dedicated CPU evidence. No per-callback CPU-time/preemption instrumentation exists, and precise overlap with each measured arm is not established. The two paced arms executed sequentially in a fixed order. Do not interpret the available-hop arm's worse paced result as a fair isolated architectural regression.

## Actual causal/stream numerical checks

- Full cascade mixture consistency maximum absolute error: `8.94e-8`.
- Scored-prefix invariance with only the declared 511-sample WOLA future requirement: exact `0`.
- Full-sequence versus eager/T1/T1–T2 available-hop streaming, including flush: maximum absolute error `7.45e-8` each.
- Matched T1/T1–T2 live pair error: `5.96e-8`, identical timestamp/sample boundaries enforced by harness. Bounded analysis staging maximum 640 samples. Available graph calls 71 single-hop + 494 double-hop including flush (1,059 analysis hops in 565 graph calls).
- WOLA algorithmic future maximum 511 samples = 10.646 ms. Measured maximum oldest emitted sample age in already-received input with 240-sample callback batching 15.333 ms; newest 10.333 ms. Neither is compute, scheduling or end-device latency.
- Actual selected PCM pipe/file renderer equality was checked by the executing harness for both arms, separate result hashes in receipt. This independent receipt audit checked numerical/accounting records, not a rerender or new model inference.

## Unpaced service cost (wall clock, model + WOLA)

|Execution|Median ms|P95 ms|P99 ms|Mean ms|Callbacks >5 ms|Audio/service speed|
|---|---:|---:|---:|---:|---:|---:|
|Eager|5.416|9.564|14.361|6.469|333/563|0.773x|
|Fixed T1|5.161|11.306|22.092|7.121|305/563|0.702x|
|Available T1/T2|4.253|10.105|17.204|5.486|188/563|0.911x|

Matched T1/T2 order was counterbalanced each callback. Available-hop median 17.6% lower; median paired reduction 0.838 ms and faster in 415/563 paired callbacks. Most callbacks have two complete hops (492/563): their median T1 5.409 ms vs available 4.423 ms (P95 12.319 vs 10.256 ms). The 71 one-hop callbacks had medians 2.797 and 2.764 ms respectively. The batched graph reduces typical overhead, but does **not** establish sustained 5 ms service capacity.

Extreme outliers are real, not removed from acceptance. As sensitivity only, omitting the available arm's single >50 ms callback (303.621 ms) leaves mean **4.956 ms** and 187/562 callbacks >5 ms. Omitting T1's three >50 ms callbacks still leaves mean **6.008 ms** and 302/560 >5 ms. The observed problem is therefore not confined to occasional large scheduling stalls: regular measured service and tail latency also consume the budget. However, these are wall-clock costs and include preemption, so the intrinsic dedicated CPU model cost remains unresolved. Even the optimized sensitivity mean has essentially no headroom for capture, renderer, queue, other networks or jitter.

## Actual paced 5 ms capture/renderer pipeline

Fixed playout delay three blocks (15 ms after capture; first scheduled audio sample to selection due 20 ms). No increased delay. Three terminal blocks discarded explicitly per arm. Every selected index is contiguous and exactly `capture_index − 3`. Actual raw fallback was verified by the harness against the original matching input block. Independent raw-record audit verified all 563 capture due timestamps, all 560 selected timestamps, every reply-after-next-tick bit, scheduled first-sample latency arithmetic, worker capture chronology and reset counts. All produced reblocked predictions reconcile exactly; no hidden queue overflow, invalid/stale prediction or uncollected output.

|Measurement|Fixed T1|Available T1/T2|
|---|---:|---:|
|Accepted / completed input callbacks|302 / 299|242 / 241|
|Dropped input callbacks|261|321|
|Worker resets (incl. initial)|118|130|
|Longest consecutive processed input run|38|8|
|Reblocked candidate blocks|124|55|
|Startup / gap cold blocked|3 / 72|4 / 51|
|Scheduled-late candidate rejections|48|0|
|Selected neural / fallback|1 / 559|0 / 560|
|Worker service median / P95 ms|6.352 / 19.458|7.867 / 17.332|
|Worker start after capture median / P95 ms|19.124 / 67.667|24.862 / 50.356|
|Capture wake lateness median / P95 ms|0.183 / 89.927|0.350 / 396.264|
|Renderer conversion and actual pipe median / P95 ms|0.983 / 4.568|0.992 / 4.290|
|Renderer replies after scheduled next tick|152/560|216/560|
|Scheduled first sample → renderer reply median / P95 ms|22.516 / 115.459|23.555 / 421.848|
|Scheduled first sample → renderer reply >30 ms|102/560|154/560|

Critical interpretation: available T1/T2 posted **zero warm candidate blocks**; all 55 reblocked candidates were discarded during required startup/gap history recovery. Its zero scheduled-late rejection count is not evidence of acceptable deadlines. Queue saturation, capture catch-up bursts and resets (longest completed input run eight blocks) repeatedly prevented reconstruction of the real causal history. T1 produced 124 candidate blocks =75 cold +48 scheduled-late +1 accepted. The sole selected neural block (source index 239) completed only **0.039 ms before scheduled selection due** and got a renderer reply at 24.896 ms since first scheduled sample. This is a single observation, not reliable latency evidence.

Renderer conversion/pipe took >5 ms for 22 selected blocks in each arm, and the scheduler alone was already >5 ms late on 103 T1 /155 available selected blocks. Of the total deadline misses, 40 T1 /43 available had both capture wake lateness and renderer conversion/pipe each <=5 ms, illustrating additive producer/queue/consumer costs. Renderer reply includes actual software rendering and pipe overhead, not network or physical actuation. The mostly/all-fallback medians must not be reported as neural end-to-end latency. The 30 ms figure above is a diagnostic reference, not a new acceptance threshold.

## Allocation diagnostic (separate 16 callbacks)

|Metric|T1|Available T1/T2|
|---|---:|---:|
|Positive self-attributed PyTorch CPU memory bytes|53,497,840|37,333,344|
|Positive self memory events|3,482|2,010|
|Largest positive self event bytes|184,320|368,640|
|Max persistent unique stream tensor backing bytes|120,448|120,448|

Available-hop reduction 30.2% in positive attributed bytes, 42.3% in events; larger individual temporary event consistent with two-hop execution. These are profiler-attributed positive self events/bytes, not allocator calls or retained heap/RSS. Queue capacity three per direction, bounded waveform bytes 5,760 each, observed max input queue three. Full benchmark process peak 1,119,908 KiB includes both graphs, full-sequence reference, source buffers, profiler and PyTorch overhead, not isolated deployable incremental memory. No allocation-free or product hardware claim.

## Decision and concrete controlled repeat

Causal arithmetic and actual renderer pipeline geometry are verified on these scoped recorded sources. **Interactive deadline qualification NO-GO**, not a hardware rejection of the architecture and not proof that the available-hop path intrinsically performs worse. Both sustained service and severe co-loaded scheduling/backlog implicated; neither can be separated conclusively without isolated measurement.

1. Let active new N1 training/QA finish or checkpoint naturally; stop completed acquisition workers and wait for hash/decode/archive work, not just network bytes. Confirm no overlapping optimizer, source acquisition/decode, profiler, QA or model processes via actual job status and environment process/cgroup counters. Record effective CPU quota/affinity, CPU throttling, and run start/end times; do not assume the nine visible cores are nine usable CPUs.
2. Rerun precisely the same two checkpoint hashes and source-only preflight hashes, unchanged renderer/Core/profile and fixed delay three; do not use the new N1 weights, change the input, loosen thresholds, increase buffer or delay, or remove genuine stalls to improve result. Isolate allocation profiling into a separate measurement; it is not needed again to compare service.
3. Collect wall **and thread CPU-time** on the worker per callback to distinguish preempted wall time from actual CPU compute; measure capture poll/wake, conversion, IPC/render reply separately. Retain raw records and actual pipe/file equality. Run matched T1/T2 service as already implemented; repeat paced arms in both orders in independent fresh sessions to challenge order/load bias. Use same one-thread starting configuration and only consider additional measured thread configurations if effective CPU quota supports it.
4. Confirm actual steady worker service, queue/backlog, reset/warmup, fallback, deadline miss and scheduled completion metrics against original requirements. If dedicated repeat still fails, prioritize measured hot-path inference/WOLA/renderer scheduling bottlenecks and allocation reduction (no unqualified model activation or architecture replacement based on these co-loaded wall times). Full N1/N2/N3, product path, local CPU/transport and physical controller qualification are separate requirements.

No rerun or new inference occurred in this audit; no training, model quality or production gate changed.
