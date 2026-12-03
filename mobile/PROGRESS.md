# Phase 1 progress

This file records historical Mobile milestones. For the current 2.3.3 hardware findings and pending work, see the [Alpha 2 hardware handoff](../PROGRESS.md#233-alpha-2-hardware-handoff).

- Created the isolated codex/hapticbridge-2x worktree from 5d2e7e5. The original workspace keeps the existing Windows edits and Phase 0 files. The clean release checkout remains on main at f1524af (HapticBridge 1.4.2).
- Integrated the finite HyperSense path, typed USB transport, session ownership, local cues, WAV import, strength control, USB diagnostics and the focused controller input monitor.
- Passed Phase 0 regressions and Mobile session tests. Built a locally debug-signed v3 APK and confirmed installation and launch on Vivo S7e, Android 10.
- The tester reported working docked playback, WAV import, input, stopping and recovery. The weak full-strength and imperceptible 50% feedback also applied to the imported fixture. Full-strength WAV and sustained cue packet digests match independently compiled Lab 0.1.6 output. The conservative software limits carry forward. See [TEST_RESULTS.md](TEST_RESULTS.md) for evidence and [ARCHITECTURE.md](ARCHITECTURE.md) for the Phase 2 integration point.
- Phase 1 reached functional handoff, with subjective strength and optional lifecycle checks recorded as limits.

# Phase 2 progress

- Imported the released Windows 1.4.2 source and tests into the isolated 2.x worktree at `8b1eec1`. The stable checkout and Mobile implementation were preserved.
- Exposed native stereo haptic PCM using the existing WASAPI packet drain and rear-channel mapping. Added a local verification utility and native capture WAV export.
- Passed the Windows suite and live left/right/stereo/speaker isolation checks. Captured an eight-second gameplay sample in Horizon Forbidden West. The unchanged Mobile parser accepted both converted WAVs. See [test results](TEST_RESULTS.md).
- The tester confirmed physical playback on the Vivo and Kishi. Exported playback felt much lighter than the live game haptics. Hardware strength calibration remains deferred to Phase 5.
- The Windows callback and Mobile PCM integration points are documented in [architecture](ARCHITECTURE.md). Phase 3 uses those integration points.

# Phase 3 progress

**Implementation Complete — Awaiting User Hardware Verification**

- Windows streams native stereo haptics over certificate-pinned TLS with a separate 256-bit pairing token. Mobile runs the receiver and HyperSense playback in its connected-device foreground service. Local and wireless playback serialize access to the USB transport.
- Both application builds are under the isolated 2.x worktree. The exact Phase 1 rollback APK remains in mobile/build as hapticbridge-mobile-phase1-verified.apk. Its SHA-256 matches the original Phase 1 record.
- See [architecture](ARCHITECTURE.md) for the protocol and [build and test instructions](BUILD.md) for one hardware session. Live Windows-to-Vivo gameplay, Artemis coexistence, and controller feel await that session.
