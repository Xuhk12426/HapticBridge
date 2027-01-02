# Exact DnR V2 role-input gate — 2027-01-01

Scope: private, noncommercial, bounded cloud LiteCASS-K8 prototype only. No production training, model activation, distribution or release. The original 630-file integrated HapticBridge qualification is separate and unchanged.

- 105 complete official scenes, three aligned source stems each, 315 exact SHA-256/size verified files, 1,360,402,215 bytes (60 train / 12 validation / 33 held test). Source data came from permitted acquisition and the maintainer's exact authorized local supply. The independent reviewer reread all raw hashes; held test was not waveform-decoded.
- Exact V2 candidate and family proof unchanged. Independent source-specific scoped review retained all 3,622 identities and 3,785 unique scene-role uses. The prior unresolved FSD366419 conditional was addressed by notified authorized supply of the exact official material and documented bounded private research disposition. Underlying whistled-song identity and individual authorization remain unknown; this is not source licensing certification, external media-fetch permission or distribution clearance. Both prior external SFX holds and the music external-fetch restriction remain. Old review V2 remains rejected.
- Import receipt SHA-256: `a948c2c4726ce65503b1639f16ba542a71b5765f348fd90b655ff6b19c528b2c`.
- Scoped review V3 SHA-256: `74ba34839cf28084eea3aaa5ebfd260fc0988e02f75e94341ca46b5ca429213e`.
- Independent validation SHA-256: `76c81eb0f9610158139cda7e56589911388b37b2489b6f8c2ff3265a43b4948a`.
- Actual gate-only preflight passed all three checks (exact frozen metadata/known families, all 315 official role stems, independent rights/family review). Gate config SHA-256 `230123fa8fea4a79fb1f096e90d82aaf71242c8f2ed95d9c5823cbf1eba1d7c9`; private artifacts retained outside Git. Independent static audit of gate pin change passed.
- Fresh joint K8 run launched with batch 2, one CPU thread, 660 train segments per logical epoch, 132 validation segments, initial and every 25 actual update validation, exact published waveform L1 objective and uncompressed 200-logical-epoch schedule. Torch 2.14.1+cpu, NumPy 2.3.5, SoundFile 0.14.0, PESQ 0.0.4, pystoi 0.4.1. Batch reduction is a POC computational deviation with non-equivalent BN statistics, not the paper's batch64 training. Initial update-zero pending-validation checkpoint retained. At this checkpoint no semantic training result, no production GO, and no claim of representative convergence.

Later evidence must report actual joint optimizer updates, exposure, logical epochs, independent validation, checkpoint recovery and original physical/quiet/spatial/timing renderer acceptance separately. No held-out tuning.

## Actual first learning interval and prospective validation cadence

Actual fresh update 0 full 132-segment validation: waveform L1 0.0468791263, role SI-SDR speech/music/SFX -1.4068/-11.3800/-7.9441 dB; PESQ 1.31265, STOI 0.76330 (260 non-silent channels), 189.77 s. Twenty-five real joint Adam updates (50 segments, 0.075758 logical epoch) took 100.98 s, and matched full validation took 131.25 s: L1 0.0468835334; SI-SDR -1.5573/-11.5593/-7.9762 dB, PESQ 1.32229, STOI 0.76301. No meaningful improvement yet, not a convergence or failure conclusion during the beginning of the published two-epoch warmup. Held test remains sealed.

The completed checkpoint at update 25 SHA-256 `93fa417a76080248e68d9e8f7ced9392bf9a444d78943c02e63ae482c7f12b00` was preserved. Independent purpose/assumption review justified prospective validation cadence 100 updates plus epoch boundaries (skip periodic checkpoints within 50 updates of the upcoming epoch boundary; validation at bounded end), retaining recovery checkpoint every 25. First epoch planned validation milestones 100/200/330. No training loss, architecture, optimizer, batch, LR, seed, data or acceptance change. Exact one-time migration `e05a931919f7e1ebb60dcdc98a454c1cd4cf8e8a97e244460095ccd9f80bf6a3`; migration ledger SHA `ae2eded0a9183f4074835fbf95bc8b36f0da96f6e685e5463109f56c7fa02e4e` retained privately. Actual recursive tensor/value comparison confirmed all 208 optimizer states, model tensors, RNG, history and validation identical at cursor 25. Helper regression 24 passed, 1 skip (private artifact not in Git); independent static migration audit passed. Resumed the same run to one complete 660-segment logical epoch. Actual recovery checkpoint hashes are console/current.pt authoritative between full validations; the metrics receipt may be from the previous validation.

