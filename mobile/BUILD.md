# Build and install HapticBridge Mobile

Run PowerShell 7 on Windows. This branch contains Mobile and its HyperSense module, license notice, and host fixtures. It builds independently of the archived lab tree. Use Microsoft JDK 17 (verified with 17.0.21.1), Android SDK platform 29 and Android build-tools 35.0.0. The toolchain directory must contain subdirectories jdk17, platform29 and buildtools35.

From the repository root, pass your toolchain's absolute path:

```powershell
& ./mobile/Build-Apk.ps1 -Toolchain 'C:/path/to/kishi-android-toolchain'
```

The script compiles Java, runs ProtocolTests, PcmTests and SessionTests, produces DEX, aligns the APK, signs with a dedicated local debug key and verifies the v3 signature for API 29. The key stays under the toolchain unless overridden with -DebugKey. Use the same local key to install an update over a previous Mobile build. Keep keystores outside Git. The APK, SHA-256 sidecar and generated stereo fixture are in mobile/build/.

Use a locally built APK with your own development signing key. The signed public APK is provided on the release page. For pairing and setup, see the [release README](../README.md).
