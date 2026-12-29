# Neural V2 playback and independent replay

This is a gated development path. No candidate ships or activates by default. Keep the offline Qwen boundary in 2.7.0_PROFILING_WAIT and 2.7.0_TRACKER. The library already reserves gameplay while profiling, surfaces actual setup phases, mediates phone requests and handles cancellation. It cannot prevent a manual Steam launch. Games → select a game → Feature compatibility shows host neural status, separate from the setup worker and saved profile. Training remains a development operation.

## ADR · use the existing V2 filter bank

The input contract is little-endian signed 48 kHz stereo PCM16, 240 pairs per hop, normalized by 32768. ABI 1 consumes a float32 tensor named `features` with shape [1,40,42]. History is oldest first, zero initialized. Each of the 14 Q=2.4 biquads in Routing.cs contributes left and right square roots of sum of squares divided by **480**, then instantaneous signed normalized correlation with 1e-18 denominator regularization. No future input, extra FFT or synthesized listening signal is required. The model returns float32 `mask` [1,28], interleaved L,R in center order for the final hop. All 28 gains must be finite and in [0,1].

A single linked gain cannot separate opposing sources. Independent masks can invent lateral motion in a coherent or unresolved field. Band.Attenuate links to the less suppressive side for absolute smoothed correlation above .9 or directness below .32. These thresholds require review. Fine-group power ratios attenuate each corresponding broad channel. Magnitudes, flux and steering are constrained before profile routing, signature selection, detail and the existing limiter. The original class and interchannel delay evidence still come from unmodified input. This can preserve unwanted labels, and same-bin cancellation cannot be undone. Detail follows masked rises. Gain recovery can create an apparent onset, so test speech endings and rapid fallback alternation. There is no claim that a bounded mask guarantees bounded *relative* output after nonlinear routing.

Only stereo-fallback, fine-steering V2 is eligible. Legacy, event-only, calibration and offline profiling continue using their original engines. LocalSpatialAsync and WirelessHapticServer open a session outside capture. The capture buffer is read-only. Only synthetic haptic PCM reaches the existing rear-lane or wireless renderer. Real-time observations keep unmasked current features. Authorized event targets bypass the model and remain current. The acoustic path runs one hop behind, which may alter coincident event coverage at Start or Stop. NativePriority still arbitrates at wireless delivery, and NativeSessions still suppresses local rear-lane writes. Profile E firmware processing and the distinct F/G attachment checks, custom curves and provider limits are unchanged. Apollo, Artemis, hotspot, Android launch controls, game detection and update paths are unchanged. These are code boundaries, not hardware qualification.

## Timing and recovery

One prebound CPU ONNX Runtime session per active stream, sequential execution, one intra-op thread, one inter-op thread, one worker slot. Capture consumes only the exact preceding sequence before advancing V2 analysis. Initial spectral output is silent. Fresh event metadata may still play. A busy slot drops the new request. A missing, invalid, over-5-ms worker completion or result older than 10 ms is rejected. A backward timestamp, gap above 20 ms or explicit capture discontinuity clears history, pending hop, cached emitters, filter memories and oscillators. Sequence numbers never rewind. A failed worker disables further submissions. Rendering uses deterministic V2 on the aligned block whenever no prediction is valid. There is no wait for a prediction, including when a WASAPI packet contains multiple hops. Such batching can cause repeated misses and needs native qualification. The session owner requests shutdown and bounds its join to 100 ms while the worker owns disposal. Managed code cannot recover a native process crash or forcibly release a wedged native inference.

One hop adds 5 ms of sample-clock delay to spectral rendering. Analysis group delay, scheduling jitter, queueing, provider conversion, wireless transport and actuator onset must be measured independently. Neither an offline replay nor a single fast worker benchmark establishes end-to-end latency. A stream ending without another callback loses its pending last spectral hop. Replays need trailing silence.

## Reproduction

Use .NET SDK 10, JDK 17, Python environment from this directory and an exported candidate with adjacent `.onnx.json`. Run from repository root. Use fresh output directories. Inputs must be equally long S16LE stereo 48 kHz, integral hops, at most ten minutes. The example static profile is a deliberately hand-authored regression fixture with a lower Body threshold and explicit Presence impact route. Substitute a compatible real game's profile for adoption testing.