## Epoch 1 actual learning result

330 joint Adam updates, 660 actual training segments across 60 scenes (one logical epoch), 132 validation segments. No held-out test waveform decode. Actual learning rate at epoch boundary 5e-5, halfway through two-epoch warmup. At update100 L1 .0470781572, role SI-SDR -2.4861/-11.7736/-8.6430, PESQ1.30051/STOI.75535. At update200 L1 .0465377359, SI-SDR -2.6232/-11.6728/-8.5347, PESQ1.29548/STOI.75328. At update330 L1 .0458081395 (2.28% lower than initialization), SI-SDR -2.57554/-11.05595/-8.15327 dB; SI-SDR improvement relative to input -1.21958/+0.37162/-0.27770 dB, PESQ 1.29714/STOI .75269. Music improves modestly compared to initialization; dialogue and SFX remain unqualified. This is partial warmup evidence only, not convergence or a resolved HapticBridge POC. Validated private checkpoint SHA-256 `446a3e344ebbff084d42a1ad8fe8751f8d46c4b8e8b28945ff3c83efc657f9e8`, receipt `25893f7ff9bfbab3f8fd17fa32eb766226ab4615fa31e230194340f3d5dc1587`. First post-migration span reached cursor330 in 1649.52 s incl intermediate validations, final evaluation 154.34 s. Exact same checkpoint and learning configuration resumed for epoch2 (660 total updates) before assessing post-warmup progress. No production or release.

## Warmup and first post-warmup learning

The exact published two-epoch warmup completed at 660 joint updates (1320 segments). The uncompressed cosine phase then advanced to 990 (three actual epochs, 1980 examples) and 1100 (3.333 epochs, 2200 examples). All actual full validation used the same 12 scenes, 132 fixed segments. Test still sealed.

| Joint update | Waveform L1 | SI-SDRi speech / music / SFX (dB) |
|---:|---:|---:|
| 0 | .04687913 | -.05088 / +.04759 / -.06856 |
| 330 | .04580814 | -1.21958 / +.37162 / -.27770 |
| 660 | .04199350 | -.42423 / +1.14988 / +1.20309 |
| 800 | .03739217 | +.66861 / +1.69246 / +1.96119 |
| 900 | .03631866 | +1.64443 / +2.27647 / +2.22477 |
| 990 | .03468183 | +2.16783 / +2.79985 / +2.38969 |
| 1000 | .03512399 | +1.81943 / +2.37872 / +2.27377 |
| 1100 | .03491067 | +2.14761 / +2.04925 / +2.62198 |

Meaningful learned separation trend, not convergence or HapticBridge acceptance. Final checkpoint at 1100 SHA `97b70d83d8935ec48712b602274402b13f49547df0237a03db0fc75afd753d7b`; validation receipt SHA `a00132c9172e8ad2a47c063c2d7f1738196d7c525ac726d3f15addf84e8b5043`. Canonical CPU run stopped naturally at this completed validation checkpoint solely to qualify a prospective RTX 2080 device migration; no incomplete active inference interrupted. No earlier checkpoint rollback. Private exact training-only next batch indices 264/315 at epoch3 within110, LR 9.99889230770019e-5, reference JSON SHA `a8e7f8a3634328d21db0798c241a834e9f6871bc00c478f02298c91d40147e0a` and NPZ `7433e000c5b1a218977acdd395d8db2959169360aa96e1c39c769e94440f66f4`, generated with verified exact source gate and actual consumer check. The prospective disposable matched device-equivalence study uses this original immutable checkpoint; its final disposable weights are never selected as the canonical continuation.

