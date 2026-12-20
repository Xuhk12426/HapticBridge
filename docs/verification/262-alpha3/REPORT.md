# HapticBridge 2.6.2 Alpha 3 qualification

Evaluation prerelease. The baseline is [Alpha 2](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.2-alpha.2) at `bd3ac80` and [stable 2.6.1](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.1) at `e95cd97`. The release manifest identifies the final source commit.

## Scope and behavior

* Mobile uses Play, Haptics and Diagnostics as its primary destinations. Diagnostics shares the companion Compose root. Its Input, Motion, Latency and Tools sections contain their own relevant actions.
* Rendering selection works offline. USB identification supplies the current controller, or the last identified controller supplies a warning while disconnected. Warnings can be dismissed. Hardware output retains its existing USB validation, attachment approval and firmware checks. Firmware that cannot be read reliably over USB still requires user confirmation.
* Haptic strength remains available in the basic view. Advanced customization adds left and right grip trims, presets and the applicable V2 Pro sensitivity or reconstruction target. Unity trims preserve the original PCM. No extra spectral or transient controls are exposed without independent engine support.
* PC display and Artemis have separate listening preferences. Touchpad taps generate clicks only when enabled. Motion and swipe tracking remain available in either state.
* Compose owns HapticBridge update prompts and Artemis host selection. Artemis retains its existing library, streaming preferences, player, authentication and decoding. Android owns installation confirmation.
* Windows shows contextual actions and uses the existing Fluent theme. The controller monitor polls more slowly when no source exists and returns to display-rate sampling for live input. The software renderer remains the default after an ANGLE trial.

## Verification

| Area | Evidence |
| --- | --- |
| Windows | 199 regression tests passed, including Avalonia headless interaction and rendering tests. The signed release application was opened and its Remote play, Haptics, playback and Diagnostics views inspected. The extracted ZIP passed the production package signature and file-integrity verifier. |
| Android | 52 integrated Gradle tests passed. The standalone host and protocol tests passed. The signed x86_64 application was exercised on an API 29 emulator using the Compose interaction smoke test. |
| Interaction | The emulator test covers offline F and E selection, advanced visibility, cue selection, disabled playback, Diagnostics sections and back navigation, the touchpad setting, and Artemis host navigation and its audio toggle. Host tests cover compatibility warnings and tap, swipe, long-press and cancellation behavior. |
| Identity | The Windows executable retains the Alpha 2 icon and signing identity `CED531310B694CF7EA64FDFBEC8A562B2F010C92`. The existing self-signed root produces a local trust warning. Each Android APK retained its application ID and signer `ffd1026ddaba1920d758e7aecb82f3e5061a8209df2b3d3825ab2cee11f4836c`. All ten launcher and foreground images per ABI matched Alpha 2 pixel for pixel. |
| Distribution | The four APKs passed signature, ABI, package version, native-library hash and branding checks. The signed x86_64 APK installed in place on the emulator. The corresponding source includes pinned dependency receipts and excludes signing keys. |

## Measurements

### Windows x64

Three interleaved launches per version. The title probe ends when a titled window appears, which can precede first paint. Each launch sent 30 synchronous WM_NULL messages after five seconds of settling. The table gives the median title time and the pooled message percentiles. A separate three-launch pass measured input idle, memory and CPU over six settled seconds.

| Measurement | Stable 2.6.1 | Alpha 2 | Alpha 3 |
| --- | ---: | ---: | ---: |
| Titled window, median | 604 ms | 518 ms | 527 ms |
| Input idle, median | 298 ms | 332 ms | 342 ms |
| Message dispatch p50 / p95 | 0.174 / 0.335 ms | 0.129 / 0.219 ms | 0.134 / 0.240 ms |
| Working set, median | 208.8 MiB | 145.6 MiB | 144.9 MiB |
| Private memory, median | 132.3 MiB | 67.0 MiB | 66.4 MiB |
| CPU per six seconds, median | 890.6 ms | 937.5 ms | 984.4 ms |

All 12 processes in the resource pass responded. The Alpha 3 ANGLE trial loaded the graphics library and measured 328.4 MiB working set and 1,703.1 ms CPU per six seconds, compared with 144.9 MiB and 984.4 ms for the shipping software renderer. The loaded library alone does not establish physical GPU acceleration. CPU and timing results vary with host scheduling.

### Android x86_64

API 29 emulator at 540 × 1200 with software graphics. Alpha 3 launch samples were 620, 630 and 676 ms. PSS was sampled after launch. CPU is the mean of six one-second samples. Stable and Alpha 2 values below come from their earlier qualification runs, which used five CPU samples.

| Measurement | Stable 2.6.1 | Alpha 2 | Alpha 3 |
| --- | ---: | ---: | ---: |
| Cold process launch, median | 505 ms | 712 ms | 630 ms |
| Total PSS | 33,955 KiB | 37,878 KiB | 42,628 KiB |
| Mean settled CPU | 0.2% | 0.2% | 0.17% |
| Janky frames / total | 6 / 116 | 1 / 540 | 33 / 99 |
| Frame p50 per pass | 5 ms | 7 / 6 / 6 ms | 19 / 12 / 8 ms |
| Frame p95 per pass | 19 ms | 9 / 8 / 8 ms | 36 / 21 / 17 ms |

Alpha 3 switched between Haptics, Diagnostics, Back and Play four times per pass at 400 ms intervals. Earlier runs switched among Studio, Devices and Play. Alpha 2 also rendered intermediate pager frames, increasing its frame count. The Alpha 3 emulator run showed more slow frames, especially in the first pass, and higher PSS. Smoothness on physical devices needs review before stable promotion.

### Distribution sizes

| Download | Stable 2.6.1 | Alpha 2 | Alpha 3 |
| --- | ---: | ---: | ---: |
| Windows x64 ZIP | 2,432,049 B | 11,100,915 B | 11,101,084 B |
| Android arm64-v8a | 65,661,452 B | 70,110,613 B | 69,930,389 B |
| Android armeabi-v7a | 54,557,206 B | 59,006,369 B | 58,826,145 B |
| Android x86 | 86,637,038 B | 91,086,193 B | 90,905,969 B |
| Android x86_64 | 100,227,581 B | 104,676,739 B | 104,496,515 B |

## Limits

The emulator uses software graphics and its timing is sensitive to host scheduling. Frame counts and navigation paths differ between versions. A frame statistic does not measure tap-to-display latency. Windows input-idle timing does not measure first paint, and hidden launches do not establish GPU acceleration or visible frame pacing.

No physical controller or actuator was available. USB initialization, firmware confirmation, actual tap-to-click delivery, audio routing and a complete authenticated stream need device testing. Physical haptic latency was unmeasured. The other three Android ABIs were verified as packages, without execution on matching hardware. Android system installation confirmation and a live update offer were not exercised in this pass. Sensa HD remains experimental.

Actual screenshots are attached to the release. They show the signed Windows application and the signed Android application on the emulator, with no controller attached.
