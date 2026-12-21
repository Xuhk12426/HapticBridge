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

## Blocker investigation reopened

The earlier 165/175 was incomplete. Plain dotnet test omitted HB_INTEROP_JAVA and HB_INTEROP_CLASSES. WirelessInteropTests marks these nine cases inconclusive without compiled Java peers (loopback required).

- CandidateRouteAuthenticatesWithoutAcquiringOrReplacingTheLiveController
- VersionThreeAssociationRunsOverThePinnedPairedControllerStream
- VersionTwoCompanionRejectsAutomaticAssociationWithoutBreakingConnection
- ProductionLatencyTrailersCorrelateJavaUsbReceiptsAndControllerReports(false)
- ProductionLatencyTrailersCorrelateJavaUsbReceiptsAndControllerReports(true)
- HundredAuthenticatedSessionsRecoverFromFailedControllerStartupAndReleaseBeforeReuse
- PinRequestsAppearAutomaticallyAndOnlyApprovedPhonesCanConnect
- DiagnosticCueTemporarilyOwnsTheExistingHapticStream
- AndroidReceiverAuthenticatesStreamsReconnectsAndStops

ApolloAssociationResponderTests.LiveInstalledHostIdentity requires HB_LIVE_APOLLO=1. Ran tools/Test-WirelessInterop.ps1 Release with JDK 17, live opt-in and headless capture. blockers.log shows 175 passed, zero skipped, matching Alpha 6 ship-tests.log. Installed Apollo identity matched TLS on 47984 and signed association responder succeeded. Does not establish phone proof validity or video.

Physical baseline: Android code 79 over USB for logs, Windows signed Alpha 7 on home LAN. Before approval, phone log session 74625 reached six authenticated attempts, including peer closure after 10.2 and 7.9 seconds, then SSL failure on attempt five. Android showed NetworkRequestDialogActivity. After timeout the sixth session stayed on home Wi-Fi. Manually disconnected and retried. No Kishi during USB checks.

Second physical Alpha 6 session 148876 after approval reached eight attempts including SSL and TCP failures. Last failure was Windows rejecting Native DualSense startup because another controller or test was reported active, not proof of an invalid token. Home fallback after cancelling Android approval in session 299009 authenticated on attempt two. Tapping Desktop in the saved online paired AppView on that session reproduced the exact saved association verification error while authenticated. The failure is independent of discovery and occurs before video authorization.

#10 Additional defect: previous.isClosed() in both onAvailable and probe completion rejected a candidate after loss of the original link. The worker could independently rediscover on the default network before the pending callback completed. Now park retry on the cancellable stop latch while a network request or probe is outstanding, permit a pinned probe after loss, suppress further offers if a failed handoff broke the original link and cancel on manual stop. Added loss-during-approval test and diagnostic stages. #11 Added category-only proof lookup/validation logging to separate malformed records, provider failures and identity mismatch.

#14 Connected physical navigation. User rapidly switched Wireless and Remote play and refreshed Apollo. No crash reported. User observed transient disabled Wireless. Process 3136 remained responsive for 100 half-second samples (nav.log), with the authenticated home TCP session established at 19:02:20 still up. The async tab commands stayed disabled until previous refresh completed. Allow immediate tab selection while existing refreshing and _checking guards serialize the work. Headless regression now asserts CanExecute for every tab switch. navtests.log Release 175/175 with Java and live Apollo. Event 1026 establishes the original crash cause, not every prior freeze.

#11 Physical upgrade code 79 to 80, saved data retained. On PC hotspot, 19:06, signed automatic verification dialog led to Game, no PIN. First launch reached Apollo but RTSP failed 104, Apollo logged initial ping timeout involving the PC LAN IP. Resume at 19:09:41 logged CLIENT CONNECTED. Android SurfaceFlinger game frame timestamps advanced from 788915151662 to 828604802126 ns, and owner confirmed live desktop. No evidence identifying why the old proof failed originally. Recovery worked without deleting pairing. This success preceded the video route adjustment. Game previously took independent discovery address. After proof verification now reuse authenticated companion endpoint on the same session with original Apollo certificate and ports. No evidence that router alone caused timeout. Android video.log 57 passed.

## Physical checkpoint — testing handed back to owner

Final installed phone APK and running Windows build include route selection and navigation changes. Session 934224 started on home Wi-Fi. Original SSL link ended after 15.6 s while Android approval pending. Worker waited 12.7 s instead of overlapping discovery. Attempt 2 authenticated on hotspot, Android event 22 and Windows TCP endpoint confirmed Direct. Desktop resumed at 19:13:51 with advancing physical Game surface timestamps. Direct socket reset after ~80 s, followed by local Wi-Fi disassociation. Attempt 3 failed TCP, attempt 4 recovered home. No recurring Direct attempts during observed fallback. Home TCP port 53882 held from 19:14:23 through 19:17:41. Last sample later showed no socket, reason unknown. Not a long-session pass. No manual retry cancellation or Kishi acceptance claimed. Owner stopped physical testing.

Navigation on updated Windows PID 19848 accepted 50 rapid live UI Automation tab commands and remained responsive. No claim about all freezes. Physical disconnected stress remains open.

Windows clears diagnostic history at authorization and previously aborted on a single report over 200 ms late. Subsequent source edits preserve bounded transitions for the same phone, neutralize stale input, discard delayed states and resume fresh ones with a 1 s sustained stale limit. These edits are NOT in the running Windows build. They are candidate mitigations, not an established cause of the 80 s reset. See wiretests.log for the added delayed state regression. Existing manifest and checksums predate rebuilt packages and must not be used for distribution. No publication.

## Release decision

Owner accepts remaining Direct Wi-Fi instability in their network environment and prefers the PC hotspot. Direct migration worked on the tested phone, then reset after approximately 80 seconds with automatic recovery to home Wi-Fi. Long-term Direct stability remains unqualified. Hotspot Desktop video was confirmed by the owner. Kishi physical acceptance remains with the owner.

Reviewed source-only recovery changes. Added cancellable handoff wait, pinned candidate probe after original socket loss, bounded fallback, signed association refresh and authenticated video route selection. Windows retains bounded same-device transitions and neutralizes stale input until fresh reports return, with sustained stale timeout. Cause of the observed radio reset remains unproven. Updated Release suite passed 176/176, zero skipped, including live Apollo and Java interop. Android integrated suite passed 57 tests. Four ABI signer, branding and native checks passed. Windows package verifier passed. No stable promotion.

## Published prerelease

Published v2.6.2-alpha.7 at 2ce5756ec5407695c1cad2577e161d9a1929b495. GitHub reported matching SHA-256 digests for all 12 assets. Public release metadata confirms prerelease and non-draft status. Windows x64 and four Android ABI packages, source, qualification, screenshots, notices and signed manifest are included. The final Windows build was rebuilt after the physical test to include the delayed-input mitigation. That mitigation has automated coverage and remains physically unqualified. No stable promotion or 2.6.3 work.
