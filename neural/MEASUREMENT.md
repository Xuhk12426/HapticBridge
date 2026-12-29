# Renderer validation protocol 2

Use the command in DOT.md with the regenerated pilot and the exact dependency versions in LOCAL.md and local-requirements.txt (Linux CPU Torch for smoke). Reuse the same static.json. The committed fixture under evidence/replay pins validation seed 237, PCM digests, source hashes for the sweep, segment coordinates in 5 ms hops, raw clean V2 digest, levels, sides, controls and exclusions. Any difference fails before opening a model. Other runs pin their own fixture outside Git. Never substitute test for validation.

The original eight random 0.075 × effect plus 0.75 × dialogue probes remain as quiet_negative. Keep their exact input and positions. Separately hard-pan those isolated stems, remove crossfeed, normalize effect peak to each of five powers of two from 1/64 to 1/4. Render clean V2 with the comparison strength and device before pairing. Include 20 release hops and leave 40 more for decay. Require strictly over one PCM count RMS over both channels, an interior onset in the stimulus and a resolvable expected side at every attack. Center opposite speech peak (0.9) at first clean onset, crop without wrapping, require speech RMS at least twice the cue across the stimulus and within ±2 hops there. Repeat the identical speech alone. This tests relative quiet against louder speech at first onset. Secondary threshold crossings need not have equal overlap. Count every exclusion by cause and never award a miss or a hit to a non-measurable reference.

Use RMS per grip per hop. Count every upward crossing of max(1 count, 20% of the clean peak) as a separate attack. Small ripples can split one physical event. Assign each observed onset to its nearest reference interval, ties to the earlier reference. Within each interval retain the closest crossing. Missing crossings have null lag. Record signed lag separately and fail offsets beyond one hop in either direction. Quiet recall additionally needs dominant correct side, amplitude above paired same-side speech by the threshold and at least half clean-side RMS contrast over the event interval. This is a control against false positives, not a source separation estimate. Direction uses the fraction of active resolvable frames with agreeing signs where clean side difference exceeds 25% of the sum. Report per-level tails. Repeated levels and events are correlated, so counts cannot establish independent population confidence.

Compare clip RMS with clean for retention and absolute fractional distortion, including worst isolated clips. Suppression uses sum of squared hop envelopes for both grips over eligible windows, pooled before 10 log10, with a 1e-18 floor for muted output. Require both pooled and clip mean. Retain individual energies and tails. Off-window attenuation only covers hops below max(1 count, 5% clean peak) with window V2 RMS over one. This is a proxy. It cannot qualify simultaneous-source suppression on its own. Real music evidence is mandatory even if the procedural bed is present.

Gate neural and combined independently. Demand all synchronous predictions or exactly one paced startup and all other predictions, zero misses, no unexpected resets and the original strict timing limits. Report schedule lag separately. Input mismatch, invalid numbers or absent required measurements cannot qualify. Provider, native, listening-path and physical verification are separate requirements. A passing digital report alone never enables installation.

## Reproduced validation results

Base 4a4e488. Fresh cloud pilot and the procedural fixture from ab30ddc reproduced the recorded manifest and source digests exactly. From the original sampler and training source at 0d28119 the only replacement run was the missing balanced GRU (200 CPU steps). Step 175, score, validation metrics and all three ONNX hashes match evidence/balanced-gru.json. The four original checkpoint sidecars verified before use. See evidence/replay/reproduction.json. After changing quantizer calibration, recovery resumed at 200 and performed zero further steps. FP32 and dynamic hashes remained identical. The training-only calibrated static export changed and its validation maximum mask discrepancy was 0.017151. See reexport.json. The export timings were contention-sensitive. No INT8 benefit is established.

The comparison contains 22,500 hops per path and uses the FP32 model beginning 2e61454c. Verify the fixture, model and raw clean digest against identity.json. See rows.json, summary.json, failures.json and benchmark.json in evidence/replay. The eight original negative references still produced zero measurable clips. For the new sweep, measurable pairs by ascending level were 0, 0, 5, 7, 8 out of eight per level. All 20 exclusions lacked a measurable interior onset. Eight samples draw from only six distinct effect files.

| Digital path | Quiet hits / 55 | Notes |
|---|---:|---|
| Clean V2 | 55 | Self-reference sanity check |
| V1 | 6 | Legacy |
| Mixed V2 | 5 | Unfiltered |
| V2 contrast DSP | 8 | No dialogue attenuation advantage |
| Static profile | 5 | Hand-authored test fixture |
| Balanced GRU | 4 | 48 missing, 51 total misses |
| Balanced GRU plus static | 4 | 48 missing, 51 total misses |

Balanced inference P99 was 2.077124 ms and block P99 4.664817 ms. Combined was 4.064849 and 7.161001 ms. Both accepted all synchronous predictions. Bare V2 block P99 was 5.103505 ms on this host. The separate short worker and rollback check recorded 75 hits and 24 fallbacks in 100 blocks under contention. No paced or reference CPU qualification follows. providers.csv holds 1,470 rows from JDK 17 digital replay, 15 chunks × seven paths × 14 encoders. No physical actuator, Android USB or wireless timing result follows from those rows.

