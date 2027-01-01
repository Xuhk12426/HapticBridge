# Full trained N1/N2 causal streaming benchmark handoff (not executed)

The prior actual recorded-source timing audit used trained N1 alone. This separate research harness loads the selected exact independently evaluated N1 and N2 at 200 added updates and combines their unchanged causal stereo frequency U-Net heads in the actual cascade (N2 consumes actual estimated N1 residual). No optimizer, N3, model activation, product route, hardware, or production training. The two independent Phase1 gate results are recorded, not treated as integrated model quality.

Metadata-only actual validation **passed**: exact N1 evaluated200 checkpoint `d24c0d78005c8f817bc58df237bc7fedc08f1ab67c998d107b3f7d5a9cd180b9` (global 920), exact N2 evaluated200 `1a3ee0c0c99964ad4f01789c24e006d2452166865f677799aa0c335670a55590` (global 400); exact original source code, ordered five base index bytes, original dev frozen plan/actual latest evaluation coverage, renderer/Core/profile and strict state load across both heads. 164,172 parameters. No source decoded or trained forward performed by validate-only. Receipt SHA256 `b57a0e39860fe48526be2d28454b3357b8ce156adc4f6ee315dc9c0f0451a2c8`.

Five lightweight geometry tests passed: future perturbation of second frame cannot affect first output of nested two-head T1/T2 state; streamed irregular WOLA matches independent full sequence and source sum; 240-sample reblocking preserves absolute source timestamps after reset/gap and bounded tail backing storage; raw fallback is aligned and invalid/stale candidate blocks rejected; shared storage is accounted once; off-grid gap reset exactly preserves continuous reconstruction after rebuilt historical context, and prediction completion 1 ns after the scheduled selection due is rejected. Small random engineering fixture only, not trained separation evidence. A further 12-tick tiny random two-head actual renderer-pipe smoke test selected nine contiguous aligned blocks (one neural and eight raw fallback, three terminal tail discarded), exact independent file/pipe reference SHA `423fdfd63cdb0a3bd7cb7c798b1dc532e41d0d98234fad78e2cba05b49f97911`; no trained runtime/performance claim. Co-loaded random-fixture run rejected one scheduled-late prediction and blocked six startup-cold predictions; no trained latency claim.

## Benchmark after primary training frees CPU

Verified input-only preflight (no trained forward) `af277c929b070c132f55a9410308202d1c387194fa1ad2b5911055a246920df7`, exact local `trained-cascade-actual-input-preflight.json`: 135,120 samples (563 × 5 ms), 280 speech/music, 87 speech/effects and 107 music/effects active-overlap blocks; exact source/mix/targets and real context pinned before model outcomes. One actual locally acquired train-only three-source diagnostic scene (speech/music/effects with static stereo, fixed seed/index, 0.8 s causal context, 2 s scored scene, real 15 ms tail). No held-out source used and no claim of representative DnR or learned mixed-source quality. Verify mixture-sum and prefix invariance up to the exact 511-sample WOLA lookahead. Compare eager against full-sequence, compiled T1 and available T1/T2 counterbalanced callback service with identical input and exact output timestamps/flush. No additional future audio is buffered by available-hop batching.

Paced arms execute the same existing bounded queues and deterministic Playout ownership logic with real 240-sample capture timing and actual NeuralLab renderer pipe on selected neural or raw fallback. Worker gaps reset causal state without splicing pre-gap cache. The 240-sample capture grid is not always aligned to the 128-sample STFT grid: prepend only the unavailable fractional-grid prefix (<128 zero samples), discard it on output, and allow only aligned raw fallback until exact eight-hop cascade history plus WOLA prefix is restored from post-gap actual samples (six or seven 5 ms blocks depending on grid phase). No additional lookahead. Strict prediction completion is tested against the ORIGINAL scheduled selection due time even if consumer wakes late, not the delayed observed tick. Output timestamps are reblocked exactly and raw fallback checked against original timeline. Separate cold-start/gap and scheduled-late rejection counts are recorded. Queue capacities three each; report observed peak, input drops, unprocessed at stop, overflow, stale/invalid predictions, resets, neural/fallback counts, worker service/wake backlog and selection deadline misses. Report actual PCM conversion/IPC/renderer combined service plus scheduled first-sample-to-reply, not final device latency. The research producer uses a fixed synthetic capture schedule on actual recorded waveforms; no native capture, transport, physical actuator, or N3. Session end discards the fixed playout delay tail explicitly, while the unpaced full-sequence comparison verifies exact neural flush. Selected PCM pipe output is independently compared byte-for-byte with actual file reference renderer output. All timing excludes process initialization/warmup. Trace is compiled fixed-frame research path, deprecated upstream; no architecture adoption decision.

