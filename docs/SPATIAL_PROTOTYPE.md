# 2.7.0 development prototype

Use branch `dev/2.7.0-prototype` only. Base `99cbda3840ab1248bca36c6b5adbf64b4dcfd6f4` (v2.6.4) has the Avalonia and integrated Mobile sources. The initial main checkout at ebb6118 had older WPF code. No later 2.6.5 source was visible in remote heads or tags. The release version, updater and signing configuration remain unchanged. Check `git rev-parse HEAD` against the branch before testing.

## Get started on Windows

Use a separate worktree, .NET 10 SDK and JDK 17. Use a separate Windows test account for isolation of existing app preferences and pairing. Don't run both instances or install over stable.

```powershell
git fetch origin dev/2.7.0-prototype
git worktree add --detach ../hb-spatial FETCH_HEAD
cd ../hb-spatial
dotnet build tests/HapticBridge.Tests -m:1 -p:EnableWindowsTargeting=true
dotnet run --project tests/SpatialLab -c Release
dotnet run --project src/HapticBridge.UI
```

Follow [frontend build](FRONTENDS.md) and [Mobile QA](../mobile/BUILD.md) for Android. No AI dependency in either app. The only Compose change explains PC-side spatial setup. Existing Artemis, pairing, controller, hotspot and hardware controls remain in place.

1. In Game library choose Desktop, a Steam manifest, or a trusted local EXE. Steam discovery uses HKCU and libraryfolders.vdf. Manual entries live for this run. Launch requests the Steam app ID or starts the selected file directly. Verify the displayed identity. Build changes are displayed but do not invalidate a saved profile.
2. Start at low strength. Choose Save & arm. In Wireless choose standalone and Apply settings. Pair Mobile. Use an active physical 48 kHz stereo default playback endpoint. Enabling listening audio also forwards the mix to the phone. Leave listening off to use only generated haptics.
3. Try a short, quiet 100 Hz left, right and center test on the PC, then a high-frequency tone and silence. Watch existing live meters, listen for dropouts, check grips at low intensity and stop on discomfort. Compare with Game library → Native only → Apply settings. A nonzero native packet takes over until reconnect. Test a native title, diagnostic cue takeover, disconnect and reconnect. Reapply after endpoint changes. No game files are required for this path.
4. Optional tuning collects aggregate counts from the **entire endpoint**. Arm with the checkbox, play, stop the wireless listener and select the same entry. Tune bass saves a candidate after replay. Save & arm again and apply. Restore previous exchanges the current file with the backup. Clear counts discards the last finished summary. End the current listener before clearing. Uncheck collection and rearm to turn it off.
5. Check ordinary E signed stereo, unity, firmware processing and local/wireless parity separately. Retest F and G only with approved attachments. Check 0727 mode restoration, 0729 command isolation, ownership and failed USB writes. Verify Apollo/Artemis, legacy paths and small/large window sizes, keyboard, light/dark themes and scaling on Windows. No controller qualification follows from Linux results.

## Implementation and limits

| Area | Implemented | Remaining |
|---|---|---|
| Library | Search, Steam manifest discovery, session EXE picker, launch, explicit manual arming | No process matching, child tracking, artwork, store dedup beyond Steam IDs, automatic switching or update migration. Selecting or launching alone does not change the armed profile. |
| Audio | Standalone default-render loopback through WasapiHapticCapture. Same signed stereo wire frames, sequence and queue as native. Diagnostic ownership suppresses synthesis. | No per-process capture, local generated output or integrated remote spatial route. A nonzero noise packet can latch native priority. No measured WASAPI latency or physical feedback. |
| Runtime | Bounded parallel voices, per-kind routing, onset and bass tracking, directional envelope and limiting | No general node editor, statistical speech/music model, binaural inversion, source tracks or true 3D localization. Bass-heavy music can rumble. |
| Profiles | Versioned JSON, opt-in aggregates, deterministic tuning, one rollback file | No transactional migration across builds, multi-user synchronization, full crash recovery or global persistent profile quota. |
| Integration | Experimental Minetest devtest world mod with explicit CLI lifecycle and offline event rendering | No live telemetry bridge to Windows, FMOD/Wwise adapter, binary injection, provider certification or retail compatibility claim. |
| AI | Separate Linux lab with one model, two skills, constrained actions, iterative replay and validation | No Windows agent or model installer, general investigation, external-game detection, cancellation, resumable work or verified gameplay exclusion. Keep inference on a dedicated idle lab machine. No model process starts from HapticBridge. |

