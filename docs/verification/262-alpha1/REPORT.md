# HapticBridge 2.6.2 Alpha 1 qualification

19 December 2026 • Evaluation prerelease • Branch `dev/2.6.2-frontend`

Base [v2.6.1](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.1) at `e95cd97f9ba5b4b37895ef7ce067a42b233ffcb3`. The release manifest identifies the complete source commit. Windows was built at 6bb0aeb and mobile at 910a942. Subsequent changes cover tooling, notices, tests and documentation. See [build and architecture](../../FRONTENDS.md).

## What changed

* Windows uses Avalonia 12.2.2 with Fluent, AXAML, CommunityToolkit.Mvvm 8.4.2 and .NET 10. The prior WPF entry point, windows and styles were removed. The desktop still uses native dialogs. Existing setup and service implementations are retained, with a display property added to setup inspection.
* Android uses Kotlin 2.2.21, BOM 2025.10.01, Compose UI 1.9.4, Material 3 1.4.0 and Activity Compose 1.11.0. The Java activity delegates rendering to Compose. The original Artemis library, streaming player and service paths remain, including the mixer entry from gameplay. The old companion layout builder and unused drawing helpers were removed.
* Native USB, Profiles E/F/G, transport, authentication, audio and updates were outside the rewrite. The package verifier accepts the pinned AndroidX graphics-path JNI library alongside the existing verified streaming libraries. No new Android Sensa research or hardware support is included.

## Measurements against 2.6.1

Small samples on the same Windows host. Workloads, scheduling and JIT affect these numbers. Startup and event timing use different endpoints across platforms. No battery, input-to-photon or physical actuator claim follows from them.

| Windows x64 | Stable | Alpha 1 |
|---|---:|---:|
| First titled window, median of 3 | 1,522 ms | 1,866 ms |
| Working set, median | 204.0 MiB | 142.7 MiB |
| Private bytes, median | 135.9 MiB | 66.6 MiB |
| Idle CPU time per 6 seconds, median | 1,031 ms | 1,141 ms |
| UI thread round trip, median / p95 | 0.171 / 0.407 ms | 0.147 / 0.452 ms |
| Download ZIP | 2,432,049 B | 11,096,565 B |

The signed distributions ran three times each with a hidden launch request. Time starts before process creation and ends at the first titled HapticBridge HWND belonging to that PID. This precedes guaranteed first paint. Startup samples were 1662/1522/1408 and 2327/1866/1658 ms. After 5 seconds settling, process CPU time over the following 6 seconds equalled 17.2% and 19.0% of one logical CPU. All launches responded and closed. Each run included 30 synchronous WM_NULL probes at roughly 33 ms intervals. The probe measures message dispatch only. CPU observations are noisy, with ranges of 1016–1078 and 891–1156 ms. Skia software rendering avoids the ANGLE distribution. Framework deployment still increases size and startup cost.

| Android API 29 x86_64 | Stable | Alpha 1 |
|---|---:|---:|
| Cold process launch, median of 3 | 505 ms | 479 ms |
| Total PSS after third launch | 33,955 KiB | 40,841 KiB |
| Settled CPU, mean of 5 samples | 0.2% | 0.0% |
| Frame time p50 / p95 | 5 / 19 ms | 18 / 36 ms |
| Frames marked janky / total | 6 / 116 | 23 / 29 |
| arm64-v8a APK | 65,661,452 B | 69,848,469 B |
| armeabi-v7a APK | 54,557,206 B | 58,744,225 B |
| x86 APK | 86,637,038 B | 90,824,049 B |
| x86_64 APK | 100,227,581 B | 104,414,595 B |

The same disposable Android 10 emulator used SwiftShader at 540 × 1200. After a warmup, `am start -S -W` TotalTime was 532/501/505 and 479/481/463 ms. PSS is from dumpsys meminfo four seconds after launch. Settled top samples follow an additional idle interval. A development run showed temporary CPU spikes after launch. Zero reported samples are subject to top rounding.

