# HapticBridge 2.6.0 Alpha 8 audit corrections

## Decision

The corrected development branch is ready for local review. The Windows updater integrity blocker is resolved in software tests. The staged packages remain private and the Sensa HD paths remain experimental. No release, tag, push, or stable merge was performed.

Physical Sensa HD output, controller ownership in a real game, and a quantitative comparison with Composer-rendered audio remain unverified. The updated Windows branding was checked in a WPF render of the actual window. A locked desktop prevented a clean after-capture through Desktop Control. These limits matter before removing experimental labels or publishing.

## Issue resolutions

| Audit finding | Resolution and evidence |
| --- | --- |
| Windows accepted a damaged signed file | The old check extracted the certificate and compared its thumbprint without validating the PE signature. The replacement calls Windows Authenticode verification, checks the verified signer against the existing certificate pin, validates its code-signing chain, and verifies a signed SHA-256 manifest covering every staged file. Validation repeats before installation with staged file handles held open. Failures stop before process shutdown, backup, or replacement. |
| Windows rollback and upgrades | Real signed temporary installations exercised successful replacement, failed startup, locked files, recovery and rollback. An independent probe using the original Alpha 8 verifier accepted both the clean and deliberately damaged package. The corrected verifier rejected the damaged DLL. The old verifier accepted the new clean package. New clients reject older ZIPs without a signed manifest. Existing signing identities were reused. |
| Android updater validation | Added package-name, increasing version-code and signer or signing-lineage checks before creating the install session. PackageInstaller retains final APK validation. The session uses a package-scoped callback and a private receiver where supported. Host update tests passed. A live update offer and OS installation confirmation were not exercised. |
| XL weak and repeated impacts | Eventless paths now carry squared-amplitude quantization error between slots. Weak-hit energy moved toward the input level and repeated-hit energy stayed close to unity. The four-key envelope cannot reproduce a single-sample impulse exactly. |
| Close simultaneous frequencies | Added a bounded joint fit for coherent close pairs. It improved the two-tone and held-out pair fixtures. A moving single tone stays on its current-slot estimate when its pitch changes smoothly, avoiding a false close-pair fit. |
| Broadband and mixed input | Bounded broadband gain recovery runs only when the residual and spectral distribution indicate noise. Mixed-tone quality stayed at Alpha 8 levels. Broadband energy improved modestly, while the phase-fit error rose slightly. Gated noise retained its prior result. |
| Windows stereo loopback | Shared-mode device positions on this endpoint sometimes differ by a few frames. The framer tolerates up to eight frames with valid timestamps, and resets on larger gaps or flagged invalid timestamps. Raw capture counters remain visible. A final silent probe recorded 413 packets, 9 flags, 8 position gaps totaling 28 frames, and no timestamp errors. Two observed gaps were 10 frames and still require a reset. |
| Windows UI assertion | The regression now checks the intended “Stream haptics” label and its command binding. A cross-language test also now waits for the fourth capture to start after the client signals readiness, preserving its original assertion. |
| Android command length | Java compilation uses UTF-8 response files and D8 receives a class JAR. The standalone APK and host suites built successfully from the long workspace path. |
| Integrated Artemis and staging | Built all four ABIs offline, signed with the existing Android identity, checked branding, package identity, SDK bounds and approved native hashes. The Windows ZIP passed the production verifier. The corresponding-source archive was restored into a fresh prepared tree and all four ABIs rebuilt. The rebuild restores omitted native and Gradle inputs from the pinned upstream toolchain. |
| Official HAR lifecycle | The pinned ARM64 HAR library completed three Init/Quit cycles and the normal offline frame probe. Simulated provider loss/recovery passed. The create/stop/delete/Quit/reinit probe still fails on an unmapped native read in the host emulator, which also reports a missing Android library. Full material lifecycle behavior remains unverified on Android ARM hardware. |
| Branding | Reused the repository's original PNG in the Windows navigation and existing Android icon pipeline. The WPF image keeps its aspect ratio and high-quality scaling. The UI test checks resource resolution and enough source pixels for 200% DPI. All four APK branding checks passed. |

## Reconstruction evidence

The corpus contains 18 original fixtures and six held-out fixtures, tested across 11 route, mode and profile combinations for each of Alpha 7, original Alpha 8 and the correction. The independent wire decoder produced 792 summaries with zero invalid reports. Source revisions are `9cf1959` for Alpha 7 and `dcb54d5` for Alpha 8. The corrected implementation is in `21ac4d6` and its parent.

The table reports joint phase-fit normalized RMS error, lower being better. The proxy uses encoded amplitudes and frequencies, fits phase, and excludes transient primitives. It measures software reconstruction of synthetic input. The full CSVs include frequency matching, energy, events and per-route results.

| Route and signal | Alpha 7 | Alpha 8 | Corrected |
| --- | ---: | ---: | ---: |
| V3 Pro G, 18 Hz separation | 0.071929 | 0.070995 | 0.027190 |
| V3 Pro G, 7 Hz separation | 0.036800 | 0.037007 | 0.024142 |
| V3 Pro G, held-out pair | 0.067137 | 0.065920 | 0.028498 |
| V3 Pro G, stereo | 0.029517 | 0.019403 | 0.017248 |
| V3 Pro G, mixed | 0.071121 | 0.070434 | 0.070434 |
| V3 Pro G, broadband | 0.871592 | 0.871592 | 0.874743 |
| XL F, 18 Hz separation | 0.088897 | 0.088897 | 0.025290 |
| XL F, 7 Hz separation | 0.048949 | 0.049897 | 0.021090 |
| XL F, held-out pair | 0.099483 | 0.099483 | 0.026659 |
| XL F, stereo | 0.019949 | 0.044521 | 0.033600 |
| XL F, off-grid tones | 0.025042 | 0.055188 | 0.047192 |
| XL F, mixed | 0.062362 | 0.062334 | 0.062334 |
| XL F, broadband | 0.932531 | 0.932531 | 0.933997 |

