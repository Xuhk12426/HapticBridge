# Independent provisional GPU learner — actual progress at updates 1400 and 1500

User explicitly prioritized sustained GPU learning (not canonical adoption) after earlier comparison failures. Exact validated canonical CPU1320 source and verified native bit-identical first input, model and Adam state, unchanged original method. Bounded three additional actual epochs to2310, original validation cadence and final product criteria; prior failed gates remain recorded. See GPU_INDEPENDENT_LEARNER_1320_2310.md for prospective scope.

| GPU updates | Waveform L1 | SI-SDRi dialogue / music / SFX (dB) | Music ICC error |
| ---: | ---: | --- | ---: |
| 1320 source | .03110904 | 3.11387 / 3.49481 / 3.04336 | .43561218 |
| 1400 | .02998982 | 3.91609 / 4.10391 / 3.46163 | .35797127 |
| 1500 | .03033569 | 3.92166 / 3.74921 / 3.54032 | .36423812 |

Actual complete original CPU DEV, same 132 segments and 12 scenes, no held test. Intermediate music and aggregate loss variation mirrors original CPU learning, while all three role separation gains and music coherence improve relative to source. CPU1400 music ICC .357704 and GPU .357971, difference about .000267, much smaller than previous provisional comparison; SFX ITD GPU1400 is 2811.08us vs CPU2891.89us. CPU1500/gpu1500 separation difference <.012dB in SI-SDRi for each role. No evidence yet of persistent GPU degradation or a GPU-specific numerical instability; short experiments do not guarantee equivalent final quality. Actual quiet/renderer acceptance remains unqualified.

Private validated GPU1400 SHA `751cde0e8994ab678eda14cfe7c7330816b639f4432d54e3c35a93d93faf59c7`, original DEV receipt `60c93d7bdb402ad4ac13f3e70c1d4fdc19018eec78cfbe1d0b527f5d0dde9ff8`; 80 updates in 101.87s including prep/checkpoint. Private validated GPU1500 SHA `54848082a404c0aa60d0318aae5460e78a69952f161ce25efc5f8d61c0b8cd2b`, original DEV receipt `5b2617812c0734452d85f7c595e0f38e240b9b73902b480565339eba911ce1c8`; exact receipt application independently verified unchanged model/Adam/RNG/history/cursor/config, only validation-related fields changed.

## Actual timing of the 1400→1500 interval

Review-bound observational timing wrapper measured exactly 100 original updates, no extra optimization, no new CUDA sync. Native wall120.690s, initial setup9.796s, original DataLoader next total89.206s (73.9%, .892s/batch), update+bookkeeping21.687s (18.0%, .217s/batch), snapshot .230s and persistence .158s included in the latter. Original scene cache 2 hits, 198 misses, 197 evictions (1% hit). GPU memory max1348MiB, average sampled utilization11.15%, max46%, max54.1C, available host memory minimum3.314GB and max80% load, no technical stop. Private exact timing receipt SHA `02e8f5eef52e426871087ad507367b4c0fa5fc7d9b71ef7545245290eaa10d82`.

Confirmed input preparation bottleneck. The user explicitly approved one disposable epoch-scoped private cache of the exact original full-scene stereo arrays (5.53GB cap; no changed mastering, batch, order, optimizer, or final acceptance). Implementation and independent static review complete; actual native TRAIN-only exact bitwise and performance audit is required before live use. No permanent duplicated decoded dataset, held-out decode, or speculative training rewrites.
