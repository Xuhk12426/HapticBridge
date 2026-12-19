# HapticBridge 2.6.1 qualification

This report compares the official 2.6.0 release with the 2.6.1 source. The [2.6.0 final audit](../260-final/REPORT.md) and [Alpha 8 correction report](../alpha8-corrections/REPORT.md) provide the original findings. Sensa HD and integrated streaming remain experimental. The release tag identifies the final source revision.

## Findings and disposition

| Finding | 2.6.1 disposition |
| --- | --- |
| Android 10 archive signing information missing | Collect archive certificates with the supported signing flags on API 29 and later, retain legacy API handling, and require the expected package, increasing version, trusted signer or verified signing lineage, and matching ABI. A real QA install reached Android's confirmation, was cancelled, then succeeded on retry. A signed integrated APK also upgraded 2.6.0 with data retained through ADB. |
| Update selection and interrupted downloads | Match the advertised release version and device ABI, require a published SHA-256 digest, validate resumed ranges and recover from failed confirmation. Host tests cover malformed packages, selection and retry. Live public in-app offer depends on the release feed and device. |
| Windows update authenticity and rollback | The signed file manifest, pinned signer and Authenticode checks from 2.6.0 remain in place. The Windows regression suite exercises corrupted packages, foreign signers, transaction failures and rollback. The new signed distribution passed the production verifier. Legacy packages without a signed manifest remain rejected. |
| WASAPI discontinuities | Preserve partial packets through small valid position variations. Correct bounded flagged gaps and overlaps and reset on large or invalid discontinuities. Both audio capture paths use the same continuity logic. Three silent endpoint probes found small position variations and no timestamp errors. Actual lost or duplicated game PCM and audible impact remain unverified. |
| Apollo connection and discovery | Preserve the existing authenticated association and session implementation. Automated association, preference, session and wireless interoperability tests passed. Prior discovery and manual association evidence remains in the final audit. A new physical host discovery or PIN exchange was not performed. |
| Artemis launch and ownership | Integrated builds and 52 Android unit tests passed, including a migration regression. The app launched after an API 29 upgrade. Prior ownership, USB state, audio and input tests passed. Actual decoding, gameplay, virtual input, concurrent haptics, network interruption and USB hotplug require a connected client and controller. |
| Interhaptics lifecycle | Corrected the offline lab to delete body parts using the documented body-part API and clean up partially initialized providers. ARM64 host emulation passed independent virtual palms, simulated provider loss/recovery and three Init/Quit cycles. Full material/body-part reinitialization still fails in the emulator with an unmapped native read and missing Android library. No production path depends on HAR. Native Android lifecycle qualification remains open. |
| USB acknowledgement and recovery | Existing route isolation, acknowledgement, design negotiation, silence and stop tests remain. The V2 preview uses the existing PCM transport and handles cancellation and missed deadlines with silence. No new Sensa reports are sent to V2. Physical acknowledgement and reconnection remain unverified. |
| Scheduling and deadline recovery | The preview discards stale live input and resets synthesis after a missed deadline. Regression tests cover recovery, cancellation, stereo and silence. The 10 ms processing path adds no arbitrary gain or buffering. Device scheduling under gameplay remains unmeasured. |
| Settings migration | The integrated migration test verifies preservation of existing settings and idempotence when removing the obsolete comparison setting. V2 remains on E until the user explicitly selects G for the current attachment. |
| Android architecture | All four ABI builds and signed package checks passed. The API 29 x86_64 emulator passed startup and upgrade. Physical ARM and 32-bit execution remain unverified. |
| Reconstruction limits | Ultra now fits its one available carrier directly. Other existing route encodings remained unchanged in the comparison. Broadband, complex chords, closely spaced tones and weak transients remain constrained by the target representation. No physical fidelity claim follows from the digital metric. |
| Official provider and physical fidelity | Public Interhaptics headers describe provider callbacks, but the Android Razer Sensa provider and Cortex transport remain unconfirmed. The [research record](../../SENSA_ANDROID_RESEARCH_2.6.1.md) describes available evidence. No proprietary provider or speculative V2 Sensa command was added. |

## Windows audio evidence

The [probe](../../../tools/WasapiProbe/Program.cs) submitted silent stereo audio to the default physical playback endpoint using absolute deadlines after warmup. The three logs retain packet positions and flags. Each captured 299 packets of 480 frames.

