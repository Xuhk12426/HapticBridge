# Integrated Artemis development status

## 2.6.5 — current stable (streaming experimental)

[Download 2.6.5](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.5). Integrated Artemis remains experimental. This release improves controller attachment and wireless recovery, Android hotspot policy and readiness. Final stable device-specific, network and optional Artemis configurations remain manual validation items; see [release qualification](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.5/HapticBridge-2.6.5-Qualification.md).

## Historical 2.6.2 / Alpha 8 streaming verification

[Download 2.6.2](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.2). Integrated Artemis remains experimental. The owner confirmed physical feature acceptance on Alpha 8 with their Kishi V2 Pro setup, including the restored interfaces and controller/streaming functionality. This supersedes the earlier pending owner checklist, not all historical untested configurations.

Artemis/Apollo provides video and ordinary game audio; HapticBridge uses authenticated controller forwarding, exclusive VIIPER ownership and dedicated haptic audio capture. Alpha 8 improves physical key and trigger forwarding, neutral release/recovery, bounded preparation and stream teardown when leaving streaming without unpairing. USB readiness is separate from streaming availability. The PC hotspot worked in owner testing; direct Wi-Fi may remain network-dependent. No universal hardware or long-duration network qualification is claimed.

See [Alpha 8 evidence](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/docs/ALPHA8.md), [stable qualification](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.2/HapticBridge-2.6.2-Qualification.md) and [known limitations](KNOWN_ISSUES_2.6.2.md).

## Historical checkpoints

The former 2.5.x status and emulator verification are preserved in [the historical status document](https://github.com/Xuhk12426/HapticBridge/blob/ee249ce7dc6c7f4012da8ce4504956286061bca1/docs/ARTEMIS_STATUS.md). Those results refer to older builds and should not be treated as the current release status.
