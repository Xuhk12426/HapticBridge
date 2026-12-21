# HapticBridge 2.6.2 — Frontend architecture and build guide

The stable 2.6.2 release completed the first-party frontend migration from WPF to Avalonia Fluent / CommunityToolkit.Mvvm on Windows and from Java Android platform views to Kotlin / Compose Material 3 on Android. It retained the native USB, haptics, audio, controller, networking, updater and Artemis player implementations rather than rewriting them.

## Why the rewrite

The increasing number of play modes, hardware routes and diagnostics needed a maintainable, consistent UI with clearer state ownership and adaptable layouts. The new frameworks let the project share reusable controls, themes and state-driven views without adopting an embedded web frontend. The final restoration pass used the actual 2.6.1 Java preparation and gameplay layouts as references: large touchpad, themed side rails, explicit readiness stages and optional motion calibration. Alpha 8 corrected lifecycle and permission behavior as well as appearance.

This is not a claim that every performance metric improved. Initial Alpha 1 measurements and fixture methods are documented in [the historical qualification](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/docs/verification/262-alpha1/REPORT.md). Final owner acceptance and automated qualification are separate. See [Alpha 8 restoration evidence](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/docs/ALPHA8.md) and [stable report](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.2/HapticBridge-2.6.2-Qualification.md).

For development and reproduction, use the [stable tag](https://github.com/Xuhk12426/HapticBridge/tree/v2.6.2) or stable maintenance branch, not the older website/default-branch source. Follow the checked-in version configuration rather than hardcoding alpha version values. Released artifacts are immutable.

## Windows

Use the .NET 10 SDK on Windows x64. Run `dotnet publish src/HapticBridge.UI -c Release -r win-x64 --self-contained false -p:DebugType=None -o <empty-directory>`. Include THIRD-PARTY-NOTICES.md alongside the application, sign the first-party EXE and DLLs, then run tools/New-UpdatePackageManifest.ps1 and tools/VerifyWindowsPackage before zipping the contents. Independent builds use their own keys and cannot satisfy the official updater pin. Users need .NET 10 Desktop Runtime x64.

App.axaml.cs wires the existing services and starts monitoring when the window opens. App.axaml and Themes/Appearance.cs own Fluent defaults and persisted appearance. Views use AXAML and C# with CommunityToolkit.Mvvm observables and commands. Skia software rendering avoids the separate ANGLE runtime. WinForms is used for native desktop facilities such as file dialogs. The controller drawing code and supplied controller assets stay in the UI project.

Run tools/Test-WirelessInterop.ps1 with -Configuration Release, -Dotnet and -JavaCompiler. Set HB_TEST_SCREENSHOTS to an output directory for the rendered UI fixtures. The headless test uses real Skia rendering and fixture state.

MainWindow.axaml collapses the rail below 880 logical pixels. PageTitle signals one completed page change. MainWindow.axaml.cs restores scroll offsets and cancels the previous animation before a new one. The primary button class avoids a collision with the Fluent accent class. The transition uses [Avalonia keyframes](https://docs.avaloniaui.net/docs/graphics-animation/keyframe-animations).

## Android

Use JDK 17 and the pinned Artemis checkout c5cf27f4dc822db0e863c4691e7a70c74bea977a with submodules. Set ANDROID_HOME for platform 36 and use the wrapper in the prepared tree (Gradle 8.13, Android Gradle Plugin 8.13.0).

```text
python tools/ArtemisLab/prepare.py <artemis> <empty-output> --openssl-moonlight-archive <pinned-archive>
cd <output>
gradlew.bat :app:assembleNonRoot_gameDebug :app:testNonRoot_gameDebugUnitTest --max-workers=3
```

The integrated stable release uses the checked-in 2.6.2 versionName and versionCode. Read those values from the tagged source before packaging. Minimum API 29 and target API 34 are unchanged. Run tools/ArtemisLab/package_android_candidate.py using the existing native manifest, baseline, signer and build tools, substituting the stable version values. The additional AndroidX graphics-path 1.0.1 JNI files are pinned per ABI. The streaming libraries keep the prior native hashes. Use the official keystore only for authorized releases.

Controls.kt contains the shared button, icon drawing, navigation and entry animation. CompanionScreen.kt uses HorizontalPager with separate scroll state per page and two additional page layouts staged on successive frame callbacks. Device polling pauses off the Devices page. The diagnostic content animation uses one child at a time so a native AndroidView cannot acquire two parents. See [Compose animation guidance](https://developer.android.com/develop/ui/compose/animation/quick-guide).

CompanionScreen.kt owns the companion, Settings.kt includes the in-stream mixer, and Studio.kt reads StudioState.kt. MainActivity.java remains the owner of Android lifecycle, permissions, playback and service actions. Existing touch input and controller views are embedded with AndroidView. Artemis keeps its library and player. See the [standalone QA guide](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/mobile/BUILD.md) for the separate debug application.

To exercise the installed integrated APK, run `python tools/test_compose_ui.py --serial emulator-PORT --adb <adb-path>` on an unlocked disposable portrait emulator without a controller. This launches the app and selects a local cue. Never supply a physical device. The Java fixture in mobile/host is used only for host tests. The real Activity compiles in both Android builds.

## Source inputs

For tools/create_corresponding_source.py supply --frontend-dir pointing to a directory containing gradle-source-catalog.json and gradle-source-jars/. The archive includes the former as receipts/262-gradle-source-catalog.json. Restore matching source JARs from dependency-sources or the catalog URLs. The previous source receipts are retained for the unchanged pinned inputs. Checksum validation runs before adding frontend sources. The prepared source tree omits signing material, build products, local configuration, wrapper JAR and prebuilt native objects.

## Framework references

* [Avalonia WPF migration](https://docs.avaloniaui.net/docs/migration/wpf) and [themes](https://docs.avaloniaui.net/docs/styling/themes)
* [Compose in Views](https://developer.android.com/develop/ui/compose/migrate/interoperability-apis/compose-in-views) and [Compose BOM](https://developer.android.com/develop/ui/compose/bom)
