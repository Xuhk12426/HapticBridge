# PC setup and maintenance

> [!IMPORTANT]
> **Portable ZIP prerequisite — install .NET 10 Desktop Runtime (Windows x64) BEFORE launching HapticBridge.** [Official Microsoft download](https://dotnet.microsoft.com/en-us/download/dotnet/10.0). Select **.NET Desktop Runtime 10.x → Windows → x64** (not just the .NET Runtime or ASP.NET Core Runtime). The Windows ZIP does not bundle .NET; PC Setup cannot open until the runtime is installed.

### Current 2.6.5 installer

Use the per-user installer from a normal Windows 11 x64 account. Pick a writable folder separate from portable copies. Keep the default location for upgrades. Only vendor packages may request elevation. Leave Apollo and HidHide unchecked for standalone use. The installer and portable app share the same PC Setup service.

On an older registered per-user installation, Setup detects the upgrade and keeps its installation folder. Existing verified HapticBridge desktop shortcuts are refreshed; unrelated shortcuts are left unchanged. If no HapticBridge shortcut is found, Setup offers an unchecked creation option separately from first-time installation. Same-version repair does not create a new shortcut; downgrades and unsupported installation layouts are refused.

Choose **Cancel setup** during a download. Once a vendor installer opens, cancel in that window and wait for it to finish. Refresh and select the component again to retry. Close programs holding VIIPER files before repair. Managed replacement preserves the previous directory. A restart request means restart Windows, then refresh. Reopening the app alone does not count.

**Test virtual DualSense and audio** creates a temporary controller and plays a test signal. End any active session first. Normal checks do not create a controller. A successful probe applies to that session only. It does not verify Apollo streaming or HidHide rules.

Uninstall through Installed apps. Settings, pairings, profiles, diagnostics, managed and external dependencies remain. See [current qualification boundaries](RELEASE_2.6.5.md).

### Published 2.6.3

Open PC Setup to inspect required and optional components. Install individual components or approve the required group. Vendor installers may request elevation. Canceling elevation leaves the component unconfirmed. Refresh after a Windows restart. Review existing incompatible installations with the vendor before changing them. Repair is offered for a damaged driver when its registered version matches the pinned package.

## Package sources

- [VIIPER 0.1.9-rc4.6.6](https://github.com/hbashton/VIIPER/releases/tag/v0.1.9-rc4.6.6) uses the Windows amd64 archive. The pinned SHA-256 and executable product version are checked before placement under the current user's HapticBridge dependencies directory.
- [USB/IP 0.9.7.7](https://github.com/vadimgrn/usbip-win2/releases/tag/v.0.9.7.7) uses the x64 installer. Setup checks its SHA-256 and Windows publisher signature.
- [Apollo 0.4.6](https://github.com/ClassicOldSong/Apollo/releases/tag/v0.4.6) is optional. Its published installer was unsigned during package review. Setup pins its SHA-256 and leaves Windows security prompts enabled. Existing Apollo installations and settings are left alone.
- [HidHide 1.5.230](https://github.com/nefarius/HidHide/releases/tag/v1.5.230.0) is optional. Setup checks its SHA-256 and Windows publisher signature.

The portable VIIPER package supplies the backend without requiring DS4Windows. No external audio mixer is required for native WASAPI capture. The package hashes are pinned in PcSetupService.cs. Review the vendor release, signature and installed component behavior before changing a pin. Never bypass Windows security protections.

## Troubleshooting and compatibility limits

- **Windows:** Windows 11 x64 is the recommended target. Windows 10, ARM64, non-Windows hosts and unusual driver/security configurations are not qualified for 2.6.5; automatic PC Setup requires x64 Windows. A fresh USB/IP driver installation requires administrator approval.
- **PC Setup:** In historical 2.6.4 testing, a clean Windows 11 VM passed required installation, UAC cancellation/retry, launch, recognition and virtual DualSense/WASAPI capture, with managed VIIPER repair tested separately. Exhaustive reboot scenarios, optional vendor repairs and Apollo/HidHide configuration preservation remain unverified. 2.6.5 passed signed isolated upgrade and recovery tests; interactive installation remains a manual validation item. Normal detection does not claim operational readiness. Do not disable Secure Boot, Memory Integrity, antivirus or signature checks.
- **Android:** Android 10 or later with USB host/OTG and the correct APK architecture is required. Most modern phones use arm64-v8a. Sideloading may require permission for the installer app; USB permission, OTG, background restrictions and OEM behavior vary. Final 2.6.5 physical installation and broad device coverage remain unverified.
- **Haptics:** Kishi V2 Pro Profile E is the established route from earlier physical testing. Profile G output was physically confirmed with V2 Pro in Horizon Forbidden West on Alpha 5; this is not final stable physical qualification. F/G, Kishi Ultra/V3 Pro/V3 Pro XL and integrated Artemis/Apollo streaming remain experimental and device/firmware-dependent; haptics may be inaccurate or absent. Controller input does not guarantee native haptics; not every game supports DualSense haptic audio.
- **Networking and coexistence:** use the same local network or a PC hotspot. Firewalls, guest-network isolation, VPNs, competing virtual-controller/remapping tools and streaming hosts can interfere. Standalone play does not require Apollo or HidHide.
- **Security and updates:** Windows packages use the project's self-signed certificate; Windows may display an untrusted-publisher warning. The optional pinned Apollo installer is unsigned. Verify published checksums and do not bypass security protections. Signed updater validation and transactional updater tests passed; full release-specific network update and rollback remain unverified; preserve existing settings and report failures rather than bypassing signature validation.

If setup reports success but a controller or audio endpoint is missing, use the HapticBridge end-to-end test and the vendor's diagnostic guidance. Do not remove existing drivers or configurations blindly. See [2.6.5 release notes](RELEASE_2.6.5.md).
