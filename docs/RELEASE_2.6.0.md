# HapticBridge 2.6.0

This stable release brings the Windows and Android workspaces, automatic updates and experimental Sensa HD rendering developed across Alpha 1–8 to users upgrading from 2.5.3.

**Before upgrading** — Sensa HD remains experimental on all listed controllers. Apollo pairing and library access worked in the emulator. Integrated gameplay, video and audio streaming, input forwarding, simultaneous grip feedback and session recovery have not been verified end to end. Users who rely on these workflows may prefer to keep their current installation until physical testing is complete.

## Windows and Android

Windows keeps its native WPF interface. Wireless distinguishes phone connectivity, controller ownership, capture and feedback. The interactive diagram describes readiness, so a connected line does not indicate haptic strength. Session information identifies the Android device and input owner. Studio brings controller and motion monitoring, grip cues, PC playback and latency summaries together. Searchable diagnostics and Settings give quicker access to reports and update controls.

Android keeps native platform views. Play offers the next connection action and a tappable controller illustration. Choose PC display for touchpad use or Stream to phone for the integrated Artemis library. Devices brings together USB approval, paired PCs and streaming setup. Studio includes listening, local playback, mixer controls, presets and diagnostics. Responsive layouts address landscape and narrow screens. Updated HapticBridge artwork, navigation icons and device views accompany the new workspaces. Existing accent choices survive the Lagoon default.

## Profiles, settings and USB compatibility

* Kishi V2 Pro (0717) keeps automatic Profile E HyperSense Native. Signed left and right PCM16 stay independent, with unity at 100% and firmware processing intact. The same waveform path serves local and wireless playback.
* Obsolete comparison profiles A–D have been retired. Old selections cannot authorize USB output. Strength, independent grip trims, presets, sensitivity and pairing are retained by the migration design. Mixer presets change digital levels and leave firmware settings alone.
* Profile F Direct grew from V3 Pro support to attachment-specific transports. Profile G Universal uses a common effects renderer with each transport's own limits. Both remain experimental. Review the device and firmware and approve each attachment. Approval can be revoked. G is a custom USB implementation and does not establish official game or runtime support.

| Experimental device | Transport and limits |
| --- | --- |
| Kishi Ultra 071a | 10 ms, one band per grip, no separate events |
| Kishi V3 Pro 0724 | SDK-style 10 ms route, up to three bands and two transients, acknowledgement checks |
| Kishi V3 Pro XL 0727 | 10 ms HID design negotiation and restoration. G supports separate events. F uses an eventless path |
| Kishi V3 Pro XL 0729 | Android stream, 30 ms dual carriers per grip, four amplitude keys, no separate events or 0727 mode commands |

## Haptic reconstruction and timing

The first native Sensa implementation evolved into independent stereo frequency and amplitude analysis, multiband fitting and transient detection. F retains device-specific alternatives. G adapts common effects to the available carriers and events. Sparse hits survive eventless encoding, including Ultra, and XL carries squared-amplitude rounding error between slots to improve weak and repeated hits. Late frames are dropped and the provider resets after missed deadlines. USB startup, cancellation and shutdown use route-specific silence and cleanup.

Alpha 8 tracks coherent tones in the current slot, estimates amplitude with a DC term and responds faster to pitch jumps. A rolling joint fit handles mixtures. Audit corrections search nearby frequency pairs together and protect moving carriers. The final XL dual change checks sustained pitch against 40 ms of history before fitting residual energy between frequency codes. It preserves resolved pairs and needs no future samples.

Lower joint normalized RMS error is better. These are digital tone-model comparisons against synthetic PCM with fitted phase. They do not measure vibration or actuator response.

| XL dual F fixture | Alpha 7 | Original Alpha 8 | Corrected Alpha 8 | 2.6.0 |
| --- | ---: | ---: | ---: | ---: |
| Two tones 7 Hz apart | .048949 | .049897 | .021090 | .021090 |
| Two tones 18 Hz apart | .088897 | .088897 | .025290 | .025290 |
| Independent stereo | .019949 | .044521 | .033600 | .018969 |
| Off-grid | .025042 | .055188 | .047192 | .024494 |
| Mixed | .062362 | .062334 | .062334 | .062334 |
| Broadband | .932531 | .932531 | .933997 | .933997 |

On 48 additional randomized stationary stereo clips, mean XL dual F error fell from .030251 in corrected Alpha 8 to .018934. Thirty improved, 17 tied and one worsened by .000012. Broadband remains difficult. Fixed frequencies, six-bit amplitudes and sparse envelopes lose phase, short impulses and modulation detail. Nearby voices can merge. The measured host three-band render and pack time was 0.415 ms at the 95th percentile for 10 ms slots. Android scheduling, network and physical latency remain separate. Battery polling moved off the dashboard render loop and timing summaries use bounded windows.

## Remote Play, Apollo and Artemis

The integrated app opens the Artemis library from Play. Remote Play separates PC display from phone streaming. The integrated session combines Artemis video, audio and quick menus with Windows virtual DualSense input and wireless PCM delivery. Windows authenticates before controller acquisition. Host association ties the paired Apollo identity to the companion connection, with conflict checks and a diagnostics fallback. Acquisition errors during disconnect are scoped to their session. Standalone Mobile remains a separate test app.

Manual host connection, pairing and library access survived an emulator restart. Integrated launch requires an authenticated Windows companion, ready VIIPER controller and initialized Kishi USB device. Gameplay, stream controls, media continuity, simultaneous feedback, reconnect and teardown remain unqualified in this pass.

## Automatic updates and recovery

Android and Windows check GitHub Releases by channel, with a six-hour automatic check interval and dismissible offers. Downloads require confirmation and a published SHA-256 digest. Android selects a matching ABI, performs installation work off the UI thread and checks package name, increasing version and signer or signing lineage before PackageInstaller. Android retains final confirmation. Installer callbacks are scoped to the app and pending confirmation is distinguished from completion.

Windows stages the x64 archive separately, rejects unsafe paths and supports resumed downloads. The updater backs up the installation, waits for a healthy restart and can recover or roll back interrupted replacement. A previous check could accept a damaged signed file because it inspected the embedded certificate alone. The corrected updater validates Authenticode, the pinned signer and code-signing chain, checks a signed file manifest and repeats validation with staged files held open before replacement. Older unsigned-manifest packages cannot be installed through the corrected verifier.

## Verification status

Windows x64 and integrated Android builds succeeded, including arm64-v8a, armeabi-v7a, x86 and x86_64. Windows with Java interoperability passed 198 tests. Mobile host tests covered signed rails, stereo, gain, USB models, updates and recovery. API 29 ran standalone Mobile and upgraded the signed integrated Alpha 2 to corrected Alpha 8 via ADB. The signed 2.6.0 APK passed clean installation and upgrade from corrected Alpha 8 on API 29 x86_64. Apollo pairing survived the upgrade. Live in-app installation has not been exercised across all supported installations. Silent Windows loopback recorded discontinuities. Existing HyperSense evidence is historical. No fresh physical HyperSense or Sensa output was measured.

The pinned Interhaptics SDK frame fixture passed. Earlier Composer exports and DevKit examples provide digital references only. See the [qualification record](verification/260-final/REPORT.md) for evidence and outstanding checks.
