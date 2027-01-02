# Actual provisional RTX2080 experiment: 1200→1320

**NO-GO for GPU candidate adoption. Rollback to canonical CPU1320; no change to earlier failed gates or production acceptance.**

The user approved only this bounded local provisional research study. Exact original validated CPU1200 source `5c7c3e4f867ddd019b9c75b5fbc662df7c927f223930f47072554a949b89d285` remains immutable. First next batch 294/620 at epoch3 within210 reproduced bit-identically across native Windows and cloud, and the provisional initialization preserved numerical model/Adam/history/RNG and complete source validation. Prior failed strict/trajectory/DEV records are unchanged. Separate prospective protocol (f8139e2) and explicit authorization SHA `af244a9befb94dc5cc54bb61eed612c319eae206414422169ab29c01969df00d` bounded both arms to exactly 120 optimizer updates at identical training exposure, configuration, order and schedule.

Actual native RTX2080: completed 120 updates to cursor1320, epoch4.0, pending original validation, 186.09 s monitored wall including preparation/decoding/checkpoints (0.645 updates/s), actual max memory 1348 MiB, max 52 C, average GPU sampled utilization 11.35% and max38%, min available host memory 2.760 GB/max load83%, no guard abort, no extra updates. High overhead/underutilization warrants focused performance profiling before any future separately authorized implementation changes, not speculative changes to training batch or method. CPU matched training 474.285 s before validation, ~2.55x wall rate ratio despite conservative scope. Native pending candidate SHA `4e5a36b69214b10f4ad984fa0aa556a95f802ee48022cf2417561220892fc0d7`; host receipt SHA `06c861a1c098cd435234a5c031e099ad7c8b1aeaca3592efdce8a7694f150850`. CPU canonical fully validated checkpoint SHA `0c2e136971d1916e4520145be9c1de51985ebc2dac1a462820f2e85a36f878a6` and original validation receipt `59824381b919a64d3a939e3100c36d1fb3215a6670cb8a7b88c72d5461c427ae` independently preserved.

## Matched complete DEV results

Both actual endpoints evaluated on the same pinned CPU runtime using original metric functions and full 132 segments/12 scenes. Exact roles, per-scene and speech support (260 channels, four silent) match; held test sealed. GPU validation SHA `3b2c127aae21a063334c7d975f4860fc23f6f3be24b9bdff5e07fc5afa68d91d`; matched comparison SHA `b8b1557e8d5b3b02e0247abb1b9e091e16670a2ae7cae6f9f2a692017823a1cf`. Full receipts private.

| Metric | CPU1320 | GPU1320 | Prospective comparison |
|---|---:|---:|---|
| Waveform L1 | .0311090407 | .0312618482 | PASS, adverse .000152807 < .000155545 |
| SI-SDRi speech / music / SFX (dB) | 3.11387 / 3.49481 / 3.04336 | 3.04945 / 3.40872 / 3.03824 | PASS, all within .1 dB |
| Music ICC absolute error | .43561218 | .44438759 | FAIL, adverse .00877541 > .005 |
| Music ITD absolute error (us) | 3014.5202 | 2947.4432 | PASS, improvement 67.0770 |
| SFX ITD absolute error (us) | 2926.7677 | 2926.7677 | PASS |
| PESQ | 1.3889241 | 1.3884825 | PASS |
| STOI | .7573151 | .7569811 | PASS |

Music ICC fails both segment-weighted and scene-macro gates. All other preregistered one-sided aggregate checks pass. No two-sided failure is reclassified. Independent review found a coherent adverse spatial pattern: eight of 12 scenes exceed the .005 music ICC margin (max adverse .0343545); one music ITD per-scene adverse delta 755.68 us despite aggregate improvement; seven of 12 scenes have loss adverse beyond the illustrative per-scene margin, max music SI-SDRi adverse .3074 dB. SFX aggregate and per-scene margins pass, but that is not proof of actual quiet/tactile retention. Both branches learned from source1200: CPU L1 improves 1.75%, GPU 1.27%; music SI-SDRi improves, speech/SFX regress relative to source. Music ICC worsens even on CPU (.039945) and GPU worsens .048721. Early learning remains mixed, not convergence. No GPU backend implementation defect demonstrated.

Original independent CPU1320 validation PESQ 1.3999017 differs from identical-checkpoint captured matched DEV 1.3889241, although other exact metrics agree. This is an unresolved metric repeatability/capture concern; both matched arms use same evaluation methodology, PESQ comparison passes, and music ICC result unaffected. A focused later no-training diagnostic on fixed prediction/reference arrays can compare batch vs per-channel/per-example invocation, repetition and order, without held test or changing prior gates. Do not delay continuation or reclassify result on account of this issue.

Independent decision: **rollback** as prospectively authorized; no automatic continuation of GPU branch or adoption. Preserve both endpoints and all receipts. The validated CPU1320 canonical run resumed immediately with original Adam, schedule, input and architecture toward epoch5 (1650 updates). No production training, activation, release or full representative POC claim.
