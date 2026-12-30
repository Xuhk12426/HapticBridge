# Experimental managed callsite context: actual stock Unity run

The same separately approved offline stock copy, prior genuine quicksave, official BepInEx installation and normal UI workload from [authored-slot experiment](unity-authored-slot-runtime.md) were reused. The older private research DLL alone was moved out of the copied plugin directory; no game/loader source, protected process, original stock installation or profile data was changed. New exact candidate source `92df46a3f0166e7a7f1268463d4f48e8e05a678d` compiled twice with the same Roslyn command from `build-authored-metadata-candidate.py`, both exit0, byte comparison exit0, SHA256 `b2678031afd4f63da978f3c43e257c87dca5210be855551c409d26c040635cea`. Exact ordinary symbol-off control compile exit0, SHA256 `634058a2b6bdf8eb3cc7b039a59e20421db4e5e6ed5e1d41edd625a6155114e5`, byte-identical to previous ordinary control and no authored metadata/callsite/queued-instance symbols. Actual stock metadata-only helper and controlled parser, claim/alias/conflict, callback guard, callsite selection/cap/unknown/timing tests exit0, [receipt](unity-authored-callsite-structural-proof.json) SHA256 `56a0e63c42717c7f9812d9769e8390092df5102b11951ef00a6864de96313f94`. No normal package created or activated.

First private run omitted all optional metadata/callsite variables. Second run supplied the four exact pinned metadata variables from previous experiment, plus `HB_UNITY_AUTHORED_CALLSITE=1`. Both had explicit raw diagnostic feed and no ownership nonce, isolated X/Pulse settings, normal game executable and all normal input. Both loaded actual QuickSave via UI, reached dungeon HUD, moved / jumped, opened the actual Pause menu, clicked Continue, moved/jumped again, then Exit Game → Yes. Same normal action sequence was used after game load: S 0.9s, A 0.6s, space 0.3s, D 0.6s, W 0.7s, Escape, then Continue, S 0.7s, A 0.5s, space 0.3s, Escape, Exit and confirmation. Actual visible positions differed, intro timing differed; whole-process resource comparisons are exploratory. Both actual normal exits 0. No model inference; no raw listening capture. 2,297 original/copied immutable files checked after; all hashes matched, private save and settings unchanged, original installed pinned adapter hash unchanged. Both teardown summaries settled without writer failure; no metadata unpatch error observed.

## Runtime results

| Metric | Disabled | Enabled |
|---|---:|---:|
| Actual raw accepted packets | 472 | 210 |
| Positive measured spectrum | 377 | 176 |
| Positive positioned | 250 | 131 |
| Unique positive IDs | 80 | 19 |
| Closed instances | 93/93 | 29/29 |
| Peak concurrent | 5 | 4 |
| Producer contention drops | 7 | 4 |
| Managed callsite samples | 0 | 19 |
| Exact positive decoded queued-ID joins | 0 | 17 |
| Sampled but no queued instance | 0 | 2 |
| Whole process elapsed seconds | 73.916 | 63.707 |
| CPU user + system seconds | 241.135 | 215.400 |
| Peak RSS KiB | 1270716 | 1245344 |

Independent `UnityAuthoredRawFeedCheck` using production decoder accepted both streams (exit0). For enabled callsite diagnostics, 17 of 19 exactly matched a *written and production-decoded*, positive, complete lifecycle by the same stable ID and nonzero queue instance. Those matched instances cover 58 positive packets. The other two had queue instance zero and were not credited. All raw categories remain Unknown; diagnostic context did not enter SourceHint or profiler. 3 actual nearest pinned MethodDef tokens, 6 distinct native source IDs and 9 distinct native clip IDs were observed. Positive matched owner metadata: ten player source, four enemy source, three UI source. This is measured source association, not class verification, semantic truth or proof of ultimate event origin. All 19 runtime-reported IL offsets were **0**, despite being inside method bodies. The real method token/frame is evidence; no instruction-precise callsite distinction, inlining coverage, or original async cause can be inferred. No natural Unknown/cap/conflict or reentrancy was observed in this short run; deterministic controls separately covered bounds and unavailable/invalid cases.

The 19 measured game-thread **diagnostic-work** durations (not whole `PlayOneShot` callback, and not the independent 5ms renderer interval): capture P50 0.3559 ms, P95/max 11.3055 ms; diagnostic work including numeric identity/logging P50 0.4334 ms, P95/max 11.4876 ms. At sample size 19, nearest-rank P95 equals maximum. The maximum capture was sample #4, not the very first sample, so no assumption of first-call JIT alone. This is a meaningful game-thread latency concern and no production suitability claim. `StackTrace` may internally walk deeper than the inspected 16 frames. No lowering of cap substitutes for addressing the expensive acquisition path; investigate an offline preverified call-edge and narrowly scoped context propagation approach before attempting a new candidate. Do not classify by method name alone.

The exact [compact receipt](unity-authored-callsite-runtime.json) includes private raw file hashes, callback timing numbers and matching counts, but no raw game data/audio, diagnostic labels, or independent panel truth. Physical output, full 3D accuracy, independent new game, real semantic profiling, production deployment and bit-exact listening audio remain unqualified.
