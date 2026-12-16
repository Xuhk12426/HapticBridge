# HapticBridge 2.6.0 Alpha 3

Alpha 3 adds Windows automatic updates, mirroring the Android updater design. The app checks GitHub Releases at most once every six hours, offers the newest release for the selected channel, downloads the matching Windows package, verifies its SHA-256 digest and Authenticode signature against the pinned HapticBridge signing identity, and installs through a separate updater process only after explicit approval. The stable channel follows the established 2.5.3 release line; the prerelease channel follows the alpha line. Each release offers one dismissible prompt, and the choice persists until the next release. Network failures never produce an offer.

The install is transactional:

| Stage | Behaviour |
| --- | --- |
| Stage | Download resumes across attempts and cancellations; a missing or empty digest fails before fetching; the archive is extracted into an isolated staging directory with traversal, symlink and reparse-point entries rejected |
| Verify | Required binaries and runtime configuration must be present and Authenticode-signed by the pinned HapticBridge certificate; anything else is rejected |
| Apply | The installation is backed up, files replaced with bounded retries, the app restarted and health verified through the heartbeat the new instance writes |
| Commit or roll back | The transaction commits only after a healthy restart; any failure restores the backup. Persistent transaction state lets an interrupted install be recovered or rolled back on the next launch |

A live lock prevents two updates from running at once, processes are stopped only when their executable lives inside the installation directory, elevation is requested only when that directory is not writable, and portable installs work because every path derives from the running executable. User settings, controller pairing, haptic profiles, Apollo associations and VIIPER configuration live outside the installation directory and are never touched. The Android updater is unchanged in this release.

## Compatibility

No haptics or controller changes in Alpha 3. Profile E remains the preferred path for Kishi V2 Pro; Profile F remains opt-in for Kishi V3 Pro (Sensa HD); Ultra and XL remain disabled. See the [Sensa HD handoff](2.6.0-SENSA-HD-HANDOFF.md) and [Alpha 2 notes](RELEASE_2.6.0-alpha.2.md) for the compatibility matrix and remaining physical acceptance work.

## Verification scope

- Windows suite: 195 tests, 187 passed, 0 failed, 8 platform-conditional skips (166-test Alpha 2 baseline plus 27 updater unit tests and 2 end-to-end tests). The unit tests cover semver ordering, channel filtering, asset selection, settings persistence, feed parsing and error mapping, download retry/cancel/resume/digest rules, signature and extraction safety, install, rollback, recovery, lock prevention, locked-file handling and session deferral, using mocked HTTP and real filesystem transactions.
- End-to-end: real Authenticode-signed binaries were installed through two isolated temporary installations representing two versions — a successful commit and an induced locked-file failure with rollback. The user's actual installation was not touched.
- Android: the Android source is unchanged in this release (version metadata only). The mobile host suite was run on the unchanged updater code.
- The stable release designation is unchanged: 2.5.3-rc3 remains the latest stable release, and publishing Alpha 3 does not modify it.
- No physical controller measurements were made for Alpha 3. The Windows updater install path was exercised end-to-end in temporary installations; a real end-user upgrade over a live installation remains an acceptance step for the next release cycle.

Continue using [2.5.3 stable](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.3-rc3) for the established release. See the [Windows updater documentation](WINDOWS_UPDATE.md) for the implementation and operator notes.