For V3 Pro G, the 18 Hz and 7 Hz pairs matched 229/240 and 239/240 target points within 5 Hz, versus 33/240 and 183/240 in Alpha 8. XL F matched 78/80 and 79/80, versus 18/80 and 60/80. XL weak-hit RMS ratios were 0.000, 1.533 and 0.977 for Alpha 7, Alpha 8 and corrected. Repeated-hit ratios were 0.289, 0.977 and 0.992. XL broadband ratios were 0.366, 0.366 and 0.410.

The older sequential phase proxy worsened for close V3 Pro pairs, from 0.072245 to 0.130560 and 0.040762 to 0.170770. Joint fitting is more appropriate for coupled frequencies, but this disagreement remains a limitation. The repeated-hit proxy changed from 1.209166 to 1.214132. XL off-grid and stereo remain behind Alpha 7. Broadband retains substantial error, and mixed inputs show little change.

The separate moving-sweep regression measured 0.735 Hz mean error at 500 Hz/s, versus 8.642 Hz in original Alpha 8 and 3.560 Hz for the baseline renderer. A 2,000-window host render-and-encode test measured p50 124.3 µs and p95 132.6 µs for 10 ms slots. A separate three-band stereo experiment measured p50 238.4 µs and p95 588.4 µs. These are host timings.

The pinned official [Interhaptics ARM64 SDK](https://github.com/WyvrnOfficial/Interhaptics_Unity_CoreSDK/tree/c945515ad3b8904372aa4079baccea95019f9651/Runtime) library produced three bitstream reference fixtures. Its SHA-256 was `30da9c5aa873353afdc8a8d31e8bb69691dc218955a8bfb06732748736d4c9c6`. All three matched the Java encoder. These fixtures verify frame encoding with synthetic actuator inputs. An official Composer WAV-to-haptics waveform comparison was unavailable.

Evidence follows in [Alpha 7](alpha7-stress.csv), [Alpha 8](alpha8-stress.csv), [corrected](corrected-stress.csv), and [wire analysis](wire-analysis.csv). Reproduce with [Run-SensaAudit.ps1](../../../tools/SensaAudit/Run-SensaAudit.ps1). The raw wire TSVs are retained in `%LOCALAPPDATA%\HapticBridge\Cache\hb-260-corrections-sensa-v8`. Their SHA-256 values are listed below in version order.

~~~text
afd2fff6e55a1f3432b15cd5651113f05ba1dd5c97c2a1c3e269f536e61a3f6a
3d8170b1f5c76d2e510fd8dfb15c73d04936d85a218e99339f625b15134839fb
7a4bda9186f04328ea5de2c81e4a0a29fdb7ca5793171c17bc2218c97ed7bfee
~~~

## Regression and staging results

- Windows cross-language suite with Java fixtures and local loopback enabled passed 198/198, with zero skipped. It includes updater corruption, foreign signer, manifest, extraction, transaction and rollback tests, the UI bindings, and WASAPI continuity.
- Standalone Android build passed all 18 host invocations, including Profile E signed rails, gain, diagnostic independence, anti-alias alignment and USB lifecycle. Profile E processing source was unchanged. The added shared WASAPI framing behavior can affect how real gaps are handled.
- The separate Sensa experiment suite passed its codec, waveform, moving-sweep, transient, resampling and timing assertions. Three official SDK frame fixtures matched.
- Integrated Artemis built arm64-v8a, armeabi-v7a, x86 and x86_64. The local package checks verified all four APK signatures, version 71, package name, branding and native hashes. The source-restoration build also completed all four variants.
- The isolated read-only API 29 x86_64 emulator upgraded installed Alpha 2/code 65 to Alpha 8/code 71, then passed uninstall, clean install and cold startup. Windows staged startup reported a responding native window titled “HapticBridge 2.6.0”.
- The local stage contains the Windows ZIP, four APKs, corresponding source, notices, manifest and SHA-256 sums. Windows signing used the existing HapticBridge certificate. Android signing used the established APK identity. No keys were created.

## Windows branding

Before, captured from the running application with Desktop Control

![Before](windows-before.png)

After, WPF render of the corrected window using the official repository asset

![After](windows-after-rendered.png)

The after image has no operating-system title bar. The desktop was locked during the final inspection, so a clean live Desktop Control screenshot could not be captured. The resource is the [repository asset](https://github.com/Xuhk12426/HapticBridge/blob/main/src/HapticBridge.UI/Assets/RazerDualSenseInstaller.png). Android uses the same artwork for its density and adaptive icons.

## Remaining release decisions

The security blocker is closed for the tested packages. Review the visual result and the residual reconstruction limitations before deciding to publish. Physical Sensa compatibility and the full vendor material lifecycle remain experimental. A live Android update offer, a real Apollo session, physical controller ownership and official Composer audio comparison still need validation. The corrected Windows updater intentionally requires the new signed manifest, so legacy ZIPs without it cannot be installed by that updater.

The staged output is under `%LOCALAPPDATA%\HapticBridge\Cache\hb-260-corrections-stage\assets`. The source archive includes pinned source receipts and build instructions. The source rebuild restored the prepared files over the pinned upstream tree, including the omitted build inputs. It did not establish bit-identical native rebuilds or physical behavior.