## Update 1200: stronger independent post-warmup learning

After the failed disposable CPU/CUDA comparison, resumed the original canonical CPU checkpoint 1100 unchanged and completed 100 further real Adam updates (441.057 s training before validation). Full original 132-segment/12-scene validation completed, with no held-test waveform decode. At 1200 (2400 examples, 3.63636 logical epochs), waveform L1 **.0316638250** (32.46% below initialization); SI-SDRi **+3.54912 / +3.27395 / +3.29138 dB** speech/music/SFX, all improved over 1100. Absolute SI-SDR +2.19316 / -8.15362 / -4.58419 dB, PESQ 1.39913, STOI .760084. These constitute encouraging learning evidence but not convergence, final quiet/spatial/renderer acceptance, or a product GO.

Validated CPU source SHA `5c7c3e4f867ddd019b9c75b5fbc662df7c927f223930f47072554a949b89d285`, original validation receipt `50337a0640e51b848e2bcdfa6605664a70ca43f46319e406744b9d6acbe0173d`. Actual training-only batch reference at epoch3 within210, indices294/620, LR9.99833162718822e-5, JSON `3108c5b8311dfc57ce7506907698e8d102855d833ebf7d26f7a6aba9156eae35`, NPZ `2369119f7d907545d7ba4ac42409d21a659f6bdb19e912048f3cb042ea472907`. Consumer exact-roundtrip passed, sealed test untouched. Private immutable source retained; user explicitly approved separate provisional GPU study from this checkpoint to 1320 only, independently reviewed at f8139e2. Original CPU control resumed to 1320 with unchanged scientific methods, no provisional model adoption.

## Epoch 4 and matched provisional GPU rollback

At validated original CPU update1320 (4.0 logical epochs, 2640 examples), original DEV waveform L1 **.0311090407** (33.64% below initialization); SI-SDRi +3.11387/+3.49481/+3.04336 dB speech/music/SFX. Music improves relative to1200; speech/effects retreat despite lower aggregate loss. This is partial learning, not convergence; no change to acceptance criteria. Actual CPU checkpoint SHA `0c2e136971d1916e4520145be9c1de51985ebc2dac1a462820f2e85a36f878a6`, validated receipt SHA `59824381b919a64d3a939e3100c36d1fb3215a6670cb8a7b88c72d5461c427ae`. Separate 120-update RTX2080 provisional branch failed predeclared music stereo-coherence noninferiority, despite near-identical acoustic separation metrics and speed advantage; see GPU_PROVISIONAL_1200_1320_RESULT.md for measured evidence and independent rollback recommendation. CPU canonical1320 continued toward epoch5 without scientific or method changes. Test remains sealed.

## Epoch 5 original CPU baseline and separate GPU learner

Original canonical CPU learning continued unchanged to the next natural validation milestones, then stopped at complete epoch5 as a private rollback while the user prioritized independent provisional GPU learning. The prior strict, 25-step and matched120 comparative failures remain recorded, but do not require matching optimization trajectories in this separate learner. All rows are actual original DEV validation of 132 segments from 12 scenes; test stays sealed.

| CPU updates | Waveform L1 | SI-SDRi dialogue / music / SFX (dB) |
| ---: | ---: | --- |
| 1320 | .03110904 | 3.11387 / 3.49481 / 3.04336 |
| 1400 | .03000099 | 3.90425 / 4.10513 / 3.46187 |
| 1500 | .03030049 | 3.93311 / 3.76027 / 3.54534 |
| 1650 | .02978081 | 3.98674 / 3.94212 / 3.53723 |

Five actual epochs, 3300 examples, waveform objective 36.47% below initialization; intermediate variation in both aggregate and role-specific learning is visible and not a production pass. Exact canonical CPU1650 SHA `dd06b692ae8eecc94b2e5b9233f6dde3e611bbc54bda079d92caef544ba039a7`, original receipt SHA `abc565842fce228a0ccdd7fbce6b6bc45ae7c842bb79c080ceae5c74e475868f`. No additional CPU training active, all earlier checkpoints preserved.
