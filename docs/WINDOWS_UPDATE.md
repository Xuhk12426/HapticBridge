# Windows automatic updates

> **2.6.2 stable qualification:** upgrade paths from 2.6.1 and Alpha 8 and production updater discovery were verified. Use the signed matching release assets; never relabel alpha binaries as stable or bypass signer validation. See [stable release notes](RELEASE_2.6.2.md) and [qualification report](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.2/HapticBridge-2.6.2-Qualification.md). Fresh driver installation and UAC were not repeated during final qualification.

The Windows app checks GitHub Releases for `Xuhk12426/HapticBridge` and offers newer builds to the user. The flow mirrors the Android updater: check, offer, download, verify, stage, then install through a separate updater process only after explicit approval. Nothing downloads or installs without the user confirming the offer.

## Sources and classes

Feed: `https://api.github.com/repos/Xuhk12426/HapticBridge/releases?per_page=30`. No token is used; unauthenticated rate limits apply and are reported as such. Windows packages are named `HapticBridge-<version>-Windows-x64.zip` and the release's own SHA-256 digest is required.

| Class | Responsibility |
| --- | --- |
| [UpdateVersion.cs](../src/HapticBridge.Setup/Updates/UpdateVersion.cs) | Parses `v`-prefixed three-part versions with optional dot-separated prerelease tails and compares them per semver precedence, identical to the Android `UpdateVersion`. Malformed versions are rejected, not guessed. |
| [UpdateRelease.cs](../src/HapticBridge.Setup/Updates/UpdateRelease.cs) | Release and asset model. `Effective(prereleaseChannel)` reduces a release to its core version on the stable channel. `PickWindowsAsset()` selects the Windows asset, preferring the exact tag version, then the core version, then a stable name order. |
| [UpdateJson.cs](../src/HapticBridge.Setup/Updates/UpdateJson.cs) | Feed mapping over `System.Text.Json`; malformed feeds and unexpected shapes raise a safe `UpdateCheckException`. |
| [UpdatePolicy.cs](../src/HapticBridge.Setup/Updates/UpdatePolicy.cs) | Channel filter, descending sort by effective version then publish time, and the "newer than installed" check. |
| [UpdateSettings.cs](../src/HapticBridge.Setup/Updates/UpdateSettings.cs) | Persisted channel, last check time, last result and dismissed tag in `settings.json`. The default channel follows the installed version's prerelease suffix. Checks are due when never run or six hours elapsed. |
| [UpdateChecker.cs](../src/HapticBridge.Setup/Updates/UpdateChecker.cs) | HTTP fetch with a 30 s timeout. Maps network failures, rate limits, missing feeds and HTTP errors to user-facing messages. A failed check never yields an offer. |
| [UpdateDownloader.cs](../src/HapticBridge.Setup/Updates/UpdateDownloader.cs) | Downloads to the update root with resume via Range requests, three attempts with bounded exponential backoff and per-attempt timeouts, mandatory SHA-256 verification, atomic rename, and cooperative cancellation. A missing or empty digest fails before fetching. |
| [UpdateSignature.cs](../src/HapticBridge.Setup/Updates/UpdateSignature.cs) | Verifies the PE signature through Windows, checks the verified signer against the established HapticBridge certificate, and validates its code-signing chain. |
| [UpdatePackageManifest.cs](../src/HapticBridge.Setup/Updates/UpdatePackageManifest.cs) | Verifies the RSA-signed manifest and SHA-256 of every package file, including configuration and third-party libraries. Missing and unexpected files are rejected. |
| [UpdateInstaller.cs](../src/HapticBridge.Setup/Updates/UpdateInstaller.cs) | The transactional installer: safe extraction (traversal, symlinks and reparse points rejected), package validation, stopping processes owned by the installation, backup, replace with retries, restart, health verification, commit, rollback, lock handling and recovery of interrupted transactions. |
| [SelfUpdateService.cs](../src/HapticBridge.Setup/Updates/SelfUpdateService.cs) | Orchestrates check, offer selection, staged download and the external updater launch; records the heartbeat the health probe reads. |
| [UpdatesViewModel.cs](../src/HapticBridge.UI/ViewModels/UpdatesViewModel.cs) | UI state for the Updates section: channel, latest version, status, progress, and the startup check that defers while a controller session runs. |

