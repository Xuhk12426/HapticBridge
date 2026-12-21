# HapticBridge 2.6.4 installation maintenance

**Maintenance release.** Windows installer and portable ZIP are signed by the established project identity. No physical phone or controller qualification was performed; the software-only installation and backend checks are recorded below.

## Windows 11 x64

**Recommended — HapticBridge-2.6.4-Setup-x64.exe**

Start normally under your own Windows account. Choose a writable install folder or accept the per-user default. Keep portable copies separate. For an installer upgrade, close HapticBridge and use the same directory. Start Menu registration is automatic. A desktop shortcut and launch at completion are optional.

If .NET 10 Desktop Runtime x64 is missing, approve the Microsoft download. Setup checks its SHA-512 and Microsoft Authenticode signature. On cancellation, retry Setup. If a restart is requested, restart Windows first. Windows can display publisher warnings for the project's self-signed certificate. Keep Windows protections enabled.

Review the selected dependencies. VIIPER 0.1.9-rc4.6.6 and USB/IP 0.9.7.7 are required. Apollo 0.4.6 for streaming and HidHide 1.5.230.0 for visibility management start unchecked. The Apollo installer is unsigned. Vendor installers can request elevation. Leave existing configurations intact. Use [PC Setup](PC_SETUP.md) for verification, cancellation and repair.

**Advanced alternative — HapticBridge-2.6.4-Windows-x64.zip**

Install [Microsoft .NET 10 Desktop Runtime x64](https://dotnet.microsoft.com/en-us/download/dotnet/10.0) yourself, extract the complete ZIP to a writable directory and start HapticBridge.exe. Base .NET and ASP.NET alone are insufficient.

## Android and maintenance

Version 2.6.4, code 84. The existing arm64-v8a, armeabi-v7a, x86 and x86_64 structure and application identity are retained. No gameplay or streaming changes. All [2.6.3 compatibility cautions](RELEASE_2.6.3.md) still apply.

See the [qualification record](verification/264/REPORT.md). Maintenance remains in effect.

## Qualification and remaining limitations

Clean Windows 11 Enterprise LTSC x64 VM: runtime and required dependency installation, real UAC refusal/retry, final installer in-place launch and recognition, and production virtual DualSense/WASAPI capture and cleanup passed. Optional Apollo and HidHide remained absent. Actual managed VIIPER empty, corrupted and missing-executable repair passed on an isolated host directory. A VM watchdog error occurred on restart; Windows returned to sign-in and the final installer passed in-place checks. Protected custom paths, exhaustive fresh/reboot variants, actual optional vendor repairs and existing third-party configuration preservation, full uninstallation and physical Android/controller verification are not established by this run. Preserve all earlier hardware/firmware and network warnings.
