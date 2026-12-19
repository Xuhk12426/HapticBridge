# 2.6.0 qualification record • 19 December 2026

**Pre-release audit snapshot.** The maintainer subsequently waived the integrated gameplay gate with public disclosure. This record describes the audit before stable packaging. Source 4327182 follows fd28d39, the verified correction branch and v2.6.0-alpha.8 tag. GitHub main was b568027. No version promotion or replacement key. The older Alpha 8 handoff points at the pre-correction tree.

## Reconstruction

[Candidate data](candidate.csv) and [wire checks](wire.csv) use the harness label corrected for the current checkout. Compare [the previous correction](../alpha8-corrections/REPORT.md). 792 route/signal summaries across three versions had zero invalid packets. The joint tone metric fits phase to input PCM and omits separate transient synthesis. It is optimistic and unsuitable as an actuator score. The 30 ms XL dual path checks lag-four sinusoidal recurrence after subtracting the residual mean. Only a steady single carrier with quantization-scale residual and no resolved close pair uses the alternate grid fit. No changes to Profile E, gain or device gates.

An initial variant displaced a good joint solution on new 252.8/98.2 Hz tones (.020945 to .032211). Preserving resolved pairs first restored .020945. The retained variant also preserved .018810 at 152.1/338.7 Hz. On the original XL dual F stereo and off-grid cases nearest frequency MAE remained 1.0067 and 1.0406 Hz. RMS ratios moved from 1.004185 to 1.005455 and .985007 to .995249 respectively. Stereo amplitude ratio therefore moved slightly farther from unity despite lower joint error. Weak and repeated hit RMS ratios remained .976967 and .991736. Broadband was .409981. No extra gain applied.

[Independent stereo sweep](holdout.csv) uses 48 new seeded 1.2 s PCM clips. Mean XL dual F joint error was .020150 (Alpha 7), .040958 (original Alpha 8), .030251 (corrected) and .018934 (candidate). Against corrected, 30 improved, 17 tied and blind40 rose .015760 to .015772. These extra signals have no target lookup, so their zero frequency fields do not measure pitch. No fresh game PCM. The pinned SDK frame oracle completed successfully. Historical Composer 2.9.4 batch exports and four DevKit examples are authoring references only. No fresh Composer render, HAR lifecycle qualification or physical comparison.

### Replay

Use JDK 17 and Python 3. Run tools/SensaAudit/Run-SensaAudit.ps1 with -JdkBin pointing to the JDK bin directory and -OutputRoot pointing to a fresh directory. Run python tools/SensaAudit/check_xl.py against that directory. Repeat the harness in a clean fd28d39 worktree to obtain the old corrected classes. Generate the holdout once with python tools/SensaAudit/stereo_holdout.py pointing to a new pcm directory. For each version run the following with classes set to the respective alpha7-classes, alpha8-classes or corrected-classes folder and a common existing results directory.

    java -cp "$classes" dev.kishilab.diagnostics.AuditStress "$pcm" "$results" "$version"

Use labels alpha7, alpha8, corrected and final. Filter XL_ANDROID, XL_DUAL, F and average joint_nrmse. The standard host suite ran via tools/test-mobile-host.sh with android-29/android.jar. Profile E rails and exact packets, route isolation, association, malformed inputs, updates, cancellation and recovery passed. Host three-band render and pack p50/p95 was 364.2/414.7 microseconds. The older offline DC-offset experiment still worsened 56 cases.

## Windows and update trust

Native x64 publish and responsive window passed. Initial Release ran 190 with eight skips without the interoperability environment. Test-WirelessInterop.ps1 with JDK 17 passed 198/198 in Debug and 198/198 in Release (94.964 seconds). No Windows production code changed. Run the same helper with -c Release on the dotnet test invocation for Release coverage.

VerifyWindowsPackage accepted the existing signed corrected Alpha 8 stage. In a separate copy, flip the middle byte in each listed file individually, restore after each check and substitute the Microsoft-signed System32/whoami.exe for the launcher last. [All five failed validation](rejections.txt). No substituted executable was launched. The signed manifest covers Windows package contents. All four staged Alpha 8 APKs passed apksigner verification with the same SHA-256 signer ffd1026ddaba1920d758e7aecb82f3e5061a8209df2b3d3825ab2cee11f4836c. Prior rollback evidence remains in the correction report. These tests do not certify a future stable package or every network, TLS and recovery path.

Silent shared WASAPI loopback reported 6, 4, 6 and 4 discontinuities on the default physical playback endpoint. Repeating with 200 submissions at absolute 10 ms deadlines, comparing device position to previous position plus FrameCount with eight-frame tolerance, produced [these results](loopback.txt). One to two gaps occurred in two runs. A first diagnostic using byte length instead of FrameCount was discarded. No active virtual DualSense capture endpoint. No conclusion about audible dropouts or game PCM continuity.

## Android and streaming

Prepare combined source with tools/ArtemisLab/prepare.py and the pinned Moonlight archive. Offline Gradle :app:assembleNonRoot_gameRelease passed at 4327182 for all four ABIs. Separate local QA APK verified v3, installed over the earlier QA build and launched on API 29 x86_64 in 743 ms. Integrated tests used the signed corrected Alpha 8 APK, upgraded via adb install -r from code 65 to 71 and launched in 629 ms. This was not an in-app PackageInstaller upgrade.

The installed Apollo service started after elevation. Artemis manual host addition through emulator address 10.0.2.2 succeeded. An earlier host request logged an out-of-order getservercert. After user PIN approval and cold emulator restart the client opened AppView with Desktop, Steam and Virtual Desktop. Desktop launch displayed “Connect HapticBridge to Windows before launching.” See tools/ArtemisLab/ArtemisSession.java and the artemisConnection checks in prepare.py. No Kishi was attached to the emulator. The integrated path requires authenticated companion, VIIPER readiness and initialized USB. No bypass was used.

Automatic discovery, actual streaming, app/game launch, decoding, audio, menus, input, independent grip delivery, hotplug, sustained timing, network recovery and session cleanup remain unverified. Resume with a USB-capable Android client and supported Kishi V2 Pro, pair both services, check controller ownership and repeat Desktop and game sessions including disconnects. Physical Sensa HD is optional. Stable signing, final source restoration, updater selection, installation, rollback and public downloads still require qualification.
