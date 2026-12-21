# Installation qualification • 2.6.4

**Hold stable publication.** Local branch codex/264-installer starts at published 2.6.3 revision ba4c3063a9973db633e27c483190691384eee79d. Public documentation was imported from 032e3b99bc69ea543a34f2f60f05efb76990ae87. No stable assets or tags changed.

## Inputs and packaging

Use installer/Build-Windows.ps1 with a new -Output folder, -Compiler pointing at ISCC 7.1.1, .NET 10 SDK and optional -Feed. Only -UnsignedCandidate allows local unsigned builds. The release path signs the updater's six required binaries, creates the signed package manifest and checks the package and installer with the pinned verifier. Release signing was unavailable in this run. Generate release asset manifests and checksums again after signing.

The per-user installer targets Windows 11 x64. The pinned Microsoft download and SHA-512 come from [Microsoft 10.0 release metadata](https://builds.dotnet.microsoft.com/dotnet/release-metadata/10.0/releases.json). The wizard checks for stable Desktop and Core 10.0 servicing versions and the desktop assembly. Setup uses the existing framework-dependent application in PC Setup mode after runtime detection.

| Unsigned build | Bytes | SHA-256 |
| --- | ---: | --- |
| HapticBridge-2.6.4-Setup-x64.exe | 10539240 | 6f0bd79cedc2fa7bef87a4e94cb2f64b4e19b2c551e40aab15bef33884601c65 |
| HapticBridge-2.6.4-Windows-x64.zip | 11024940 | 193a4f96f3545a6b265bf038287e2ef622fedaa6d14320ead1c066046e5641b5 |

## Measured results

- Release build, Inno compilation and digest readback passed. Extracted 34 ZIP files to a Unicode path with spaces and matched each digest. The verifier accepted the prior signed 2.6.3 Windows payload and rejected the unsigned candidate and installer. No signed 2.6.4 update, elevated replacement or rollback is proven.
- Configured PC inspection found external DS4Windows VIIPER 0.1.9-rc4.6.6, USB/IP 0.9.7.7, Apollo 0.4.6 and HidHide 1.4.181.0. The last was labeled version unverified. The actual runtime check passed. No vendor configuration was deliberately changed.
- Windows regression with live PC Setup and Java interoperability enabled ran 190 tests. 179 passed, 10 failed and the live Apollo host identity test was skipped. Six updater fixtures could not sign because the sandbox certificate store lacks the release identity. Two Apollo peer checks could not inspect local connections. One wireless lifecycle test was denied TCP table access. VIIPER exited before attachment. The virtual endpoint, signal capture and cleanup remain unverified.
- Android host compilation and four suites passed (protocol, update, session and wireless frame). Android signing credentials were unavailable.

## Isolated tests

- Temporary filesystem with fixture archive and versioned PE, not the production VIIPER ZIP. Extraction, missing executable replacement, corrupted file detection, unexpected version rejection, locked file preservation, invalid stage preservation and repair passed. Rollback after a failed second rename and interruption by power loss remain untested.
- Simulated HTTP stream cancellation during transfer, hash rejection, retry, mixed eligibility, approval cancellation, simulated UAC refusal and boot marker tests passed. Simulated runtime rows rejected ASP.NET, Desktop 9 and prerelease 10 and accepted installed Desktop 10.0.5 and 10.0.10.
- No usable isolated Windows VM or Windows Sandbox was available. The session had no approval for GUI launches, elevation or host installation. No actual fresh installation, application launch, runtime download, vendor installation, real UAC refusal, real reboot, installer upgrade, uninstall or live configuration preservation test ran.

## Remaining software checks

Use a disposable Windows 11 x64 environment and the established signing environment. Exercise the normal installer from an ordinary account with and without prerequisites, optional choices, partial installs, repair, cancellation, reboot, custom paths, upgrade, portable launch and uninstall. Verify saved settings, shared components and Apollo/HidHide configuration. Resolve the VIIPER startup failure and rerun the production virtual controller and WASAPI test. Rerun the failed regression cases where TCP inspection and signing are available. Verify signed Windows package, installer, update and rollback, Android identities and release manifests before publishing. Switch download links only when the assets exist. No physical equipment is required.

## Android package checks

The generic NonRoot_gameRelease build produced the wrong application suffix and is excluded. The established NonRoot_gameDebug variant (debuggable false) was built offline with automatic signing disabled for the local build only. Four unsigned APKs passed identity dev.hapticbridge.artemislab.noirdebug, version 2.6.4 / 84, branding, ABI, ZIP integrity and 16 KiB zipalign checks. Each rebuilt libmoonlight-core.so differed from the approved hash. As in the existing packaging tool, the candidate uses that library from each matching 2.6.3 APK after verifying the source APK digest against its release receipt. All 24 native hashes matched. Signing and signer verification remain pending. Use the established package_android_candidate.py workflow for release.
