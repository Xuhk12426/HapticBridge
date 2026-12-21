# PC setup and maintenance

The Windows x64 application requires the [.NET 10 Desktop Runtime](https://dotnet.microsoft.com/en-us/download/dotnet/10.0). Install it before launching HapticBridge. A framework-dependent application cannot install its runtime before it starts.

Open PC Setup to inspect required and optional components. Install individual components or approve the required group. Vendor installers may request elevation. Canceling elevation leaves the component unconfirmed. Refresh after a Windows restart. Review existing incompatible installations with the vendor before changing them. Repair is offered for a damaged driver when its registered version matches the pinned package.

## Package sources

- [VIIPER 0.1.9-rc4.6.6](https://github.com/hbashton/VIIPER/releases/tag/v0.1.9-rc4.6.6) uses the Windows amd64 archive. The pinned SHA-256 and executable product version are checked before placement under the current user's HapticBridge dependencies directory.
- [USB/IP 0.9.7.7](https://github.com/vadimgrn/usbip-win2/releases/tag/v.0.9.7.7) uses the x64 installer. Setup checks its SHA-256 and Windows publisher signature.
- [Apollo 0.4.6](https://github.com/ClassicOldSong/Apollo/releases/tag/v0.4.6) is optional. Its published installer was unsigned during package review. Setup pins its SHA-256 and leaves Windows security prompts enabled. Existing Apollo installations and settings are left alone.
- [HidHide 1.5.230](https://github.com/nefarius/HidHide/releases/tag/v1.5.230.0) is optional. Setup checks its SHA-256 and Windows publisher signature.

The portable VIIPER package supplies the backend without requiring DS4Windows. No external audio mixer is required for native WASAPI capture. The package hashes are pinned in PcSetupService.cs. Review the vendor release, signature and installed component behavior before changing a pin. Never bypass Windows security protections.
