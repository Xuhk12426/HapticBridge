# HapticBridge 2.6.2 Alpha 2 qualification

December 19, 2026 • Evaluation only • [Frontend branch](https://github.com/Xuhk12426/HapticBridge/tree/dev/2.6.2-frontend)

The baseline is [Alpha 1](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.2-alpha.1) at 1d1e890. Windows was built at 4aaf05d. Android was built with the staged-layout change at f5b838c. The final tag adds release documentation. The [build guide](../../FRONTENDS.md) covers release inputs. Stable remains 2.6.1 and requires explicit owner approval before promotion of this line.

## Changes and boundaries

* Windows now has an adaptive rail, a single page change notification for scroll restoration, and interruptible 160 ms page entry using opacity and vertical motion. It honors the Windows menu animation setting. Remote play stacks the network and pairing areas in narrow windows. Controller telemetry uses theme-specific axis colors. A dedicated primary button style prevents the Fluent accent class from overriding text contrast.
* Android uses a Compose pager with a 235 ms tap transition, direct swiping, a compact landscape header and a bottom bar on phones. Each page keeps its own scroll state. The device poll runs only on Devices. Studio mounts one native touch surface at a time. Cue selection, focus, disabled states and action borders have explicit styling. The grip layout responds to font size.
* The Windows backend projects, Java backend, native haptic components, Profiles E/F/G, Artemis preparation and player, authentication, signing policy, updater selection and branding inputs are unchanged from Alpha 1. No Android Sensa research was started.

## Verification

| Check | Result |
|---|---|
| Windows release suite | 199 passed, zero failed or skipped, including Java interoperability. The Avalonia headless Skia fixture clicks rail and section controls, checks settled transition tasks and opacity, verifies compact and expanded layouts, and inspects button borders. |
| Windows appearance | Rendered light and dark modes and compact 600 × 500 layout. Corrected a bright primary label on mint, low-contrast light motion labels and mismatched controls. Windows screenshots use fixture states. They do not establish that hardware is attached. |
| Android | 52 integrated Gradle tests passed, including existing Robolectric tests. Java host suites and the separate standalone QA build passed. JDK 17 limits Robolectric SDK 36 execution. |
| Interaction | The signed x86_64 app passed tools/test_compose_ui.py on API 29. The script exercises a swipe, tab taps, input monitoring, cue selection and replacement, unavailable playback, motion, latency, tools, settings and return navigation. The existing Artemis PcView opened. Portrait, landscape and both themes were visually inspected. The 130% text check used the same cue layout before the final page scheduling adjustment. A transient ADB daemon connection error interrupted one smoke run. A subsequent full run passed. |
| Upgrade | Installed the signed Alpha 2 over Alpha 1 using adb install -r with the same application ID, version code 75 and unchanged first-install time. |
| Windows package | ZIP extracted and accepted by the production package verifier. First-party binaries carry the prior signer, thumbprint CED531310B694CF7EA64FDFBEC8A562B2F010C92. The local trust provider still warns about the self-signed root. The extracted EXE icon matched Alpha 1. |
| Android packages | All four ABIs passed identifier, label, version, signer, native library hash, APK integrity and ABI validation. The certificate digest is ffd1026ddaba1920d758e7aecb82f3e5061a8209df2b3d3825ab2cee11f4836c. The repository PNG matched every APK. All ten launcher and foreground PNGs per ABI matched stable. |
| Source | The 108 resolved Android dependency coordinates match the Alpha 1 source catalog. Clean preparation matched all inputs in the incremental build except the revision receipt, which now records the final application commit. |

## Measurements

### Windows x64

Three hidden launch requests per extracted signed ZIP, in version order, on one Windows host. The time to the first titled HWND from the new process measures window creation. It does not time first paint. After five seconds settling, CPU time was sampled for six seconds. Each run also used 30 synchronous WM_NULL messages as a responsiveness probe. All six launches answered and closed. These are small samples and WM_NULL excludes rendering.

| Metric | Alpha 1 | Alpha 2 |
|---|---:|---:|
| First titled window, median | 2,344 ms | 1,743 ms |
| Median working set | 143.0 MiB | 145.4 MiB |
| Median private memory | 66.7 MiB | 69.5 MiB |
| Median idle process CPU per six seconds | 844 ms | 844 ms |
| Message dispatch p50 / p95 | 0.149 / 0.385 ms | 0.144 / 0.391 ms |
| ZIP download | 11,096,565 B | 11,100,915 B |

Window times were 2344/2405/1807 ms for Alpha 1 and 1860/1659/1743 ms for Alpha 2. Scheduling and disk cache order can affect these times. The result does not establish a repeatable startup gain.

### Android 10 x86_64

The same 540 × 1200 API 29 AVD ran in disposable instances with SwiftShader. One warmup launch and three adb am start -S -W launches per APK. PSS came from dumpsys meminfo four seconds after the third start. Five one-second top samples followed another five seconds of settling. The selected Alpha 2 build ran in a fresh instance after upgrading from Alpha 1. Emulator scheduling and caches introduce variability.

| Measurement | Alpha 1 | Alpha 2 |
|---|---:|---:|
| Cold process launch median | 478 ms | 712 ms |
| Total PSS | 41,747 KiB | 37,878 KiB |
| Mean settled CPU | 0.2% | 0.2% |
| Janky frames over three passes | 15 / 88 | 1 / 540 |
| Frame time p50 per pass | 16 / 6 / 7 ms | 7 / 6 / 6 ms |
| Frame time p95 per pass | 36 / 16 / 11 ms | 9 / 8 / 8 ms |

The three launch samples were 497/472/478 ms and 787/712/700 ms. **Cold launch regressed on the emulator.** The selected build schedules the two neighboring page layouts on successive frame callbacks. A prototype keeping only one adjacent page at first launch took 658 ms median but recorded 28 slow frames in its first navigation pass. The final approach prioritized consistent transitions and kept device polling off inactive pages.

Each pass reset gfxinfo and tapped Studio, Devices and Play four times in order at 400 ms intervals. The three Alpha 1 passes reported 15/29, 0/31 and 0/28 janky frames. Alpha 2 reported 1/180, 0/180 and 0/180. The new pager intentionally draws intermediate frames, so the frame counts differ. The first pass accounts for the observed misses. This measures frame delivery during the chosen interactions. Tap-to-display latency remains unmeasured.

### Distribution sizes

| Android APK | Alpha 1 | Alpha 2 |
|---|---:|---:|
| arm64-v8a | 69,848,469 B | 70,110,613 B |
| armeabi-v7a | 58,744,225 B | 59,006,369 B |
| x86 | 90,824,049 B | 91,086,193 B |
| x86_64 | 104,414,595 B | 104,676,739 B |

Every application download is under 200 MB. The separate corresponding-source ZIP exceeds 200 MB because it includes source and model inputs.

## Review still needed

The emulator and headless fixture cannot establish perceived smoothness on a physical phone or a high-refresh-rate Windows desktop. There was no physical controller, USB or actuator timing run, end-to-end authenticated stream, real-time audio load test, live updater installation, or runtime test of the other three Android ABIs. No latency improvement is claimed for haptics. Existing experimental hardware restrictions remain in effect.

The six PNG assets show rendered Windows Studio, Remote play and Wireless, plus signed Android Play, Cues and landscape views. The PC fixture uses simulated connection states. The Android screens show the disconnected state.
