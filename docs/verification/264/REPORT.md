# HapticBridge 2.6.4 — installation qualification

## Scope and baseline

Published 2.6.3 source revision ba4c3063a9973db633e27c483190691384eee79d; public documentation corrections from 032e3b99bc69ea543a34f2f60f05efb76990ae87 preserved. No new gameplay, haptics, streaming or Android functionality. Maintenance mode resumes.

## Installation and fixes

- Per-user Windows 11 x64 Inno Setup installer, writable custom path, Start Menu/uninstall registration, optional desktop shortcut and launch. The main app is not permanently elevated. Portable ZIP stays framework-dependent.
- Correct x64 .NET Desktop and Core 10.0 servicing detection, including required framework files, official Microsoft runtime URL, pinned SHA-512 and verified Microsoft publisher. Fixed runtime publisher subject and 32-bit installer lookup. Required VIIPER and USB/IP use shared PC Setup; Apollo and HidHide optional and initially unchecked.
- Transactional managed VIIPER repair, required file hashes, version/damage/unverified states, operation lock, download cancellation and retry, vendor elevation cancellation, restart persistence and USB/IP deferred restart exit code. Normal inspection does not create virtual controllers; explicit verification exercises production capture.
- Pinned dependency versions and shared dependencies/configurations preserved. The project's self-signed certificate can still generate Windows trust warnings; optional Apollo installer is unsigned.

## Actual software tests

- Isolated Windows 11 Enterprise LTSC 2024 x64 VM, Secure Boot enabled; initial clean guest had neither .NET nor USB/IP. Runtime installation and recognition, required VIIPER installation, actual USB/IP UAC cancellation with retained VIIPER and USB/IP-only retry, dependency installation, and final installer in-place launch and recognition. Both optional components remained absent.
- The installed 2.6.4 application reported VIIPER 0.1.9-rc4.6.6 and USB/IP 0.9.7.7. An independent guest probe invoked the installed production backend: virtual audio-capable DualSense, WASAPI signal capture and cleanup all passed. Configured host final software capture also passed (885 payloads received/written, no dropped payloads).
- A VM watchdog error occurred during restart; guest recovered to sign-in and final installer successfully ran in place. This is not evidence that every restart situation is qualified.
- Actual pinned VIIPER package repaired empty, corrupted-file and missing-executable directories in isolated host directories. Automated tests also covered invalid stage, locked file, mixed eligibility, active download cancellation, retry, hash rejection, simulated elevation cancellation and persistent restart markers.
- Final full Windows regression suite: **189 succeeded, 0 failed, 1 skipped (opt-in live Apollo host)** out of 190; 1m 51.727s. Includes Java interoperability, signed updater install/commit, locked-file recovery, failed startup rollback, PC Setup and production virtual DualSense/WASAPI. Focused final setup run: 13/13 passed; overlap, not additional unique tests.
- Android host compilation and four suites passed (protocol, update, session and wireless frame). All four APKs independently verified using apksigner, aapt2, zipalign (16 KiB); identity dev.hapticbridge.artemislab.noirdebug, version 2.6.4 / 84, original SHA-256 signer ffd1026ddaba1920d758e7aecb82f3e5061a8209df2b3d3825ab2cee11f4836c. All 24 native library hashes match the approved 2.6.3 baseline; no Android functionality changed.

## Signed Windows assets

| Asset | Bytes | SHA-256 |
| --- | ---: | --- |
| HapticBridge-2.6.4-Setup-x64.exe | 10553400 | db44be525ec91a2b9209a8ee64f882bd03fee967450f44118d5b4a71346d4681 |
| HapticBridge-2.6.4-Windows-x64.zip | 11037751 | 711e79131eea0f460dc5753e5eb8436884928e2bb63888065d3b38cb8b21fea3 |

Pinned HapticBridge release signer CED531310B694CF7EA64FDFBEC8A562B2F010C92 and Windows package manifest verified with the project verifier, including the installer signature. Windows may display an untrusted-publisher warning. Canonical ZIP asset name and existing updater signature/rollback architecture retained; full signed update discovery against the new public release is separate from the updater fixture tests.

## Limits

No physical phone/controller testing or broad device qualification. Windows 10/ARM64, protected paths, all fresh/partial/restart variants, vendor optional components and actual existing Apollo/HidHide configuration preservation, full uninstall, and real vendor driver repair beyond managed VIIPER are not established. Fixture tests are not equivalent to a fresh OS. Integrated Artemis and Sensa HD F/G stay experimental. The installer requires ordinary Windows user action to approve elevation when needed; never bypass platform protections. Portable users must install .NET 10 Desktop Runtime x64 themselves. See release and PC Setup documentation for existing compatibility warnings.