| Run | Discontinuity flags | Nonzero position deltas | Sum of positive deltas in frames | Timestamp errors | Maximum QPC error in 100 ns |
| --- | ---: | ---: | ---: | ---: | ---: |
| [1](wasapi-1.txt) | 7 | 6 | 14 | 0 | 912 |
| [2](wasapi-2.txt) | 3 | 2 | 13 | 0 | 2402 |
| [3](wasapi-3.txt) | 5 | 4 | 12 | 0 | 1002 |

Late submissions reached approximately 15 ms. Device-position variations and flags are observations of the endpoint and scheduling. Silent samples cannot establish whether nonzero PCM was dropped or duplicated. No virtual DualSense capture endpoint was available. The probe uses frame counts and QPC time separately. Resampling, virtual endpoint behavior and audible continuity under real games remain unqualified. Synthetic regression tests exercise the application's bounded framing behavior.

## Reconstruction comparison

The [released](released.csv) and [candidate](candidate.csv) CSVs compare the 2.6.0 tag with the candidate using eight seeded clips for each of eight signals and four routes. Twenty-five of 32 route/signal summaries retained identical wire hashes. The seven changed summaries were Ultra. The table reports mean phase-fit normalized RMS error for that route, lower being better.

| Signal | 2.6.0 | 2.6.1 |
| --- | ---: | ---: |
| Texture | 0.386218 | 0.026298 |
| Chirp | 0.453702 | 0.358795 |
| Close frequencies | 0.570102 | 0.037797 |
| Chord | 0.467935 | 0.321656 |
| Impacts | 0.751665 | 0.740689 |
| Weak hits | 0.856727 | 0.856727 |
| Noise | 0.827851 | 0.785078 |
| Switching | 0.309219 | 0.147170 |

The metric fits phase to input and omits separate transient synthesis. Synthetic results cannot predict actuator perception. Replay with [Run-UniversalComparison.ps1](../../../tools/SensaAudit/Run-UniversalComparison.ps1), a JDK 17 bin directory and a new output directory. The script exports the release tag and compiles the current implementation independently.

The V2 preview encodes production G frames with the selected target limits, decodes the quantized fields and synthesizes independent stereo PCM. It includes the V2 reference, Ultra, V3 Pro, XL HID and XL Android dual targets. The existing V2 PCM writer and protection limits remain in use. Studio, WAV and wireless sources share the preview path. This evaluates software reconstruction on V2 actuators. It cannot verify another controller's physical response.

## Verification

* Windows Release tests passed 199 of 199 with Java interoperability enabled and zero skipped. The signed x64 distribution passed the production package verifier and the existing native startup check.
* Android standalone host suites and signed build passed. The integrated Artemis build produced arm64-v8a, armeabi-v7a, x86 and x86_64 packages. The integrated Gradle unit suite passed 52 of 52 after correcting upstream test fixture setup without removing assertions.
* The signed integrated API 29 x86_64 upgrade preserved the installation timestamp and launched in 680 ms. The separate QA updater fixture exercised the system confirmation, cancellation, retry and installation from code 72 to 73. Its temporary unknown-source permission was revoked after testing.
* Four APKs passed signature, package, version, ABI and native baseline checks. The release uses the existing Android signing identity and Windows certificate. Source and package manifests and SHA-256 checksums accompany the distributions.
* Physical V2 preview, native V2 USB output, real Sensa HD controllers, Android ARM lifecycle, physical USB reconnect, actual gameplay, network recovery and audible capture remain open. The offline HAR reinitialization failure is retained as a research limitation.

## Reproduction

Run the Windows test helper [Test-WirelessInterop.ps1](../../../tools/Test-WirelessInterop.ps1) with the installed JDK and .NET SDK. Run [Build-Apk.ps1](../../../mobile/Build-Apk.ps1) with the configured Android SDK and a local signing identity for standalone builds. [The release handoff](../../LOCAL_RELEASE_HANDOFF.md) describes pinned combined-source preparation and Gradle tasks. The [HAR lab runner](../../../mobile/universal-lab/run.sh) accepts an authorized ARM64 library and the optional `--reinit` or `--init-only` probe. Release preparation and verification use the source receipts and tools in the corresponding-source archive. Signing keys are never included.