### Signal and profile contract

`SpatialEngine.Render` consumes exactly 240 signed L/R frames at 48 kHz per call. A 24 Hz DC rejector and 180 Hz one-pole low pass estimate per-channel bass energy. Pan is (R−L)/(R+L) in energy units, −1 left to +1 right. Confidence weights bass magnitude, normalized cross-correlation and imbalance. Frame is a stream-relative input index. Bass and Onset are normalized signal features. Texture names describe acoustic heuristics. Front/back, distance and elevation are unknown. Coherent center and anti-phase center both stay centered. The renderer uses separate oscillator phases, attack and release envelopes, sums voices and limits each generated lane to 16000 counts times Strength. Existing native PCM is never scaled by this synthesizer.

Files under %LOCALAPPDATA%/HapticBridge/SpatialPrototype are keyed by Steam ID, hashed manual path or desktop. Example v1 follows.

```json
{"Version":1,"Strength":0.35,"Voices":[
  {"Match":"Impact","Gain":1,"Width":1,"CarrierHz":125},
  {"Match":"Sustained","Gain":0.35,"Width":0.85,"CarrierHz":68}
]}
```

Each of 1–8 parallel voices matches Impact, Sustained or MidHigh. Strength, Gain and Width range from 0 to 1. CarrierHz ranges from 35 to 220. Unknown properties and unsupported versions fail validation. The 8192-byte store limit and typed settings avoid executable code or paths in profiles. Save flushes a sibling temporary file and replaces the prior file with backup. Identical saves preserve rollback. Store assumes a trusted local user directory. File replacement is not a power-loss guarantee.

`SessionEvidence.Observe` uses fixed-size counters and a bass sum capped at four hours per listener. At most the active and last stopped summaries are held per panel. No waveform, text or session files. A later stop can replace the last summary, and exit clears memory. Tune needs five seconds including one second of sustained bass. It searches up to four reductions, preserving ≥95% attack RMS and limiting increased opposite-side leakage on a synthetic left burst. It clears processed counts after Save returns. These objectives do not establish perceptual improvement.

### Reversible integration lab