```sh
dotnet build tests/NeuralLab -m:1 -c Release
python tests/NeuralLab/verify_features.py
lab=tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll
dotnet "$lab" check model.onnx
dotnet "$lab" compare mix.raw effects.raw model.onnx offline tests/NeuralLab/static.json
dotnet "$lab" live mix.raw effects.raw model.onnx paced tests/NeuralLab/static.json
python tests/NeuralLab/providers.py offline > providers.csv
python tests/NeuralLab/providers.py paced > live-providers.csv
dotnet run --project tests/SpatialLab -c Release
dotnet build tests/HapticBridge.Tests -m:1 -p:EnableWindowsTargeting=true
bash tools/test-portable-dotnet.sh
bash tools/test-mobile-host.sh /path/to/android-29/android.jar
python tools/test-ui-localization.py
```

`compare` uses the production Router synchronously for reproducible model comparisons. `live` paces neural and combined cases with the production worker. Counts include accepted predictions, misses and startup/reset hops. Percentiles use nearest rank including cold rendering. Per-hop CSV contains Stopwatch ticks, frequency, accepted inference time (zero when absent), and schedule lag for paced runs. Live inference percentiles exclude misses. Reject deadline failures separately. Block timing is wall time inside Render, including synchronous inference only in offline mode. Allocation counts cover the render thread only. Provider replay runs the actual finite E decimator and E/F/G encoders with a synthetic clock and packet writer, 100% mobile strength, no custom curve and independent chunks up to eight seconds. CSV records report counts, nonzero reports, per-grip peaks and negotiated encoding bounds. Never compare raw peak units across providers. Test actual live transport separately.

## Installation and rollback

For trusted, independently approved artifacts only. A development export with `qualified: false` cannot be installed. Do not flip the manifest flag to run tests. Use compare/live and check instead. The isolated check creates and removes a temporary installation fixture to test the policy. The approved SHA-256 must come independently from the review record. Integrity checking does not authenticate a malicious local writer. No key, automatic update or stable publication is involved.

```sh
dotnet "$lab" install approved.onnx APPROVED_LOWERCASE_SHA256
dotnet "$lab" remove
dotnet "$lab" rollback
```

Run one operation at a time between sessions. The local store is under LocalApplicationData/HapticBridge/Neural. HBN1 wraps 4 magic bytes, a 32-byte SHA-256 and a self-contained ONNX payload up to 16 MiB. Installation validates metadata and ABI, warms the session, flushes and rereads a unique temporary file, then atomically replaces active.hbn with one previous.hbn backup. Remove deactivates to previous.hbn. Rollback revalidates before replacement. Damaged or incompatible models yield standard V2 on the next stream. Keep an external reviewed FP32 copy. Before distribution inspect Microsoft.ML.OnnxRuntime 1.24.4 LICENSE and ThirdPartyNotices, package native CPU binaries for the actual Windows RID, audit installer and update size, verify ABI, perform rights review and run native hardware qualification.

## Cloud checkpoint

Linux SDK 10.0.405, Corretto 17 and Android 29. SpatialLab finished through the devtest restoration check. Windows cross-build returned 0 errors, 22 warnings. Mobile host completed through RenderBench, localization passed (878 entries). Portable loopback returned 85 passes, two unavailable installer fixtures and one F-XL_ANDROID sustained frequency failure with drops. A first retry timed out. A subsequent filtered run with HB_UI_CAPTURE_DIR set passed both F-XL_ANDROID cases and HeadlessSpatialDialogsRenderAndInteract (3/3). Timing instability remains a risk. The UI screenshot showed the no-model status under Feature compatibility. No actual Windows or device test.

Python vs production features matched exactly across 160 × 42 signed random, silence, one-sided, mono and anti-phase values. NeuralLab check passed on smoke GRU FP32 and both quantizations (worker.txt). This validates invocation and bounded fallback, not quality. The untrained 80 Hz probe under concurrent builds and tests accepted only 66 of 200 paced neural blocks, with 123 misses and 11 startup or reset blocks. See loaded-untrained.json. The concurrent offline smoke GRU render accepted all 11,300 predictions but failed P99 timing. See gru-render.json. providers.csv covers all seven offline variants through finite Java encoders in eight chunks each. Model SHA-256 059cbbc8eb2618d55a4c22800411e24d907db0073829ca4e4c9db1cc9b5d38b2. The legacy benchmark schema predates the schedule-lag and reset-count fields. No production approval.
