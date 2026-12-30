# Stage 0 runtime verification (2026-12-30)

Pass 1 implementation and Pass 3 corrected runtime regression now both executed through the actual deterministic renderer, after independent review raised cleanup and build-provenance issues. Final independent review of this runtime evidence remains pending; no Stage 1 acquisition/training yet. Stock-game worktree and running LLM remain separate. All 16 recorded commands exited 0; no failed test ignored.

## Exact tested inputs

Two separate clean detached source trees, .NET SDK 10.0.405.

| | Baseline | Candidate |
|---|---|---|
| Local commit | 4922dfab936696d8d2d8d163029e7b5e7e89bdb2 | 32f20c5e62a9e2f98a4674cbda3ef24c07f74c4c |
| Git tree | ec33f93dfe8f1f53f936f88aa805ef447ae2f158 | 8c853d025eba571e9a7a7eb8e1dd561c1051befa |
| Parent independently verified remote equivalent | 68841696780d5b5d21cc78864bdaa9a996854216 | cf457727fa5c5ce370a018a06bc8142f3ad739f3 |
| Actual adjacent Core SHA-256 | 643393f4d49bc2574ef75e8af5ccb966e632c89bbe3e6cc42252dfd9cc8080ad | f84640268970a499b5b167c4c6bd6ae4c7d0c8dd8c058022cfd9822d449c881d |

The actual CLI assemblies also differed; both independent Release builds had 0 warnings / 0 errors. The [summary](evidence/stage0-cleanup/summary.json) records complete CLI/Core digests, exact commands, exit codes and per-log SHA-256s. Source trees were clean before/after. The supplemental new adversarial test changes test-only code, not candidate Core; explicitly ran that helper against the same independently built DLLs after verifying the hashes again.

## Measured outcome

- Exact byte parity for reference, clip, profile-clip and semantic-reference output, both rich observations, both rich replays and all six ordinary/semantic guard outputs. Candidate direct vs rich replay maximum PCM difference **0**. Input digest unchanged; no model. Fine-band reset, authored cue ownership/discontinuity, native arbitration threshold and hold, and evidence alias rejection passed.
- The initial all-deficit guard input gave the same per-band and adjacent result, so added independent donor/recipient cases that actually distinguish all guard modes. Exact old/new guard bytes matched with distinct per-band/whole-bank/adjacent outputs. Adjacent mode allowed adjacent energy transfer but not a distant donor; no cross-grip transfer. This is guard-safety/parity, not a learned recovery or physical demonstration.
- SpatialLab actual candidate build 0 warnings/errors. Full-spectrum-audit and mixtures output numerical tables; verify passed 32 held-out directional/overlap/moving/high-detail/quiet/ambiguous/clipped controls and 18 expired-cue histories. Authorized-feed 9 PASS, corrective suite 8, discovery-contract 30, event phase/intensity and independent-amplitude controls passed.
- Transport audit active 32 emitters: 3232 receives, 0 rejects/drops/coalesces, 0 writer drops or gaps, 4 deferred audio/0 dropped; submit p50/p95/p99 208.5/665.1/3327.1 microseconds in this cloud. Not a native Windows or physical latency estimate.
- Actual Java digital provider script: 5 exported renderer fixtures × 14 E/F/G provider routes. Established high-band directional output and existing route encoding preserved by unchanged provider code; low-level quiet presence/air produced digital E peaks 53/36 but zero active reports for the tested F/G variants. Record this existing quiet threshold/encoding limitation rather than claiming physical response or 90% learned quiet recall. Actual actuator fidelity remains unverified.
- Pretrained D/M/E auditor synthetic arithmetic self-test passed (zero output on success); the 3-test provenance fixture passed. No pretrained weights, actual music/effects recordings, model inference, or training performed.

All exact logs are stored in [evidence/stage0-cleanup](evidence/stage0-cleanup/) with only absolute workspace path replaced by a placeholder. Manufactured test data is transient and not a corpus. Commands are directly reproducible with existing SDK/JDK17 and NumPy, using private HOME/XDG runtime and known cache and explicit source trees. See [NeuralLab README](../tests/NeuralLab/README.md) for invocation. Full portable Windows-targeted unsigned suite not run in this initial research CPU window; native Windows, physical controller and actual acoustic learned tests not claimed. No extra dependency, signing or release work.

## Qualification boundary

Stage 0 technical targeted regression evidence is PASS for the intended deterministic cleanup; final independent reviewer verified all 16 zero-exit receipts, stored and available original SHA-256/size, exact distinct source and actual adjacent Core assemblies, guard counterexamples and existing provider limits. Root verified remote evidence commit `34d0e65e0ac6b40ba096373a0f1d518f98a5aaf1` exactly identical to local `60c04643074145eaeff3064b73f4cea685c0f84e`, tree `325e12f76c4a805f85e895f3c1755be6c5fc887f`. **Stage 0 GO, scoped deterministic software cleanup only.** The later stock-game branch remains unchanged; Stage 1 rights/availability research may begin. No paid/data/license decision, DnR availability, physical fidelity or model quality inferred from these results.
