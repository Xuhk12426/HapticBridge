# HapticBridge 2.6.0 Alpha 2

Alpha 2 adds Android automatic updates. The app checks GitHub Releases at most once every six hours, offers the newest release for the selected channel, downloads the matching per-ABI APK and verifies it against the published SHA-256 digest before installing through PackageInstaller. The stable channel follows the established 2.5.3 release line; the prerelease channel follows the alpha line. Each release offers one dismissible prompt, and the choice persists until the next release.

An independent audit of the updater found two blocking issues, both fixed and covered by regression tests:

| Finding | Severity | Fix |
| --- | --- | --- |
| On Android 11 and newer the first install broadcast is `STATUS_PENDING_USER_ACTION`; the receiver treated it as a terminal failure and unregistered, so the install silently stalled before the system confirmation | High | The receiver launches the confirmation intent from `EXTRA_INTENT` and stays registered until the final status arrives; the status decision lives in `UpdateInstallStatus` with regression coverage |
| The downloaded APK was streamed into the install session on the main thread, an ANR risk for roughly 60 MB transfers | High | Install runs on the update worker thread and only result callbacks return to the main thread |

Downloads keep resume support, retry with exponential backoff, mandatory digest verification and atomic placement. Update offers appear only for releases whose digest and size are published, so a partial or tampered release cannot be installed. The updater uses runtime package identity, so both the standalone and the integrated Artemis builds update themselves.

## Compatibility

| Controller | Alpha haptics |
| --- | --- |
| Kishi V2 Pro (HyperSense) | Profile E remains the preferred path. Its packet and waveform parity fixtures passed. |
| Kishi V3 Pro (Sensa HD) | Profile F remains opt-in for HID PID 0724, interface 4 with 64-byte interrupt endpoints 04/84, and operator-confirmed firmware 2.0.0.0. |
| Kishi Ultra (Sensa HD) | Disabled. Independent work reports 0x0E streaming on PID 071a, interface 4, endpoints 05/85. That differs from the V3 Pro pair and the historical interface-3 PCM attempt. [Moonlight Harmony field report](https://github.com/AlkaidLab/moonlight-harmony/issues/181) · [Moonlight V+ R source](https://github.com/peterHPY/moonlight-vplus-r) |
| Kishi V3 Pro XL (Sensa HD) | Disabled. OpenNOW identifies HID PID 0727. Another Windows product claims PCM haptics for the XL, with no published Android wire trace or firmware qualification found. [OpenNOW experiment](https://github.com/OpenCloudGaming/OpenNOW/pull/1125) · [KishiBridge 1.0.5](https://www.axixi.top/products/kishibridge/) |

The historical 4 kHz raw PCM packetizer and phase-continuous 3→4 kHz stereo resampler remain available as host research tools. No qualified device binding exists for raw USB output.

## Verification scope

- Automated mobile host suites passed, including the new installer status decision regression test and the full updater suite (semver ordering, channel selection, settings persistence, feed parsing, downloader retry/resume/digest rules). Windows interoperability ran 166 tests: 158 passed, 0 failed, 8 platform-conditional skips.
- API 29 emulator smoke passed for the standalone build and for the release-signed x86_64 combined APK, including an in-place upgrade from version code 64 to version code 65. All four released APKs verified against the established signing certificate and the pinned native-library hashes. The Windows ZIP uses the established self-signed HapticBridge certificate. See the accompanying build manifest for package checks and upstream Artemis test results.
- The stable release designation is unchanged: 2.5.3-rc3 remains the latest stable release, and publishing Alpha 2 does not modify it.
- No physical controller measurements were made for Alpha 2. Effective duration, USB round-trip distribution, audible and tactile output, in-game behavior, grip mapping and actuator safety margins still require physical testing. Updater install confirmation was exercised on the emulator only; the system confirmation dialog on physical devices remains an acceptance requirement.

Continue using [2.5.3 stable](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.3-rc3) for the established release. See the [Sensa HD handoff](2.6.0-SENSA-HD-HANDOFF.md) for the remaining work.