After resetting gfxinfo, four rounds of Studio → Devices → Play with 400 ms pauses gave the frame data above. Animated tab feedback in an earlier build generated 283 frames with 104 janky frames. Immediate pressed and focus states cut redundant frames. **Tab frame times and the proportion of slow frames still regressed** against stable on the software emulator. Different frame counts include different amounts of animation. Check tab response on physical devices before promotion.

## Haptic timing

Physical end-to-end latency was unavailable for either build. The JDK 17 host probe in tools/PcmFrontendProbe.java measures only CPU time to submit 10 ms of synthetic stereo PCM and read the first 12 output pairs. Compile the same probe against each revision's mobile/hypersense/src excluding HyperSenseOutput and SensaHdOutput with javac --release 8. All 58 class files matched byte-for-byte. Each fork warmed up 5,000 times and measured 20,000 iterations. The sum was −173688830 for all runs.

Unpinned timings were unstable (median per-fork p50 of 17.4 vs 55.4 µs despite identical classes). Repeating on the same logical processor with -Xbatch -XX:-TieredCompilation -XX:ActiveProcessorCount=1 gave median p50/p95 of 24.1/33.3 µs for stable and 27.7/36.8 µs for alpha over three forks each. This is a host microbenchmark without UI, USB scheduling, network, audio capture or actuator delay. Identical code and overlapping run ranges prevent attribution of the difference to the frontend.

## Functional qualification

| Area | Evidence |
|---|---|
| Windows | 199 Release tests passed with Java interop. The Avalonia Skia fixture loaded bindings and the official logo, exercised a pointer click into Wireless, network and address selection, Studio sections, setup checks and disabled playback states. Tests use simulated session state. Native signed processes were launched and closed separately. |
| Mobile host and standalone QA | Java suites passed for protocol, E/F/G, PCM, timing, recovery, controller, session, updater and universal effects. Standalone Gradle build and v3 signing passed before the last tab feedback refinement. The host intent fixture is compile-only. |
| Integrated Android | 52 Gradle unit and Robolectric tests passed with JDK 17. SDK 36 runtime tests were unavailable on this JDK. Integrated builds compiled the actual Java activity and Kotlin surfaces. |
| Emulator | Official 2.6.1 → signed alpha x86_64 install with adb install -r retained package, first-install timestamp and stored host. The launcher icon opened the correct activity. Portrait and landscape were inspected. The Play route opened the original Artemis PcView and returned. |
| Interaction | tools/test_compose_ui.py passed on the final APK. Studio → Input → Cues → Left grip updated the selected cue while Play remained disabled with no controller. Motion, latency, tools, back, devices, settings and return to Play passed. Development passes also exercised mixer preset save/recall and dark mode. |
| Distribution | Windows package manifest and signature passed the production verifier. The existing certificate is self-signed, so machine trust validation warns about an untrusted root on this host. All four APKs passed signer, package ID, name, version, ABI and native library checks. |
| Branding | The extracted Windows EXE icon matched stable. The logo in each APK matched the repository PNG byte-for-byte. All ten launcher and foreground bitmaps per APK matched stable across densities, with adaptive foreground references checked. The installed launcher and both rendered interfaces were inspected. |

## Screenshots and scope

Release assets Windows-Wireless.png and Windows-Studio.png are actual Avalonia renderings using a headless Win32-independent Skia fixture. Android-Play.png and Android-Cues.png are ADB captures from the shipped x86_64 build. The screenshots do not show a physical controller session.

The integrated package remains `dev.hapticbridge.artemislab.noirdebug`, version code 74. Android certificate SHA-256 is `ffd1026ddaba1920d758e7aecb82f3e5061a8209df2b3d3825ab2cee11f4836c`. Windows certificate thumbprint is `CED531310B694CF7EA64FDFBEC8A562B2F010C92`. Stable selection in both UpdatePolicy implementations skips prereleases. No stable update policy or latest-release pointer change is intended.

**Open qualification** includes physical E/F/G playback, USB permission and reconnection with hardware, sensor and controller ownership, real audio under load, authenticated pairing and gameplay, physical latency, ARM and x86 runtime behavior, live self-update installation and high-DPI desktop review. Destructive setup actions and every possible UI state were not exercised. This alpha is for interface review. Stable promotion requires explicit owner approval.
