# Automatic updates

> **2.6.2 stable qualification:** upgrade paths from 2.6.1 and Alpha 8 and production updater discovery were verified. Use the signed matching release assets; never relabel alpha binaries as stable or bypass signer validation. See [stable release notes](RELEASE_2.6.2.md) and [qualification report](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.2/HapticBridge-2.6.2-Qualification.md). Fresh driver installation and UAC were not repeated during final qualification.

Mobile checks GitHub Releases for `Xuhk12426/HapticBridge` and offers newer APKs to the user. The flow is check, offer, download, install. Nothing installs without an explicit download confirmation, and the system installer dialog is shown by Android.

## Sources and classes

Feed: `https://api.github.com/repos/Xuhk12426/HapticBridge/releases?per_page=30`. No token is used; unauthenticated rate limits apply and are reported as such. Drafts are skipped. Release assets must be named `HapticBridge-Mobile-<version>-<abi>.apk`; the first supported ABI is used and the release's own SHA-256 digest is required for install.

| Class | Responsibility |
| --- | --- |
| [UpdateVersion.java](../mobile/src/dev/hapticbridge/mobile/UpdateVersion.java) | Parses `v`-prefixed three-part versions with optional dot-separated prerelease tails and compares them per semver precedence. Malformed versions are rejected, not guessed. |
| [UpdateRelease.java](../mobile/src/dev/hapticbridge/mobile/UpdateRelease.java) | Release and asset model. `effective(prereleaseChannel)` reduces a release to its core version on the stable channel. `pickApk(abi)` selects the ABI asset, preferring the exact tag version, then the core version, then a stable name order. |
| [UpdateJson.java](../mobile/src/dev/hapticbridge/mobile/UpdateJson.java) | Feed mapping with the shared [BoundedJson parser](../mobile/hypersense/src/dev/kishilab/diagnostics/BoundedJson.java). The XL metadata validator separately enforces its own schema and byte limit. |
| [UpdatePolicy.java](../mobile/src/dev/hapticbridge/mobile/UpdatePolicy.java) | Channel filter, descending sort by effective version then publish time, and the "newer than installed" check. |
| [UpdateSettings.java](../mobile/src/dev/hapticbridge/mobile/UpdateSettings.java) | Persisted channel, last check time, last result and dismissed tag. The default channel follows the installed version's prerelease suffix. Checks are due when never run or six hours elapsed. |
| [UpdateChecker.java](../mobile/src/dev/hapticbridge/mobile/UpdateChecker.java) | HTTP fetch with 10 s connect and 20 s read timeouts. Maps HTTP failures, rate limits and malformed feeds to user-facing messages. |
| [UpdateDownloader.java](../mobile/src/dev/hapticbridge/mobile/UpdateDownloader.java) | Downloads to cache with resume via Range requests, three attempts with backoff, mandatory SHA-256 verification, atomic rename, and cooperative cancellation. |
| [UpdateInstaller.java](../mobile/src/dev/hapticbridge/mobile/UpdateInstaller.java) | PackageInstaller session install on a worker thread, unknown-sources consent handling, the Android 11+ pending-user-action confirmation launch, and a status broadcast that maps installer statuses to messages. [UpdateInstallStatus.java](../mobile/src/dev/hapticbridge/mobile/UpdateInstallStatus.java) holds the framework-free status decision. |

MainActivity wires these together: an "Updates" group in advanced settings with channel selector, status line and **Check for updates**; an automatic check on startup and in the resume tick loop; one offer dialog per new tag; download progress with cancel and retry; and the install result.

## Channel rules

- **Stable releases**: prerelease-flagged GitHub releases are excluded; versions compare on major.minor.patch only. A prerelease tag published as non-prerelease (for example `v2.5.3-rc3`) still reduces to its core version, so it can never outrank the matching plain release.
- **Stable and prereleases**: all non-draft releases count; full semver including alpha, beta and rc identifiers compares, with prerelease tails ranked below the same core release per semver.
- The installed version's suffix picks the default channel; the user can change it and the choice persists.

## Offer, download and install

Automatic checks run at most every six hours while the app is resumed. A newer release prompts once per tag; dismissing records the tag so the same release is not re-offered, and the status line keeps showing the latest known state. Manual checks always show the result, including "already up to date".

Download runs on a single-threaded worker with a progress dialog and cancel. The partial file resumes across attempts and cancellations. A completed download must match the release digest or it is rejected; an empty digest fails the install rather than skipping verification. Retries are offered on failure; cancel stops cleanly and leaves the partial file for a later resume.

Install uses `PackageInstaller` with `MODE_FULL_INSTALL` and requires the unknown-sources permission, directing the user to the system settings screen when it is missing. The session stream runs on the update worker so the UI never blocks. On Android 10 the system shows its own confirmation and the final status arrives by broadcast; on Android 11 and newer the first broadcast is `STATUS_PENDING_USER_ACTION`, and the app launches the confirmation intent from `Intent.EXTRA_INTENT` while keeping the receiver registered for the final status. Both paths report the outcome with a plain-language message. Two known failure modes are surfaced explicitly:

- **Signature mismatch**: release APKs are signed with the release key, while local debug builds use the local debug key. Installing a release over a debug build fails; both directions are reported clearly. The same applies in reverse for release-signed builds receiving debug APKs.
- **Artemis-integrated builds**: the integrated build shares this package name and adds the PcView activity. A public update replaces the package, removing the integrated library. The offer dialog warns about this when the integrated build is detected.

## Testing

[UpdateTests.java](../mobile/tests/UpdateTests.java) runs inside [Build-Apk.ps1](../mobile/Build-Apk.ps1) and covers version parsing and ordering, channel selection, published-time tiebreaks, ABI asset selection boundaries, the JSON parser against a feed fixture with escapes and malformed entries, settings round-trips and the check interval, the installer status decision (success, pending user action, failure), plus progress percentage and byte formatting. The parser was additionally smoke-tested against the live release feed during implementation.

## Operator notes

- Releases must keep the `HapticBridge-Mobile-<version>-<abi>.apk` asset naming and GitHub's per-asset digests for verification to work.
- The GitHub API is unauthenticated; heavy check frequency can hit rate limits, which the app reports rather than retrying silently.
- The updater never downloads or installs without user confirmation of the offer.