Use only a disposable, offline, private [Minetest 5.6.1](https://github.com/minetest/minetest/tree/5.6.1) devtest world. The adapter uses the documented Lua register_on_dignode, get_pos and get_look_horizontal APIs. It measures horizontal relative direction in node units projected onto the player's right axis (+X at zero yaw, facing +Z). Each log record is a discrete event with no player ID or world position. On a shared server it would combine players. Use only loopback. The game controls its own log retention. The adapter rate limits to 20 events/sec.

```sh
dotnet build tests/SpatialLab -c Release
lab=tests/SpatialLab/bin/Release/net10.0/SpatialLab.dll
world=$(mktemp -d)
mkdir "$world/worldmods"
echo 'gameid = devtest' > "$world/world.mt"
dotnet "$lab" devtest install "$world"
dotnet "$lab" devtest verify "$world"
cp -r tests/SpatialLab/devtest "$world/worldmods/hbtest"
echo 'bind_address = 127.0.0.1' > "$world/test.conf"
minetestserver --config "$world/test.conf" --world "$world" --gameid devtest --port 34877
dotnet "$lab" dig 'HB_DIG_V1 1.00000'
dotnet "$lab" devtest remove "$world"
```

The separate hbtest fixture invokes the registered callback with a simulated player and shuts down the server. Never copy it to a real world. The manager embeds one fixed Lua file. It rejects links along the world path, avoids overwrites, stages by rename and refuses changed contents or extra files on removal. No arbitrary model-supplied code. The world must remain private and quiescent. It cannot defend against concurrent local directory swaps. Inspect orphan .hb-* staging folders manually after interruption. Removal leaves independent fixtures, world data and game logs alone. The mod lacks mod.conf and triggers a deprecation warning on 5.6.1.

### Local inference lab

Use Python 3.11+, the built Release SpatialLab and official [llama.cpp b5046](https://github.com/ggml-org/llama.cpp/releases/tag/b5046) llama-cli on PATH with its shared libraries available. Download [Qwen2.5 0.5B Instruct Q4_K_M](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf) once. The harness pins the observed SHA-256. Verify upstream provenance independently. Neither the MIT engine nor Apache-2.0 weights are redistributed. The Python binding wheels tested required musl on this glibc host. The standalone CLI avoids a service and Python runtime dependencies beyond the standard library.

```sh
python3 tools/spatial-agent/agent.py "$GGUF" </dev/null >first.json
python3 tools/spatial-agent/agent.py "$GGUF" <first.json >next.json
dotnet tests/SpatialLab/bin/Release/net10.0/SpatialLab.dll replay baseline <next.json
```

The same model sees numeric scores and local v1 skills. It picks untried gain changes under a grammar. The host replays each through Core and selects the closest valid result to 75% of baseline tail. At most three trials, 1536 context, 10 generated tokens per decision, two CPU threads, 120 s subprocess timeout. Each trial starts and exits a CLI process. No shell, arbitrary paths from the model, live profile activation or network tool. Use trusted executable search paths. Output is a candidate only. The narrow objective is solvable deterministically and does not warrant shipping this model. The desktop tuner therefore runs without it.

## Cloud evidence and audit

Debian 13 x64, SDK 10.0.405, JDK 17. Luna assisted testing. The active environment label and lead reasoning setting were not independently exposed. No signing, release, tag, stable merge or updater changes.

- Windows cross-build succeeded. `bash tools/test-portable-dotnet.sh` passed 50, skipped two Windows update tests requiring HapticBridge.exe. Added missing SessionJournal.java to the script. An earlier run missed a right cue. The spatial test initially used an 800 Hz tone rejected by the bass gate. Final fixture uses 200 Hz and full width to test left-only synthesis through the Java receiver and simulated USB sink. Timing stability needs repeated native tests.
- `bash tools/test-mobile-host.sh /path/to/android-29/android.jar` exercised Java host fixtures including Sensa route isolation, E signed rails and F/G comparisons. No APK, emulator, Compose UI or physical controller test.
- SpatialLab Release passed silence, bass localization, bright classification, bounds, Steam, store/backup, invalid IDs, tuning and mod conflicts. With 80 Hz left and stronger 2600 Hz right, broadband sign was right and bass pan −0.960. Two deterministic tuning passes changed tail RMS 1005.5 → 424.6 and attack 2880.3 → 2880.3. One 10,000-block run averaged 153.53 µs per 5 ms block with 40 measured bytes total including timing. Earlier loaded runs were slower. No hardware latency inference.
- Bastet 0.43.2 terminal launch only, no audio. Frozen Bubble lacked Perl SDL. Debian Minetest server 5.6.1 loaded the mod and test fixture. Controlled +X dig logged HB_DIG_V1 1.00000, replay peaks L 0 / R 5163. Verified removal. No retail game audio, client play, Wine, middleware sample, or real player observation.
- Actual CPU inference on 491400032-byte GGUF yielded sustained gain .35 → .2625 → .196875 across two invocations. Each evaluated two actions. A separate initial run took 17.91 s with Linux RUSAGE_CHILDREN max RSS 650180 KiB (largest child, not total system peak). No benchmark of GPU, concurrent resource use, update headroom or minimum system requirements.
- Next priorities are native endpoint and device testing, process-scoped capture and fail-closed gameplay detection before desktop AI, persistent bounded recovery, richer validation on real annotated audio and a verified live game adapter. Keep game modification and AI opt-in. No evidence supports relaxing existing attachment restrictions.
