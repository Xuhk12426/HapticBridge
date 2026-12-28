# HapticBridge 2.6.2 Alpha 2 frontend guide

Start from tag v2.6.2-alpha.2. The 2.6.1 base is e95cd97f9ba5b4b37895ef7ce067a42b233ffcb3. The older LOCAL_RELEASE_HANDOFF.md covers dependency restoration and native provenance. Use the versions and filenames here for this alpha.

## Windows

Use the .NET 10 SDK on Windows x64. Run `dotnet publish src/HapticBridge.UI -c Release -r win-x64 --self-contained false -p:DebugType=None -o <empty-directory>`. Include THIRD-PARTY-NOTICES.md alongside the application, sign the first-party EXE and DLLs, then run tools/New-UpdatePackageManifest.ps1 and tools/VerifyWindowsPackage before zipping the contents. Independent builds use their own keys and cannot satisfy the official updater pin. Users need .NET 10 Desktop Runtime x64.

App.axaml.cs wires the existing services and starts monitoring when the window opens. App.axaml and Themes/Appearance.cs own Fluent defaults and persisted appearance. Views use AXAML and C# with CommunityToolkit.Mvvm observables and commands. Skia software rendering avoids the separate ANGLE runtime. WinForms is used for native desktop facilities such as file dialogs. The Studio drawing code and supplied controller assets stay in the UI project.

Run tools/Test-WirelessInterop.ps1 with -Configuration Release, -Dotnet and -JavaCompiler. Set HB_TEST_SCREENSHOTS to an output directory for the rendered UI fixtures. The headless test uses real Skia rendering and fixture state.

MainWindow.axaml collapses the rail below 880 logical pixels. PageTitle signals one completed page change. MainWindow.axaml.cs restores scroll offsets and cancels the previous animation before a new one. The primary button class avoids a collision with the Fluent accent class. The transition uses [Avalonia keyframes](https://docs.avaloniaui.net/docs/graphics-animation/keyframe-animations).

## Android

Use JDK 17 and the pinned Artemis checkout c5cf27f4dc822db0e863c4691e7a70c74bea977a with submodules. Set ANDROID_HOME for platform 36 and use the wrapper in the prepared tree (Gradle 8.13, Android Gradle Plugin 8.13.0).

```text
python tools/ArtemisLab/prepare.py <artemis> <empty-output> --openssl-moonlight-archive <pinned-archive>
cd <output>
gradlew.bat :app:assembleNonRoot_gameDebug :app:testNonRoot_gameDebugUnitTest --max-workers=3
```

The integrated release uses versionCode 75 and versionName 2.6.2-alpha.2. Minimum API 29 and target API 34 are unchanged. Run tools/ArtemisLab/package_android_candidate.py using the existing native manifest, baseline, signer and build tools, substituting these version values. The additional AndroidX graphics-path 1.0.1 JNI files are pinned per ABI. The streaming libraries keep the prior native hashes. Use the official keystore only for authorized releases.

Controls.kt contains the shared button, icon drawing, navigation and entry animation. CompanionScreen.kt uses HorizontalPager with separate scroll state per page and two additional page layouts staged on successive frame callbacks. Device polling pauses off the Devices page. The diagnostic content animation uses one child at a time so a native AndroidView cannot acquire two parents. See [Compose animation guidance](https://developer.android.com/develop/ui/compose/animation/quick-guide).

CompanionScreen.kt owns the companion, Settings.kt includes the in-stream mixer, and Studio.kt reads StudioState.kt. MainActivity.java remains the owner of Android lifecycle, permissions, playback and service actions. Existing touch input and controller views are embedded with AndroidView. Artemis keeps its library and player. See mobile/BUILD.md for standalone QA.

To exercise the installed integrated APK, run `python tools/test_compose_ui.py --serial emulator-PORT --adb <adb-path>` on an unlocked disposable portrait emulator without a controller. This launches the app and selects a local cue. Never supply a physical device. The Java fixture in mobile/host is used only for host tests. The real Activity compiles in both Android builds.

## Source inputs

For tools/create_corresponding_source.py supply --frontend-dir pointing to a directory containing gradle-source-catalog.json and gradle-source-jars/. The archive includes the former as receipts/262-gradle-source-catalog.json. Restore matching source JARs from dependency-sources or the catalog URLs. The previous source receipts are retained for the unchanged pinned inputs. Checksum validation runs before adding frontend sources. The prepared source tree omits signing material, build products, local configuration, wrapper JAR and prebuilt native objects.

## Framework references

* [Avalonia WPF migration](https://docs.avaloniaui.net/docs/migration/wpf) and [themes](https://docs.avaloniaui.net/docs/styling/themes)
* [Compose in Views](https://developer.android.com/develop/ui/compose/migrate/interoperability-apis/compose-in-views) and [Compose BOM](https://developer.android.com/develop/ui/compose/bom)

2.7.0 corrective companion work: the actual Compose Haptics page and paired Artemis host menu share the optional Game haptics dialog. Protocol 9 exposes PC-reported configured strength/mode while preserving protocol 8 compatibility; unknown legacy settings require explicit values. The dialog separates drafts from current host state, offers reset to PC, handles revocation and truncated/empty catalogs, and does not imply an apply/launch request is acknowledged. Local setup, optimization, profile import/export and physical/native diagnostics remain PC workflows. Kotlin/Java compile and real Linux pinned-TLS v8/v9 interop passed; Android device visual/landscape runtime checks are not claimed.

## 2.7.0 prototype home and native UI checks

Windows opens on Game library. The Desktop strip controls the existing wireless listener and opens pairing or default playback settings. Select a game to show its actions and playback controls alongside the gallery when at least 840 logical pixels are available in the content area. Smaller windows show one pane at a time. All games restores the gallery. Remote play remains a separate workspace.

Game cards use local title initials and neutral geometric covers. Installed describes catalog availability only. Launch and optimization still verify the build. Middleware hints are informational and never authorize a feed. The optional profiler installer and optimizer require separate user actions. Spatial Lab shows current digital PCM peak measurements, with balance calculated from the two rendered peaks. These measurements cannot establish physical output.

On Android, Play and Haptics open the same PC game library as the paired host menu. The phone can request launch and settings only through the authenticated connection. The controller-only route needs no game approval. Setup, optimization and profile management remain on Windows.

For the native gallery regression, set `HB_UI_CAPTURE_DIR` to an empty output directory and run the MSTest executable with `--filter 'Name~HeadlessSpatialDialogsRenderAndInteract'`. The fixture shows the actual Avalonia main window and Spatial Lab using Skia. On Linux, use a Core-only runtime configuration as in `tools/test-portable-dotnet.sh`. The test uses non-executable game fixtures, injected scan states and a cancellable wait on the real job gate. It never installs or runs a model. The Linux installer error capture exercises the platform check. Run physical device, native Windows and Android screen checks separately.