Dialogue attenuation pooled to 17.86 dB over three measurable V2 outputs. Isolated effect retention averaged 66.89% over three measurable clips, worst 1.76%. Pooled opposite off-window attenuation was 4.94 dB across six eligible windows. Restricting to clips with resolvable clean direction left one clip at 4.50 dB. Both measurements are gated, neither isolates speech during simultaneous nonlinear activity. Music is absent. A 4 kHz bandwidth rule alone correctly separates 524 of 527 validation clips by speech versus physical/environment role. The speech result does not establish generalization.

### Checks against misleading conclusions

Across isolated effects the unfiltered input and clean reference have the same local samples but different preceding signals. The running renderer missed 3/12 crossings relative to the clean stream even with no model. identity_control.py first requires identical segment PCM, then uses the mixed-history V2 baseline for these segments. V2 recovers 12/12 by construction. The GRU still misses 5/12 and retains 67.04% on average (matched.json). Keep both views. Check reset-isolated clips in addition to continuous streams before interpreting individual crossing errors as lost physical events.

The offline NeuralLab masks command replays supplied gains through the production Router. The linked least-squares target recovered 5/55 quiet events. Exact per-side fine-band clean-to-mixed ratios capped at unity recovered 32/55 with 98.89% mean quiet direction. These are clean-informed training targets under the actual correlation and ambiguity constraints. They are not mathematical bounds over all possible model outputs. Raw mixture classification, broad-band estimates, flux and timing can still differ from an independently analyzed clean stem.

A separate private PCM experiment applies one capped clean-to-mixed RMS gain per channel per 5 ms hop before one normal V2 pass. This recovered 54/55 quiet attacks and 4/4 opposite attacks. Perfect side separation in the stimulus makes this unusually easy with stem knowledge. It missed 15/41 dense attacks and 30/87 procedural five-source attacks. Do not move this oracle into production. These tests never write the listening path, alter a user profile or change native arbitration.

### Reproduction after DOT.md commands

```sh
F=neural/evidence/replay/fixture-validation-8-pilot.json
P="$D/balanced/gru"
python neural/identity_control.py "$P/render" "$F"
python neural/replay_masks.py "$P/render" "$F"
python neural/replay_masks.py "$P/render" "$F" --hop
python neural/temporal_probe.py "$P/render" "$F" "$P/model.onnx"
python neural/replay_report.py
python neural/confounds.py "$D"
```

The first four commands write private scratch and derived JSON. Compare against the committed controls. The last two read public evidence or the public pilot index. The replay report resamples whole effect-file clusters 10,000 times using seed 237. Descriptive intervals reflect this tiny fixture only. Shared speech, engine, environment and repeated levels preclude broader claims.

### Decision on the temporal alternative

temporal_probe.py estimates one private gain per grip per hop by pooling the same balanced GRU's predicted subband power and linking coherent or ambiguous blocks. Only the mixed PCM reaches the estimator. The offline diagnostic precomputes causal histories, performs one normal V2 mapping, and scores the result against the frozen reference. No runtime or provider integration is inferred. It recovered 5/55 quiet attacks, retained 67.10% on three isolated effects, and missed 27/41 dense crossings. Reject this pooling approach as a standalone replacement. The gap from the clean-informed 54/55 is strong evidence against relying on that oracle result to select a model.

See probes/estimated-*.json and cluster.json. Quiet recall was 7.27% for the original balanced path (descriptive source-cluster bootstrap range 0–12.20%), 58.18% for the stem-ratio probe (45.90–78.57%) and 9.09% for pooled estimates (0–15.85%). The two busiest files contributed 37/55 crossings. Treat the order of close estimates as unresolved. The current ABI training target fails before changing its temporal backbone. Prioritize bandwidth-matched recordings, supervised per-side temporal activity with spatial uncertainty and a separate spectral residual. Require richer same-side and dense validation before funding a new campaign.

### Regression record

On Linux the portable suite completed without concurrent training, 86 passed, 0 failed, 2 skipped, including previously unstable F-XL_ANDROID. The Windows-targeted cross-build reported 22 warnings and zero errors. The first Android host run failed in SessionRecoveryTests. A CONNECT-only journal already exceeds the test's old 100-byte threshold, allowing the crash before the USB failure was committed. The revised host test reads the actual journal record before terminating the first JVM. Runtime journaling was untouched. The full host script passed on Corretto 17 and platform 29 through RenderBench, including recovery, launch restrictions, listening policy and provider isolation. Localization passed for 878 entries and 185 exact XAML references. These are host results only.

Clean-source check at bfb17bc75449419ad7273e972ab07024537818a5 used `git archive HEAD neural` in a fresh scratch directory with the installed environment. All 13 pipeline, 11 supervisor and 6 acquisition tests passed. The production parser is exercised with --help only. Run `python neural/check_replay.py` for an audio-free consistency check on the final tree. It recomputes all aggregate rows, gate failures, clustered counts and provider coverage. This caught two stem-probe rows produced before the separate resolvable-window field landed. They were rescored from the retained raw outputs after checking identity. All prior row values were unchanged. This check establishes report consistency only.

Release SpatialLab passed through devtest restoration, including scripted profiler recovery, cancellation and launch rejection, concurrent leases, session boundaries, limiter, coverage and event transport. The first attempt hit read-only .NET shared mutex storage. After the required cloud permission, the same built executable completed without code changes. All profiler workers here were fixtures. No cloud Qwen inference ran. The independently recorded evidence and code checkpoint is cb202ab97c1c63b5a91febe498bfc128ecdf0035. The subsequent documentation commit records this completed run.
