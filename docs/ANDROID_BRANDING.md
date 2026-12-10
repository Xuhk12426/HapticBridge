# Android application identity

`mobile/AndroidManifest.xml` defines the HapticBridge display name and Android version. The combined build reads those values in `tools/ArtemisLab/prepare.py`. It gives the main and flavor manifests a HapticBridge-owned label resource and lets the launcher inherit it. Package Manager uses that application label in installer, app info and USB permission surfaces. The Mobile foreground notification reads the same application label.

The combined build also uses this display name for `NvHTTP`'s `devicename` field. Apollo saves that name when a client first pairs. Existing host records can retain the earlier device-model name. The client ID, certificate, storage and protocol field names must stay compatible across upgrades.

Keep upstream attribution, licenses and internal Artemis/Diana references. The inherited Gradle `app_label*` resources belong to upstream and the combined manifests should always use `hapticbridge_app_label`. After updating upstream, inspect the merged manifest and run `python tools/ArtemisLab/check_branding.py <aapt2> <apk> [<apk> ...]` on all final APKs.
