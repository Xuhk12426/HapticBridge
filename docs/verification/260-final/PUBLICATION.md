# 2.6.0 publication and Android 10 installer regression

Stable release [v2.6.0](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.0) and main were verified at ef540081ff3d28888b2f4f8f23dd808325ef08f6. GitHub reported latest, published, non-prerelease. All nine public downloads matched local SHA-256. Both selection policies picked stable from the live feed for 2.5.3 and Alpha 8 on both channels. The release contains the integrated library on all four ABIs. The earlier gameplay hold was waived with disclosure. No physical gameplay or Sensa verification is implied.

The Release suite with Java passed 198/198. Mobile host tests passed. Restoring 774 prepared files and rebuilding with the pinned native baseline reproduced all four signed APKs byte for byte. The signed Windows update from an isolated Alpha 8 copy committed with a real launch and a test health probe checking window responsiveness. The deployment certificate remains self-signed. The pinned Windows verifier accepted the timestamped binaries and signed package manifest.

## Android 10

On a clean API 29 x86_64 emulator Alpha 8 downloaded the official stable APK but rejected it before installation. Android 10 [PackageManager.getPackageArchiveInfo](https://android.googlesource.com/platform/frameworks/base/+/android-10.0.0_r1/core/java/android/content/pm/PackageManager.java#5591) gates certificate collection on GET_SIGNATURES. Asking only for GET_SIGNING_CERTIFICATES produced a missing SigningInfo on this image. The follow-up requests both flags on API 29, then applies the original SigningInfo, identity and version checks. No trust fallback. The old warning that updates remove Artemis was also incorrect.

The published v2.6.0 binaries predate this fix. Download the matching APK from the official release and open it in Downloads. Confirm an in-place update. Do not uninstall or bypass Android signing checks. Tested from integrated Alpha 8 to 2.6.0 code 72 via the Android installer UI and separately via ADB with retained Apollo pairing.

## Regression fixture

Use a disposable Android 10 emulator without an existing standalone installation. Use the existing standalone QA key only. Never upload fixture APKs.

1. Build standalone Mobile from fd28d39 with mobile/Build-Apk.ps1, code 71. Keep this QA APK as the candidate.
2. Run python tools/prepare_android_update_test.py candidate.apk path/to/fresh-external-fixture from this follow-up. The fixture copies only standalone code and artwork into an isolated directory and sets its version code to 70.
3. Run the copied mobile/Build-Apk.ps1 with explicit -Toolchain, -DebugKey and -OutputRoot paths. Install the resulting QA fixture using adb. Allow this test app to request installations on the disposable emulator.
4. Run adb shell am start -W -n dev.hapticbridge.mobile/.MainActivity --ez qa true. Check adb logcat -d -s HBQA:I. On the tested API 29 image the old lookup reports missing=true. The production installer must reach Android confirmation. Confirm and check adb shell dumpsys package dev.hapticbridge.mobile for versionCode=71. Restore the installation permission.
5. With the original flag alone the installer rejects this candidate. A wrong package or equal version must continue to be rejected. The observed positive QA test went from 70 to 71 with Android confirmation. This fixture exercises the installer, not GitHub delivery.

The fixture generator reproduced the activity used in this test. The fix is on a follow-up branch only. No release tag or signed asset was replaced.
