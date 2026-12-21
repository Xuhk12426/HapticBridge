# HapticBridge 2.6.3 — PC Setup maintenance release

> [!IMPORTANT]
> **Windows prerequisite — install .NET 10 Desktop Runtime (Windows x64) BEFORE launching HapticBridge.** [Official Microsoft download](https://dotnet.microsoft.com/en-us/download/dotnet/10.0). Select **.NET Desktop Runtime 10.x → Windows → x64** (not just the .NET Runtime or ASP.NET Core Runtime). The Windows ZIP does not bundle .NET; PC Setup cannot open until the runtime is installed.

Published stable release: [2.6.3](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.3). This is a maintenance update, not a new haptics engine or streaming release.

## Downloads and first launch

- [Windows x64 ZIP](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.3/HapticBridge-2.6.3-Windows-x64.zip)
- Android APKs: [ARM64](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.3/HapticBridge-Mobile-2.6.3-arm64-v8a.apk) (most phones), [ARM32](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.3/HapticBridge-Mobile-2.6.3-armeabi-v7a.apk), [x86](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.3/HapticBridge-Mobile-2.6.3-x86.apk), [x86-64](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.3/HapticBridge-Mobile-2.6.3-x86_64.apk).
- [SHA-256 checksums](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.3/SHA256SUMS.txt) · [Published qualification report](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.3/HapticBridge-2.6.3-Qualification.md) · [Corresponding source](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.3/HapticBridge-2.6.3-Corresponding-Source.zip)

1. Install Microsoft's x64 **.NET 10 Desktop Runtime** first. If the app will not open, verify the runtime and extract the complete ZIP to a normal folder; do not run it from inside the ZIP.
2. Launch HapticBridge and open **PC Setup**. Review and approve missing VIIPER and USB/IP components. Windows may request administrator approval. Restart if required, reopen HapticBridge and refresh status.
3. Apollo and HidHide are optional. Install the matching Android APK, allow USB access/enable OTG if needed, and pair on a shared local network or PC hotspot.
4. Test controller input and the Windows end-to-end haptic cues before launching a game. See [PC Setup](PC_SETUP.md) for recovery guidance.

## Known limitations — read before installing

- **Windows:** Windows 11 x64 is the recommended target. Windows 10, ARM64, non-Windows hosts and unusual driver/security configurations are not qualified for 2.6.3; automatic PC Setup requires x64 Windows. A fresh USB/IP driver installation requires administrator approval.
- **PC Setup:** fresh Windows installation, real vendor repair, UAC cancellation, restart/recovery and Apollo configuration preservation are unverified. A component marked compatible is not proof that its driver can load or create a working virtual controller. Existing mismatched dependency versions require manual review; partial installations may need vendor-guided repair. Do not disable Secure Boot, Memory Integrity, antivirus or signature checks to make setup work.
- **Android:** Android 10 or later with USB host/OTG and the correct APK architecture is required. Most modern phones use arm64-v8a. Sideloading may require permission for the installer app; USB permission, OTG, background restrictions and OEM behavior vary. Fresh 2.6.3 emulator/physical installation and broad device coverage are unverified.
- **Haptics:** Kishi V2 Pro Profile E is the established route from earlier physical testing. F/G, Kishi Ultra/V3 Pro/V3 Pro XL and integrated Artemis/Apollo streaming remain experimental and device/firmware-dependent; haptics may be inaccurate or absent. Controller input does not guarantee native haptics; not every game supports DualSense haptic audio.
- **Networking and coexistence:** use the same local network or a PC hotspot. Firewalls, guest-network isolation, VPNs, competing virtual-controller/remapping tools and streaming hosts can interfere. Standalone play does not require Apollo or HidHide.
- **Security and updates:** Windows packages use the project's self-signed certificate; Windows may display an untrusted-publisher warning. The optional pinned Apollo installer is unsigned. Verify published checksums and do not bypass security protections. Signed 2.6.3 in-place updates and rollback are not release-specifically qualified; preserve existing settings and report failures rather than bypassing signature validation.

## Verification

Release-reported results: 173 Windows regression tests passed, 11 skipped; Android host tests and headless UI checks passed; configured-PC virtual DualSense and production WASAPI capture passed. Windows package and all four Android APK signatures and hashes were reported verified. These are not clean-install or physical-device results. No dependency vendor installer was executed during the configured-PC test. No physical phone/controller testing was performed for 2.6.3. Earlier 2.6.2 physical acceptance applies only to the tested setup. Android source behavior is unchanged apart from version metadata.

The prepublication [tagged qualification record](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.3/docs/verification/263/REPORT.md) reflects the earlier unsigned candidate; the [published release notes](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.3) report later package signing/hash verification, with the other installation and update gaps still disclosed. This post-release documentation clarification does not change the tag or assets.

[Report an issue](https://github.com/Xuhk12426/HapticBridge/issues) with app/OS versions, phone/controller/firmware, dependency versions, network/play mode, reproduction steps and redacted logs. Never include pairing secrets or credentials.