`App.xaml.cs` wires these together: the Updates section in the main window, an automatic check on startup when due (deferred while gameplay is active), one offer per tag with dismissal, and the approval dialog before any download. The install itself runs in a separate `HapticBridge.exe --apply-self-update` process so the files being replaced are not in use.

## Channel rules

Identical to Android:

- **Stable releases**: prerelease-flagged GitHub releases are excluded; versions compare on major.minor.patch only. A prerelease tag published as non-prerelease (for example `v2.5.3-rc3`) still reduces to its core version, so it can never outrank the matching plain release.
- **Stable and prereleases**: all non-draft releases count; full semver including alpha, beta and rc identifiers compares, with prerelease tails ranked below the same core release per semver.
- The installed version's suffix picks the default channel; the user can change it and the choice persists.

## Offer, download and install

Automatic checks run at most every six hours. A newer release prompts once per tag; dismissing records the tag so the same release is not re-offered. Manual checks always show the result, including "already up to date". Network failures never produce an offer.

Download runs off the UI thread with progress, cancel and retry. The partial file resumes across attempts and cancellations. A completed download must match the release digest or it is rejected and the partial file is discarded.

After approval, the package is downloaded, checked against the release SHA-256, safely extracted, and validated using Authenticode and the signed file manifest. Validation runs again before any installation changes while the staged files are held open. A failure stops the update. The app then:

1. Launches the external updater process (elevated only when the installation directory is not writable).
2. Stops processes owned by the installation directory, waits for their exit, and backs up every file that will be replaced.
3. Replaces the files, restarts the app, and verifies health through the heartbeat the new instance writes.
4. Commits by clearing the transaction state and backup, or rolls back from the backup on any failure.

Persistent transaction state (`transaction.json`, `lock.json`) lives in the update root, so an interrupted install is recovered on the next launch: a staged transaction is discarded, an applied transaction is probed and committed when healthy or rolled back when not. User data (settings, controller pairing, haptic profiles, Apollo associations, VIIPER configuration) lives outside the installation directory and is never touched. Portable installs work because every path is derived from the running executable's directory.

## Testing

- [WindowsUpdateTests.cs](../tests/HapticBridge.Tests/WindowsUpdateTests.cs) covers semver ordering and rejection, channel filtering, asset selection, settings persistence, feed parsing and error mapping, download retry, cancel, resume, digest and corruption rejection, signature and extraction safety, in-place install, rollback, recovery, lock prevention, locked-file handling and session deferral. These run in-process with mocked HTTP and real filesystem transactions.
- [WindowsUpdateEndToEndTests.cs](../tests/HapticBridge.Tests/WindowsUpdateEndToEndTests.cs) runs real Authenticode-signed binaries through two isolated temporary installations: a successful commit and an induced locked-file failure with rollback. The user's actual installation is never touched.

## Operator notes

- Releases must keep the `HapticBridge-<version>-Windows-x64.zip` asset naming and GitHub's per-asset digests for verification to work.
- Sign the six required HapticBridge binaries with the established certificate, then run `tools/New-UpdatePackageManifest.ps1 -PackageDirectory <publish-directory>` before archiving. The same existing RSA key signs the manifest. Check the extracted package with `dotnet run --project tools/VerifyWindowsPackage -- <publish-directory>`.
- The established certificate is self-signed. The verifier accepts its otherwise-untrusted root only after checking the verified signer against the pin and validating the code-signing chain. No system trust-store changes are required. Older updaters can install packages with the additional manifest. The corrected updater rejects older packages that lack it.
- The GitHub API is unauthenticated; heavy check frequency can hit rate limits, which the app reports rather than retrying silently.
- The updater never downloads or installs without user confirmation of the offer, and elevation is requested only when the installation directory is not writable.