Run separately enabled allocation profiler for 16 warm callbacks, outside latency interval; report positive self-attributed PyTorch CPU memory event bytes/counts (not allocator-reserved RSS/Python/.NET allocations), actual unique persistent stream backing store, bounded waveform queue sizes and process peak RSS. Distinguish algorithmic WOLA future requirement from callback capture batching, compute, scheduling, queue, renderer/IPC and unmeasured physical transport latency.

Exact command from the prototype directory; only after verifying original active jobs are no longer using CPU. Without `--dedicated-cpu-confirmed` the benchmark refuses actual traced/inference work. Use `--validate-only` instead for read-only metadata checks.

```sh
BASE=<verified cloud workspace>
I="$BASE/handoff-input/expanded-first"
D="$BASE/handoff-input/dot-results"
R="$BASE/HapticBridge/tests/NeuralLab"
DOTNET_ROOT="$BASE/hb-dotnet-10.0.405" OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  "$BASE/hb-dot-venv/bin/python" audit_trained_cascade_streaming.py \
  --index "$I/dnr-speech.json" --index "$I/effects.json" \
  --index "$I/legacy.json" --index "$I/libri.json" --index "$I/music.json" \
  --n1-checkpoint "$D/expanded-phase1-n1/evaluated-000200.pt" \
  --n1-sha256 d24c0d78005c8f817bc58df237bc7fedc08f1ab67c998d107b3f7d5a9cd180b9 \
  --n1-dev-plan "$D/expanded-phase1-n1/dev-plan.json" \
  --n2-checkpoint "$D/expanded-phase1-n2/evaluated-000200.pt" \
  --n2-sha256 1a3ee0c0c99964ad4f01789c24e006d2452166865f677799aa0c335670a55590 \
  --n2-dev-plan "$D/expanded-phase1-n2/dev-plan.json" \
  --renderer-dll "$R/bin/Release/net10.0/NeuralLab.dll" \
  --renderer-profile "$R/static.json" --dotnet "$BASE/hb-dotnet-10.0.405/dotnet" \
  --receipt "$D/trained-cascade-stream-benchmark.json" \
  --input-preflight "$D/trained-cascade-actual-input-preflight.json" \
  --input-preflight-sha256 af277c929b070c132f55a9410308202d1c387194fa1ad2b5911055a246920df7 \
  --delay 3 --allocation-profile --dedicated-cpu-confirmed
```

Fixed delay 3 means 15 ms playout after capture, or 20 ms from first scheduled sample of a capture block to selection due, prior to renderer response. Optional delay 4 is separate 20 ms playout/25 ms capture+playout. Do not silently increase delay to pass acceptance. No actual trained cascade latency measurements exist yet; this is execution-ready handoff plus scoped mechanics validation, not product readiness.

Unpaced evidence is saved to a separate immutable stage receipt before profiling or paced arms. Each paced arm gets its own immutable stage checkpoint. A profiling or renderer arm failure preserves other verified results and produces nonzero completion status rather than claiming benchmark success. No architecture or training changes.

Independent adversarial review prompted actual corrections before trained benchmark: scheduled completion timestamp is enforced, and post-gap cold-state neural recovery is guarded. The subsequent grid-alignment correction prevents a nonmultiple 240/128 reset from permanently changing STFT phase. Tiny nested two-stage geometry passed continuous-reference parity after actual historical support resumes; full trained architecture timing remains unexecuted until dedicated CPU.

Final sanitized immutable source-only binding `TRAINED_CASCADE_STREAMING_BINDINGS.json` SHA256 `82a8549da7be16a0f527f4e6f4cf6ce606d5e6dfa5edd3bdddc664594e5b29dd`; private complete metadata/input binding archive SHA256 `16d7fb5611d8fcc21172381063ed00d1e664b699be97a150e12ea4c1d5af9f8c`. No generated audio file is stored in Git; deterministic regeneration must match both mixture and all target hashes.
