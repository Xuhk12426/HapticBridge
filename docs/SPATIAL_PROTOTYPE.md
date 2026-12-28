# HapticBridge 2.7.0 development handoff

Branch `dev/2.7.0-prototype` only. Development base `99cbda3840ab1248bca36c6b5adbf64b4dcfd6f4` (v2.6.4), six prior commits through `e3c586472aa6ece5938f6c6c3565eff5f942e42b`. The [prior report](https://github.com/Xuhk12426/HapticBridge/blob/e3c586472aa6ece5938f6c6c3565eff5f942e42b/docs/SPATIAL_PROTOTYPE.md) describes that checkpoint. No 2.6.5 head/tag, matching commit search or pull request was visible in the second continuation. Reconcile the actual local 2.6.5 source later, not a speculative rewrite. Do not transplant older WPF main or replace updater and provider code. Review any later maintenance changes separately. See [requirements](2.7.0_REQUIREMENTS.md), [tracker](2.7.0_TRACKER.md) the [independent source continuation review](2.7.0_CONTINUATION_REVIEW.md) and the [second continuation milestone audit](2.7.0_MILESTONE_AUDIT.md).

**Verification boundary.** As requested, real model inference, model selection benchmarks and GPU testing are deferred to local Windows. A download and an initial server run began before that instruction. The worker was stopped, the temporary weights were removed and no successful real candidate is claimed. All continuation profiler acceptance evidence below uses deterministic workers. No model is required to build or run the dashboards, library, capture or profiles. Do not use the historical Python lab as the Windows profiler.

## Local build and tests

Use a separate Windows test account and worktree, x64 .NET 10 SDK and JDK 17. Keep the stable installation closed. In PowerShell from the repository, compare the fetched SHA against the handoff and current remote before testing.

```powershell
git fetch origin refs/heads/dev/2.7.0-prototype
git worktree add --detach ../hb-spatial FETCH_HEAD
Set-Location ../hb-spatial
git rev-parse HEAD
git ls-remote origin refs/heads/dev/2.7.0-prototype
dotnet build tests/HapticBridge.Tests -m:1 -p:EnableWindowsTargeting=true
dotnet run --project tests/SpatialLab -c Release
./tools/Test-WirelessInterop.ps1 -Configuration Release -Dotnet (Get-Command dotnet).Source -JavaCompiler (Get-Command javac).Source
dotnet run --project src/HapticBridge.UI
```

Android compile-only QA uses PowerShell 7.3+, Gradle 8.13, SDK 36, Build-Tools 35.0.1 and JDK 17. The wrapper stages the manifest outside the repository. Supply the SDK through ANDROID_HOME. No signing task is needed.

```powershell
./tools/Test-CompanionCompile.ps1 -BuildTools 35.0.1
```

For integrated Artemis use the checkout, native prerequisites and prepare command in [FRONTENDS](FRONTENDS.md), then run `./gradlew.bat :app:compileNonRoot_gameDebugKotlin :app:compileNonRoot_gameDebugJavaWithJavac --max-workers=2` in the prepared tree. Skip release, packaging and signing procedures. Linux reference commands from repo root with java, javac and dotnet on PATH follow.

```sh
bash tools/test-portable-dotnet.sh
bash tools/test-mobile-host.sh "$ANDROID_HOME/platforms/android-29/android.jar"
dotnet run --project tests/SpatialLab -c Release
# Linux only, libopenal.so.1 with ALC_SOFT_loopback
ALSOFT_DRIVERS=null dotnet run --project tests/SpatialLab -c Release -- openal
```

## Game flow

1. Open Game library. Desktop preserves ordinary controller use. Steam manifests, Epic .item files and persistent manual EXEs populate the list. Search, choose an entry and select a mode. Start at low strength. Desktop sets the default strength for games with inheritance enabled. Apply saves the choice. Game settings take effect when a matching process is detected. Changing routes restarts wireless and may require reconnection. Manual identifiers hash the path, so moving an EXE needs a new selection. Forget removes the entry only.
2. Automatic uses a configured private event log, then stereo fallback. Universal uses stereo without integration. Use local only with one recognized active four-channel DualSense endpoint, independent of the physical listening output. Detection on Windows build 20348+ uses process-tree loopback, otherwise the physical default mix. Desktop uses the whole mix. Never enable collection on material you do not want stored. A combined stream may contain speech. Microphones are not requested.
3. Play uses the registered launch URI or the selected EXE. The process watcher tracks known paths and descendants, including minimized games. Re-add changed manual builds. Build-specific stale profiles are rejected. Storefront metadata is scanned on startup and the registered identity, build and installation are rechecked before launch, activation and profiler commit. Use Refresh library after metadata or installation changes; it checks a bounded fingerprint of executable, known middleware and audio-bank metadata and file edges, not the entire installation. Child transitions outside registered roots, inaccessible processes and games absent from the catalog can evade detection. Close all games and external streams before profiling. The watcher sleeps 400 ms **plus** enumeration and dispatch time. No zero-delay external exclusion claim.
4. Optional learning records up to one short 5 ms stereo PCM16 onset per second, keyed by game/build and quantized band, direction, confidence and magnitude. An eight-item channel sends snapshots to disk. Up to eight are examined per job. Dig and cue starts include normalized timing, projection and level, without listener pose or log text. Shared cache defaults to 250,000,000 bytes, capped at 1,000,000,000. Disk writes stop below 64 MB free. Collection is opt-in and includes no continuous recordings. Advanced controls show usage, clear one build or all snapshots and delete a profile. Profile deletion and snapshot deletion are separate. Recorded signatures can collide.
5. In Advanced select the paired device and explicitly grant the selected game for this run. In Android's paired online Apollo host menu choose Game haptics and request the channel on reconnect. Reconnect to load the allowed list. Select the title to queue settings or press Play. Grants are in RAM and can be revoked. A request is not an acknowledgement. The authenticated hb-controller-8 startup catalog is bounded to 958 payload bytes. Large catalogs can be truncated. No APK carries model weights.

## Optional Windows profiler and deferred tests

Only run the following on the local PC with all games closed. PowerShell 7 downloads one shared Qwen3.5-4B Q4_K_M GGUF and pinned llama.cpp b13368 CPU or Vulkan archive, verifies both SHA-256 digests and stages the installation under the test account. The installer needs 10 GiB free. Measured GGUF file size is 2,740,937,888 bytes. The published CPU archive is 27,446,602 bytes. Neither is the full installed size. The provisional 8 GB total / 5 GB spare memory checks do not establish a supported minimum. Use the proposed 24 GB test laptop, record available memory first and allow additional GPU/driver headroom.

```powershell
./tools/Install-SpatialProfiler.ps1
$root=Join-Path $env:LOCALAPPDATA 'HapticBridge/SpatialPrototype'
Get-FileHash "$root/profiler/Qwen3.5-4B-Q4_K_M.gguf" -Algorithm SHA256
Get-ChildItem "$root/profiler" -File | Measure-Object Length -Sum
dotnet run --project src/HapticBridge.UI -c Release
# In a second console while the job runs
Get-Process llama-server -ErrorAction SilentlyContinue | Select-Object Id,CPU,WorkingSet64,PeakWorkingSet64
Get-CimInstance Win32_OperatingSystem | Select-Object FreePhysicalMemory,TotalVisibleMemorySize
nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu --format=csv -l 1
# After closing the app, repeat with Vulkan and finally remove the optional package
./tools/Install-SpatialProfiler.ps1 -Vulkan
dotnet run --project src/HapticBridge.UI -c Release
./tools/Install-SpatialProfiler.ps1 -Remove
dotnet run --project src/HapticBridge.UI -c Release
```

For each backend, choose a known offline game and Set Up / Optimize Haptics. Log time to first tool, tool arguments, correction after a rejected edit, validation metrics, committed graph diff and resource peaks. Review the active JSON and compact .knowledge in the test account. Repeat setup with an intentionally interrupted job, cancel, then resume. Press Play during investigation. Verify no llama-server remains before the launcher starts, also after cancellation, an external launch, a remote connection and forced UI exit. Keep a game minimized and confirm setup remains unavailable. Test the same shared model after playing with snapshots enabled. Compare old/new routes, verify deletion only after successful save and restore the backup. Reopen the app without the optional package and replay the saved game. Repeat each scenario and report individual failures. No throughput, VRAM, perceptual accuracy, minimum RAM or comparative model reliability claim is supported by the mock suite.

## Architecture, constraints and decision log

- `SpatialEngine.Render` accepts 240 signed stereo frames at 48 kHz. V1 still runs unchanged and is selectable in Game library or Spatial lab. V2 routes four broad bands (82, 310, 1300, 4800 Hz), optional 14-filter fine analysis (32–19,000 Hz centers) and metadata into up to 16 parallel lanes and eight voice definitions. New universal profiles opt into fine steering; old profiles retain their coarse mode unless edited. Fine steering divides the coarse energy budget only when oppositely panned subband evidence is resolvable; final summation clamps once after mixing. Smoothed covariance, signed correlation, energy imbalance, flux and a ±32-sample whitened correlation search give lateral evidence. A weak or ambiguous lag is ignored. Negative-phase centre is downweighted. Diffuse and sustained broad vocal-range mixtures can be suppressed. Different-frequency signals within a broad band can be separated when narrow filters yield coherent opposite pans; exact overlapping frequency mixtures, music with bass, reverberant speech and noisy mixtures remain ambiguous. There is no true elevation, front/back or range recovery. No encoded-surround decoder or proprietary spatial algorithm is claimed.
- Routes have typed source and sound selectors, optional ID or attack signature, confidence and RMS thresholds, envelope timing, indexed carrier and width, projection and fallback. Unknown fields, invalid references and excessive size fail. No general edges or cycles exist. A clocked event has source ID, instance, phase, monotonic receipt time in ms, confidence, provenance and optional coordinate/listener data. Only horizontal projection is rendered. Stale events expire after 100 ms. Unknowns may be silent. Stronger effects do not prove localization.
- `WirelessHapticServer` submits generated PCM to the existing sequenced stream. Native samples exceeding eight PCM counts hold priority for 300 ms. Diagnostic ownership also suppresses synthesis. Local render uses rear lanes 2/3 with fronts cleared and polls for foreign active endpoint sessions every 75 ms. Polling is conservative and may suppress unrelated sessions. Neither mechanism guarantees sample-perfect switching. E consumes signed PCM. Mobile F and G remain approved attachment-specific translations with their existing device checks and intensity handling. No direct F/G command injection or official Interhaptics integration. Apollo association alongside controls is distinct from validating streaming and every remote audio topology.
- `Profiler.Run` uses the same managed tool broker for both phases. The embedded [skill library](../skills/hapticbridge-profiler/SKILL.md) and `ProfilingSdk.Accepts` describe the actual tools. The model selects investigation order and references, edits a typed candidate, receives independent replay feedback and requests activation. Limits include 16,384 context tokens, 512 output tokens per request, bounded evidence, three format attempts, eight edit attempts, six independent investigation lookups, sixteen steps, 48 requests and a 20-minute job budget. Cached tool/reference evidence is keyed and bounded; known observed events can receive exact ID/provenance routes. Seven held-out cases and observed-event regression checks protect established effects. Decisions and compact signature IDs survive restart. No shell, model-chosen file paths, unverified binary tools or cloud fallback. JSON imports must match local identity/build and pass replay. Atomic sibling replacement retains one previous profile. A pending-commit journal recovers knowledge and exact observation cleanup after validated profile replacement. Rollback/import invalidates stale knowledge and checkpoints. Same-user concurrent instances remain unsupported.
- Windows launches a private loopback worker with random API credentials, no web UI, one slot and a kill-on-close job object. Controlled launches and paired stream acquisition await termination. The local account, package directory and OS remain trusted. A writable local engine manifest is an accidental corruption check, with no protection against malicious same-user replacement. No privileged service. Profile and integration files require a quiescent workspace. Concurrent directory swaps cannot be excluded by path checks alone.
- [Windows ApplicationLoopback](https://github.com/microsoft/Windows-classic-samples/tree/main/Samples/ApplicationLoopback) supplies the activation pattern. [Playnite](https://github.com/JosefNemec/Playnite) supports unified local discovery. [OptiScaler](https://github.com/OptiScaler/OptiScaler) informed reversible game setup. This branch uses local manifests and a known Lua adapter instead of shipping a launcher, mod loader or native interception framework. FMOD and Wwise documentation endpoints returned HTTP 403 here. A library or bank filename is only evidence of presence. No event access is claimed for those engines, Unreal, Unity, XAudio2, Steam Audio or third-party OpenAL games.
- [FFmpeg surround](https://github.com/FFmpeg/FFmpeg/blob/master/libavfilter/af_surround.c) uses frequency-domain phase and amplitude. [Web Audio](https://www.w3.org/TR/webaudio/) illustrates typed routing. This implementation avoids an inverse transform and a general audio graph scheduler. [YAMNet parameters](https://github.com/tensorflow/models/blob/master/research/audioset/yamnet/params.py) specify a 960 ms patch, unsuitable for direct 5 ms tactile steering. No trained classifier, bank decryption, audio transcription or HRTF dataset ships. [Syntacts](https://github.com/mahilab/Syntacts) is a waveform reference. Array haptics and proprietary upmixing claims need separate physical validation.
- [Qwen Code](https://github.com/QwenLM/qwen-code), [Agent Skills](https://agentskills.io/specification) and [IChatClient](https://learn.microsoft.com/dotnet/ai/ichatclient) informed the restricted loop and worker interface. OpenCode SDK documentation returned HTTP 403. No general-purpose coding runtime ships. [llama.cpp b13368](https://github.com/ggml-org/llama.cpp/tree/b13368/tools/server) uses MIT terms. The [Qwen quantization](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/tree/e87f176479d0855a907a41277aca2f8ee7a09523) identifies Apache-2.0. The primary model remains provisional under the deferral. [OpenAL Soft](https://github.com/kcat/openal-soft) is dynamically used only in a Linux test. No third-party binaries, games, weights or recordings are distributed.

## Cloud evidence and measurements

Tested source through `beba341f49f8ce610a4adf7247b4cad326181084`. Use the remote verification commands above for the documentation head. Linux, 2 CPU quota, 8 GiB environment. Cloud model and environment selectors did not attest Astra 6.3 Medium or the environment display name. Luna handled routine regression, game and companion checks. The lead also ran targeted deterministic tests. Both goal amendments control over historical reports.

| Evidence | Result and limit |
|---|---|
| Windows-targeted .NET 10 build | Succeeded with 12 Avalonia and obsolete API warnings. No native launch. |
| Portable .NET and Java interop | 55 passed, 0 failed, 2 skipped out of 57. InPlaceInstallReplacesFilesAndCommits and FailedStartupRollsBackToPreviousVersion require Windows release binaries absent here. No signing. Includes authenticated companion catalog and Apollo association in the same session. |
| Android | Host fixtures including GameControlTests and SensaRouteTests passed. Standalone compileDebugKotlin and compileDebugJavaWithJavac passed with deprecation and visibility warnings. Used a temporary trust store and staged manifest with installed Build-Tools 35.0.1. No new license acceptance. PowerShell wrapper and integrated Artemis build remain unverified. |
| Release SpatialLab | Passed graph rejection, lifecycle and rollback, metadata replay, launch barrier, invalid worker calls, retries, resume, signature suppression, tool retrieval, steering changes, missing/extra/altered engine files, build change, bounded cache and live log fixtures. Fixture files used for manifest tests are inert text. No model ran in these tests. |
| DSP | Same 5,000-block synthetic workload, 5 ms blocks, v1 83.92 µs, v2 210.85 µs per block with zero measured hot-loop allocation bytes in that run. An earlier run yielded 95.98 and 350.22 µs. These exclude capture, queueing, sink, storage and OS scheduling. |
| Separation | Simultaneous left 82 Hz and right 310 Hz produced one v1 pan −0.445 and separate v2 estimates −0.861 and +0.856. Settled pan grid MAE rounded to 0.0000. Diffuse directness 0.049. Anti-phase fixture correlation −0.994 and directness 0.002. Five-sample periodic delay remained centered with coherence 0.659. A separate broadband fixture checks signed lag. These fixtures do not establish binaural localization, natural dialogue rejection or instrument separation. |
| Lifecycle | Linux sleep process fixture detected at 68 ms in one run and 168 ms in another with tight test polling. The Windows watcher has a separate 400 ms polling delay. Controlled launch blocks new jobs for 30 seconds, observed play extends exclusion for 3 seconds after the last observation. Unregistered processes and unrelated external streams are outside detection. |
| Controlled OpenAL Soft 1.24.2 | ALC_SOFT_loopback rendered positioned synthetic sources through production stereo DSP. Absolute output sums left source 10,191,502 / 204,418 and right source 204,419 / 10,191,540. Second launch 10,303,085 / 65,345 and 65,346 / 10,303,118. Scripted investigation, rejected edit, validated commit, shutdown, launch, capture, incremental job, cleanup, relaunch and rollback passed. Partial live evidence only. |
| Private game | Luanti 5.10.0 Linux client joined a private development server under Xvfb and software graphics. A real join produced HB_PLAYER_V2 START and the mod requested a positioned soundstuff_mono cue one node right. SpatialLab live reported player start true, pan +1, peaks 0 / 4944. Volume zero. The client later crashed after about 20 seconds. No real dig, sustained play, game audio capture or shipping compatibility verified. Temporary worlds and checkout removed. |

## Reversible private adapter

Use only with compatible offline single-player games or authorized private development worlds. Do not use integration components in protected competitive multiplayer. No anti-cheat or ban-risk guarantees. There is no generic game patcher. The only installable component is the known devtest Lua mod. No unrestricted code generation or changes to a shipping game are supported.

For the private fixture use devtest from Minetest 5.6.1 commit `587f6656a4b86346e35da1b43b48b832d3f1b32e`, accessible as game ID devtest. Linux reproduction from repo root, with luantiserver and luanti on PATH. Use the same world path for all consoles. Keep the server private and stop it before changing the mod.

```sh
world=$(mktemp -d)
echo "$world"
mkdir "$world/worldmods"
printf 'gameid = devtest\n' > "$world/world.mt"
printf 'bind_address = 127.0.0.1\nserver_announce = false\n' > "$world/private.conf"
touch "$world/server.log"
lab=tests/SpatialLab/bin/Release/net10.0/SpatialLab.dll
dotnet "$lab" devtest install "$world"
dotnet "$lab" devtest verify "$world"
luantiserver --config "$world/private.conf" --world "$world" --gameid devtest --port 34877 --logfile "$world/server.log"
# Second console with world and lab set as above, before joining
dotnet "$lab" live "$world/server.log"
# Third console, local test password only
luanti --address 127.0.0.1 --port 34877 --name hb-real --password test --go
# After client and server exit
sha256sum "$world/world.mt" > "$world/check"
dotnet "$lab" devtest remove "$world"
sha256sum -c "$world/check"
dotnet "$lab" devtest verify "$world"
```

A successful live receive requires a new join within three minutes. The listener tails new server log lines only. Reattach after replacing a log file. The application runs an event clock when an adapter is attached so effects can release across silent packet gaps. A timer callback racing resumed audio can drop a block. The clock now derives a bounded silent tail from configured release times, and the local PCM queue pools frames with ownership/drop cleanup. Verify scheduling and actual allocation pressure on Windows. Installed init.lua SHA-256 was `0367a3b7da373add6dc1c84d229a0407ce8bc96d8854c491f8b5f8d952af7088`. World configuration hash immediately before and after removal was `578b5afa3f559a1c23fcddd135246e55ab0ea6a64e3d29c824f40e613ddfa3ec`. Server startup itself may change world metadata. Compare across the manager operation in isolation. Advanced offers install, verify, recover and remove. Recover only recognized staged content. Preserve conflicts and inspect changed files manually.

## Windows checklist and deferred acceptance gates

All items here remain open. Keep the profile worker stopped during every live game, capture, controller and streaming run.

1. **Single-player integration, E3/E7, sections 14–18, 40, 44–45.** Devtest log events, generic authorized developer JSONL transport and stereo acquisition are implemented. See [authorized event feed](AUTHORIZED_EVENT_FEED.md). Real vendor SDK acquisition and retail-game qualification remain unimplemented/unverified respectively. For the Windows equivalent use `dotnet run --project tests/SpatialLab -c Release -- devtest install "$world"` on a disposable world as above. Verify, attach its server log in Advanced and apply Automatic before joining. Check orientation, cue, actual left/right digs, pause, restart, new log, disconnect and restoration. Repeat the library workflow separately with a known unprotected offline game in Universal mode. Register its EXE, apply, launch, close, launch externally and test a changed build. Verify stereo fallback with no adapter or optional package. Record title, build, launcher, selected PID, observed events, unsupported routes and conflicts. A successful mix capture proves no event access.
2. **FMOD and Wwise, E3, sections 14, 17, 23.** Inventory hints only. Neither runtime acquisition adapter exists. The receiver can accept explicitly developer-exported JSONL labelled for FMOD or Wwise and map it to the production engine; no automatic SDK acquisition hook or retail compatibility is provided today. On Windows obtain an authorized SDK sample with matching architecture. For FMOD Studio use the sample's own event instance callbacks, get3DAttributes and listener attributes. For Wwise instrument the sample's own PostEvent callback, registered game objects, SetPosition and listener updates. Run a known left, center and right path, two simultaneous instances, update and stop. Compare timestamps, axes, attenuation, IDs and bus availability to sample ground truth. Wire the already implemented authorized versioned publisher/receiver into the game's actual SDK callbacks, validate the event identity, coordinate basis, lifecycle and replay through SpatialEngine.Render, then test conflict recovery and removal. Developer sample success would still leave the specific retail game unverified.
3. **WASAPI, E3/E5, sections 20, 29, 43.** ProcessLoopback.Run is compiled for Windows x64 build 20348+. Select separate physical listening and four-channel output devices. Launch a registered game with left-only audio, play unrelated right-only audio in another process and confirm no corresponding right-only response. Repeat with a game child process. Test silence, application restart, output-device removal, switching default devices and termination. Check Desktop whole-mix behavior separately. Reject unexpected unrelated audio in scoped mode. Keep optional collection off until isolation is confirmed. On older Windows disclose full-mix capture.
4. **Timing and resource measurements, E2/E7, sections 32, 38, 41–42.** Open Advanced → Spatial lab. Start at 10–15%, run motion at 90 Hz, add the second source, sweep, replay a cue at each extreme and load a local PCM16 stereo 48 kHz WAV under 30 seconds. Repeat using the original bass renderer. Record clipping, confidence and left/right traces. The meters display preview or queued PCM. For actual latency record a reference audio pulse and actuator sensor on one synchronized acquisition device. Use 30 spaced pulses per route, calculate onset sample difference × 1000 / acquisition rate, report median, p95, misses and jitter. Repeat local, wireless and remote. Measure external launch delay from process start to worker exit separately. Record idle and active CPU, working set, disk growth and frame rate with identical scenes and spatial off/on.
5. **Local AI, D/E4/E5/E7, sections 21–32, 44–45.** Run the optional installation, CPU, Vulkan and removal commands above only on the local PC. Run each scenario three times. Measure installed bytes and peak free-space delta during replacement, start and unload times, RAM, VRAM and successful multi-turn correction rate. Check activation only after feedback, build invalidation, checkpoint restoration, interrupted download recovery and cache cleanup. Compare candidates separately before selecting a minimum reliable model. Mocks establish orchestration only.
6. **Physical controllers and phone, E3/E6/E7, sections 12–13, 19–20, 42–44.** Select local rear output only after simulation. Check safe strength, independent grips, front silence, native preemption, release after native stops and no stale vibration on cancel. Repeat E signed PCM and only negotiated F/G modes on eligible attachments. Verify custom intensity curves, USB denial/retry, motion, touchpad, live meters and controller-only use. Pair a phone, grant one game, reconnect, launch, change preferences and revoke. Verify an ungranted game cannot launch. Exercise landscape, hotspot opt-in and opt-out, Apollo/Artemis stream start, suspend and teardown. Check no inference process survives the streaming barrier. No hardware, native UI or integrated Android runtime pass is claimed.

## Discrepancy audit

The matrix separates software assertions from deployment evidence. The two live fixtures are partial and were run separately. There is no single demonstrated Windows journey from a real model to a real game and back. Remaining implementation limits include discovery on startup or explicit refresh, incomplete cross-store deduplication when actual executables are unknown, bounded and non-continuous audio-bank invalidation, limited short-attack coverage, no measured speech separation, no general middleware access, no full device waveform telemetry and no independently benchmarked model choice. The lab is a local PCM diagnostic. Phone status is a bounded connection snapshot and can become stale. The cloud build does not establish updater, launch, timing, perception or protected-game compatibility. No production updater, signing or publishing changes are part of this work.
