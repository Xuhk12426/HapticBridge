# Alpha 7 progress

Base 6b4ad76 in hb262, preserved untracked relocation ledger and outer changes. Reviewed cleanup manifests. D:\HapticBridge-Cache\hb-262-a6 holds prior release. No restoration. #14 Event 1026 confirms UnsetValueType cast in ApolloManagementWindow.RunAsync after OnLoaded. #10 and #11 under investigation. No qualification yet.

#10 Changed offers and short-lived authenticated connections reset backoff. Limit to two failures per service, retain preflight and denial handling. #11 Invalid proofs previously blocked signed refresh. Recheck after saving. Neither phone cause confirmed. #14 Use safe brush fallback on detached views. Focused Windows run started.

#01–03 Existing slop-filtered tap and separate pad click, theme follows app, Create/PS/Options group defaults on. #04 Shared disclosure state including preview. #05 Reuse shipped SVG renderer. #06–08 Play mode labels, mode audio and single scrolling host page. #09 PC picker uses Compose panel, secondary native dialogs remain. #12 Inline wide tabs. #13 Address and web controls moved left. Windows initial suite 165 passed, 10 skipped. First Gradle compile found a misplaced wide reference, corrected. Rerunning both suites.

First signed stage passed four ABI checks, Windows package verifier, API 29 in-place install and portrait interaction smoke after dismissing an emulator Quickstep error. Superseded in the same stage to move the controller illustration from Play to Haptics at owner request. No change to Windows.

## Candidate notes and status

Local only. Source 17593b7 and 08fadb0 on codex/262-alpha7. Changes from Alpha 6 affect connection recovery, detached Apollo views and the controls listed above. Play keeps connection and mode actions. Haptics now owns the live controller drawing. No reconstruction, firmware, authorization or updater algorithm changes.

Windows x64 2.6.2-alpha.7, framework-dependent. 165 passed, 10 skipped. Headless test issued 60 Apollo/Wireless command pairs and captured Remote afterward. This does not prove every asynchronous switch completed or establish live responsiveness. Authenticode returned UnknownError as on Alpha 6. Pinned package verifier passed after signing all six first-party binaries. APK build uses existing SDK, Gradle cache and Alpha 6 native inputs. No measured latency or memory comparison. Haptics polls the existing input state every 50 ms while composed.

## Physical acceptance checklist

- Run a prolonged home Wi-Fi session, allow Direct, test a failed migration, confirm stable fallback and disconnect during backoff. Export diagnostics if the loop returns.
- Launch Desktop with the existing Apollo pairing and verify moving video and single audio playback. Test a separate fresh pairing and automatic Launch Apps without changing existing permissions.
- With Kishi V2 Pro connected, check E strength, eligible F/G settings, motion, swipe versus tap, held Pad click, Create, PS and Options.
- Repeat Windows navigation and Apollo refresh both connected and disconnected. Rotate the phone and check multiple hosts, Manage, audio, the PC picker and the Haptics drawing.

## Final local verification

Final Android 2.6.2-alpha.7 code 80. 56 integrated tests passed including changed-password backoff. Java host suites passed including association transfer, migration, conflict protection, updater, gestures, PCM and rendering. The four signed ABI packages passed native hashes, branding and identity checks. Final x86_64 installed with adb install -r over code 79 in a read-only API 29 emulator. Portrait smoke passed including PC picker, illustration absence on Play and presence on Haptics, E/F selection, disclosure, cue gating, button setting and audio. Landscape 1200×540 stream controls and empty Hosts visible after swipe. No multi-host proof. Emulator shutdown requested.

Local outputs in D:/HapticBridge-Cache/hb-262-a7 include integrated Gradle build, host test folder, logs, screens and production-release with win, assets and Android receipt. Signed candidate manifest covers five binaries. All seven checksum entries matched. Windows package signature verified. No Windows in-place upgrade, live feed, physical Kishi, live Apollo video or fresh permissions test. #10, #11 and #14 remain physical acceptance gates. No claim of stable readiness. No public upload. Prepared Android tree retains working-tree provenance from before commits. A clean release source archive and full publication qualification remain pending.

Git diff whitespace check passed. 17 tracked files changed for app, versions and tests. Only new source-tree file is this report. No obsolete files restored, moved or deleted. Existing untracked docs/STORAGE_RELOCATION.md retained. Outer continuity notes updated only. Existing assets and caches reused. Local candidate only.
