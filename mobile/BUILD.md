# Build and install HapticBridge Mobile

For the current integrated 2.6.2 release, see [the frontend build guide](../docs/FRONTENDS.md) and use the tagged source or stable maintenance branch. The following commands use a separate QA identity; substitute the APK actually produced by the build. The instructions below cover the standalone QA application only. It keeps its separate application ID and debug identity.

Use PowerShell 7, JDK 17, Gradle 8.13 and Android SDK platform 36. Set ANDROID_HOME to the SDK root. The host toolchain directory also needs jdk17, platform29 and buildtools35 for the Java fixtures and signing. Run from the 2.x checkout with Gradle on PATH or supply a compatible gradlew.bat with -Gradle. Add -HostOnly to skip Android packaging.

From a separate checkout of the 2.x branch, pass your toolchain's absolute path:

```powershell
& ./mobile/Build-Apk.ps1 -Toolchain 'C:/path/to/kishi-android-toolchain'
```

The script compiles Java, runs the Android host regression suites including Profile G PCM translation and timeline tests, uses Gradle to compile the Compose frontend and assemble an aligned APK, signs with a dedicated local debug key and verifies the v3 signature for API 29. The key stays under the toolchain unless overridden with -DebugKey. Use the same local key to install an update over a previous Mobile build. Keep keystores outside Git. The APK, SHA-256 sidecar and generated stereo fixture are in mobile/build/.

From the 2.x checkout, with the Vivo connected by wired debugging and no other wired ADB device:

```powershell
$adb = 'C:/platform-tools/adb.exe'
& $adb -d devices
$qaApk = 'C:/path/to/generated-qa.apk' # Substitute the APK produced by the build.
& $adb -d install -r $qaApk
& $adb -d push ./mobile/build/stereo-fixture.wav /sdcard/Download/hapticbridge-stereo-fixture.wav
& $adb -d shell am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file:///sdcard/Download/hapticbridge-stereo-fixture.wav
& $adb -d shell am start -W -n dev.hapticbridge.mobile/.MainActivity
Get-FileHash $qaApk -Algorithm SHA256
```

Undock the controller and turn off OTG if wired debugging fails to enumerate. After installation, disconnect the PC cable and enable OTG before docking the Kishi. Use the owner checklist in the [Alpha 8 verification record](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/docs/ALPHA8.md) when testing hardware.

## Historical Phase 3 wireless verification

These instructions document the older 2.0.3 lab workflow, not the current 2.6.2 user interface.

1. Open the Phase 3 Windows executable from the build folder with its adjacent DLLs. This build uses the .NET 10 Windows Desktop Runtime. Update the Vivo with the signed Mobile 2.0.3 APK using adb install -r.
2. Leave **Standalone test (no virtual DualSense)** checked in **Wireless haptics** for the direct test. Artemis and the virtual DualSense can stay closed.
3. Open **Wireless haptics** in Windows. Select the IPv4 address on the existing network shared with the phone and press **Start**. Use port TCP 37843 if Windows prompts about private-network access.
4. On the Vivo, open Mobile. You can pair with the controller detached. Dock the Kishi and grant USB access before testing physical output. In **Wireless haptics**, paste the single Windows pairing code or select **Import pairing file**. To use a file, select **Save pairing file** on Windows and copy it to the Vivo Downloads folder over USB. The file grants access to the current listener. Keep it private. Select **Connect** and leave strength at 100% for the first check.
5. When Windows shows the phone as connected, press **Test left grip** and **Test right grip**. Confirm each cue reaches its own grip. Then stop the listener, clear **Standalone test**, restart and import new pairing credentials. Enable Virtual DualSense and run the existing WASAPI left/right tests. Finally run Horizon Forbidden West with Artemis in the foreground. Keep Artemis controller input enabled and turn off its **Audio to Haptics** setting to avoid duplicate output.
6. Interrupt Wi-Fi briefly with Windows still listening. Check that the Kishi goes quiet and automatically resumes with current effects after Wi-Fi returns. Then use Mobile Stop or the notification action and confirm playback stays stopped. Stop Windows and confirm the phone goes quiet. If you restart the Windows listener, enter its new pairing values.
7. During a final short run, undock the Kishi. Check that playback stops. Redock, grant USB permission as needed and reconnect. Confirm the new session starts with current effects.

The host tests use tools/Test-WirelessInterop.ps1 with a JDK 17 javac.exe and the .NET 10 SDK. The harness compiles the production Mobile receiver for desktop Java and exercises it over local TCP against the Windows TLS server with synthetic capture data.
