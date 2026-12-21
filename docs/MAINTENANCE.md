# Maintenance status

**HapticBridge 2.6.3 is the current stable release. Active feature development is paused.**

After the full Windows and Android frontend rewrite and eight alpha iterations, I'm taking a break from active development and shifting to maintenance. The project remains available and issues are welcome; this is not a promise of a response time or release schedule.

The 2.6.4 candidate is restricted to installation and dependency maintenance. Stable remains 2.6.3 until the [software checks](RELEASE_2.6.4.md) pass. No feature cycle is scheduled.

## Scope

Maintenance prioritizes reproducible functional regressions, security, installation and update reliability, and necessary compatibility fixes. 2.6.3 restored integrated PC Setup; further maintenance releases are not scheduled. Avoid speculative rewrites, new features and unnecessary releases during this period.

Use [v2.6.3](https://github.com/Xuhk12426/HapticBridge/tree/v2.6.3) as the released baseline and preserve the immutable release tag and signed assets. The default branch contains older source and website history; use the immutable release tag as the exact published source baseline. Never overwrite the existing signing identity or commit keys, credentials or private diagnostic logs.

## Future work (not scheduled)

2.7.0 may revisit the Android Sensa HD provider gap, locally authored haptics and spatial haptic reconstruction/calibration. These are research directions rather than a commitment to a complete SDK or universal controller support. Physical validation on supported hardware is needed.

## Reporting issues

Open a [GitHub issue](https://github.com/Xuhk12426/HapticBridge/issues) with Windows/Android and app versions, phone/controller model, play mode, network route, expected behavior, actual behavior and reproducible steps. Attach redacted logs if useful; exclude PINs, saved pairing tokens and personal information.

[Latest release](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.3) · [Known limitations](RELEASE_2.6.3.md#known-limitations--read-before-installing)
