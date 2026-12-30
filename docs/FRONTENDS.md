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

2.7.0 earlier corrective companion checkpoint (superseded in placement by the connection-first Play gallery below): the actual Compose Haptics page and paired Artemis host menu share the optional Game haptics dialog. Protocol 9 exposes PC-reported configured strength/mode while preserving protocol 8 compatibility; unknown legacy settings require explicit values. The dialog separates drafts from current host state, offers reset to PC, handles revocation and truncated/empty catalogs, and does not imply an apply/launch request is acknowledged. Local setup, optimization, profile import/export and physical/native diagnostics remain PC workflows. Kotlin/Java compile and real Linux pinned-TLS v8/v9 interop passed; Android device visual/landscape runtime checks are not claimed.

## 2.7.0 prototype home and native UI checks

Windows opens on Game library. The Desktop strip controls the existing wireless listener and opens pairing or default playback settings. Select a game to show its actions and playback controls alongside the gallery when at least 840 logical pixels are available in the content area. Smaller windows show one pane at a time. All games restores the gallery. Remote play remains a separate workspace.

Game cards use local title initials and neutral geometric covers. Installed describes catalog availability only. Launch and optimization still verify the build. Middleware hints are informational and never authorize a feed. The optional profiler installer and optimizer require separate user actions. Spatial Lab shows current digital PCM peak measurements, with balance calculated from the two rendered peaks. These measurements cannot establish physical output.

On Android, Play contains the approved PC game gallery; Haptics contains only phone-side controller controls. The separate streaming library exposes the connected PC game-settings panel. The phone can request launch and settings only through the authenticated connection. The controller-only route needs no game approval. Setup, optimization and profile management remain on Windows.

For the native gallery regression, set `HB_UI_CAPTURE_DIR` to an empty output directory and run the MSTest executable with `--filter 'Name~HeadlessSpatialDialogsRenderAndInteract'`. The fixture shows the actual Avalonia main window and Spatial Lab using Skia. On Linux, use a Core-only runtime configuration as in `tools/test-portable-dotnet.sh`. The test uses non-executable game fixtures, injected scan states and a cancellable wait on the real job gate. It never installs or runs a model. The Linux installer error capture exercises the platform check. Run physical device, native Windows and Android screen checks separately.

## 2.7.0 connection-first Android Play and unified Remote play

The Play homepage now includes the authenticated PC game gallery rather than a separate PC library dialog. While disconnected, only anonymous softened/blurred placeholder art is shown (the blur is native on supported Android versions; the softened placeholders also work on older versions). No cached title or per-game setting is displayed. Connect, controller-only access, USB readiness, saved hosts and genuinely local Haptics and Settings remain available. After connecting, the approved catalog is shown with search, bounded visible rows, game status and selected-game details. Request game controls in local Settings and reconnect if the PC has not negotiated game controls. A paired phone and each game still require approval on Windows.

The **PC game haptics** section reads PC-reported mode and strength through protocol 9, or unknown values for protocol 8. Phone requests remain limited to wireless spatial and spatial off, not an implicit conversion of local spatial/V1. A request is not an acknowledgement. The separate Android **Haptics** tab controls device-specific Profile E/F/G rendering, local controller strength/grip levels, and local diagnostics; device capability and attachment approval remain unchanged. Local preferences and rendering settings are accessible without the PC.

### Unified launch and exact streaming links

- Play on PC uses the existing authenticated bounded game-control request. Remote play hands a one-shot, two-minute, in-process ticket (scoped to the catalog negotiation epoch) to the pinned Artemis integration. Revoked approvals, expired/superseded tickets and disconnects fail closed.
- For the initial Remote play selection, choose the Apollo app entry that actually launches the game once. An existing signed HapticBridge–Apollo association is required; a deliberately selected paired host can use the existing signed association request without starting a stream. No automatic title matching or external launcher injection is used. A desktop-only app starts a desktop stream and does not itself launch a game. The original streaming library remains an optional manual fallback.
- The explicit mapping is stored on this phone, scoped to the HapticBridge host certificate fingerprint and approved game identity, with the exact Apollo UUID, certificate fingerprint, app ID, app UUID (when present) and name. Subsequent Remote play checks the live pinned HTTPS Apollo app catalog and current paired state before calling the original Artemis launch path. A different running app, stale or ambiguous mapping, missing authorization or unavailable virtual display fails closed. Use Link streaming app to choose a replacement. No secondary PC game launch request is issued for a mapped stream. Real GPU/video stream behavior remains subject to integrated-device qualification.
- Existing Artemis quick launch, app list, resume/quit behavior and streaming settings stay intact. For an unambiguous explicitly linked app on the currently authenticated PC, its existing context menu offers PC game haptics. It opens only that game's settings and does not launch a second game.

Windows game selection now shows a concise Feature compatibility summary and an eight-row checklist with short neutral status labels, symbols and row-level explanatory tooltips: PC launch, native haptics, experimental spatial haptics, game events, saved profile, AI adaptive profiling, phone game-control approval and Apollo host reachability. A file hint, installed package, received event or digital output is not proof of native game/SDK/physical compatibility. The detail updates from the current session and saved preferences; no blanket game-support claims. A check denotes the stated observed fact (for example an enabled configuration or a reachable host), not qualification. Unknown, off/optional, and attention states are distinct.

### Verification procedures

- `tools/test-mobile-host.sh /path/to/android-29/android.jar` includes `GameStreamLaunchTests` (ticket expiry, reconnect generation, supersession, remapping, exact host/cert/app matching) and `GameControlTests` (current approved catalog and v8/v9).
- `tools/test-unified-artemis-source.py /path/to/clean-pinned-artemis` verifies patch markers on the official pinned tree without modifying it, including contextual settings and direct-launch hooks. This is source integration, not an integrated device execution or native SDK build.
- For local Android visual acceptance: use an approved physical device and the existing unsigned/debug combined or standalone build workflow. Confirm the disconnected gallery contains no PC titles; local rendering and settings are still editable, then pair/reconnect with game controls enabled, approve a game on Windows, select the card, change/reset its PC settings and verify host-reported updates. Test revocation and switching hosts. For integrated streaming, establish the signed Apollo association, explicitly link an existing game-launching Apollo app, launch and resume twice via the unified button (no repeat app selection), reject a changed/removed/other-host app and a different running game without quitting it automatically. Confirm the original Artemis library and contextual controls work and physical haptic routes remain separate. Do not publish or sign a production APK during qualification.


### Cross-platform UI terminology and functional audit (2026-12-28)

| Surface | Correction |
| --- | --- |
| Windows game library, compatibility, profile actions | Use short factual check/unknown/optional/attention rows; no game title, package or middleware detection alone proves compatibility. A changed build disables launch, phone sharing and profiling actions until refreshed. Desktop mode hides individual-game AI setup. AI adaptive profiling names profile creation rather than the underlying local model. |
| Windows PC game haptics | Playback mode distinguishes native/standard, experimental stereo/event-feed wireless spatial, local audio endpoint and legacy V1. The spatial level is disabled with spatial playback off and when inherited. |
| Windows wireless, controller tests and PC Setup | Controller tests opens actual controller/latency/playback tests, not general haptic settings. Wireless readiness uses explicit checks/wait states and "phone" terminology. PC Setup status symbols distinguish operational tests from detected but unverified components; detailed remediation stays visible. |
| Android Play and PC game detail | Gallery comes before secondary playback/connection options on portrait; game connection, controller initialization and launch permission are separate facts; no PC metadata before authentication. Current PC settings and editable drafts stay separate; controls do not claim delivery or stream success. |
| Android Haptics and settings | Controller renderer labels name E HyperSense Native, F Sensa HD Direct (experimental) and G Sensa HD Universal (experimental). Keep warnings, USB approval, local settings, grip levels and diagnostics. PC-side adaptive profiling remains on Windows. |
| Artemis streaming library and linked-app menu | Existing streaming launcher remains available. The PC games/settings action refers to the currently connected HapticBridge PC, not an arbitrary Apollo host. Refresh can be used again once discovery completes; no latched disabled button. Linked game settings only appear for exact authorized matches. |

The source audit covers the new gallery, game detail, setup and profile workflows, spatial lab controls, wireless readiness, dependency setup, testing navigation, Android local settings, PC catalog and Artemis integration. The actual Windows views use the existing Avalonia headless fixture (not physical game/device data). Standalone Android compilation verifies real Compose sources, not device rendering; the full connected Android/Artemis streaming UI requires the separate local environment.

Cross-platform UI acceptance evidence for this checkpoint:
- Windows-targeted .NET 10 build of `tests/HapticBridge.Tests`: successful, zero compilation errors.
- Headless `GameFeatureCompatibilityTests` and `HeadlessSpatialDialogsRenderAndInteract`: 4 passed, 0 failed, 0 skipped. Actual gallery, selected detail, expanded checklist, AI setup/cancellation, and spatial lab rendered through Avalonia Skia; fixtures are not installed games.
- `HeadlessDashboardAndDiagnosticsRender`: 1 passed, 0 failed, 0 skipped after adapting the Linux-only headless fixture to omit Windows-only SystemEvents startup and supply explicit synthetic PC-dependency states. The earlier Linux attempt failed on the missing Windows assembly, and the intermediate attempt failed because real dependency inspection returned no entries on Linux. The fixture checks all four status symbols and renders light/dark PC Setup, wireless, diagnostics and remote-play views. Native PC dependency inspection remains a separate Windows test.
- `tools/test-mobile-host.sh` and pinned Artemis source contract checks: passed. Standalone Android `compileDebugKotlin compileDebugJavaWithJavac` with JDK 17, Gradle 8.13 and Android SDK 36: successful. The integrated helper was source-compiled against pinned Artemis interfaces; final integrated APK, real signed association, direct stream/resume and Android screen interaction are not claimed as runtime verified.

### Font and language customization

Windows Settings → Appearance now supports the installed font families that can render normal, medium, semibold and bold text; System default chooses the Windows UI font when usable and falls back to another installed UI font. Font changes update open HapticBridge windows immediately (diagnostic monospace fields retain their purpose). The existing two-line theme/accent settings migrate on save to a four-line theme/accent/font/language file; removed or invalid fonts fall back safely. Font and language searches filter the pickers, not the saved preference.

Android Settings → Appearance offers System default, Serif, Monospace and Cursive, using the installed Android text families in Compose without new font downloads. The settings apply to HapticBridge's Compose theme, including its integrated Artemis panels; native widgets and vendor app screens retain their own fonts. Both platforms support System language, English, and Simplified Chinese (preview) through the shared `mobile/assets/ui-zh-Hans.json` catalog. Windows language changes apply on the next app start; Android Compose language changes apply in place. The preview translates core navigation, game library, compatibility, PC setup, appearance and phone controls. Untranslated technical messages, some advanced diagnostics, upstream Artemis and vendor interfaces remain English; arbitrary game titles and protocol data are not translated. System follows Simplified Chinese locales and otherwise falls back to English. No user font files or translations are downloaded during ordinary gameplay.

`python tools/test-ui-localization.py` verifies catalog keys and XAML references. The .NET appearance tests additionally cover migration, invalid values, language fallback, actual font selection and searchable pickers. Android visual checks require a running test APK on a physical device; neither simulation nor a compiled APK is proof of paired-game streaming.

Windows-targeted compilation succeeded on Linux (.NET SDK 10.0.405). Eight targeted regression tests passed (appearance migration, language fallback, compatibility states, real searchable appearance window interaction, existing gallery/Spatial Lab and dashboard/PC Setup rendering). No failures or skips in that targeted set. The shared-catalog check passed (442 translated entries, 133 verified XAML references). Headless Windows renders are software-rendered fixtures; Inter was selected in the real appearance dialog and applied to the main window.

Following the visual review, the Simplified Chinese preview now covers 728 shared app-owned text entries and 185 exact XAML resource references. All static Windows declarative labels are translated except the HapticBridge name, physical controller-button legends, and multilingual font sample; the static check also covers common Compose label helpers. Compound status localization preserves identifiers and readings. Actual Chinese game-library and settings screens were rendered and verified; translated theme/accent dropdown choices, search aliases, game actions and compatibility labels are included. Untranslated vendor UI, device-generated technical details and raw logs remain intentionally unmodified. Updated Windows-targeted build and six targeted appearance/compatibility checks passed; the dashboard rendering check also passed. Android host tests and the standalone debug APK build passed with JDK 17, Gradle 8.13 and SDK 36; the packaged JSON SHA-256 matches the shared source catalog. An initial disposable software-emulator boot succeeded but the emulator was killed during installation while other builds were active. Physical-device acceptance is separate from compilation; no real phone/PC pairing, streaming or physical-output verification is claimed.

### Current 3.0.0 navigation and state rules (supersede historical test instructions)

See the [3.0.0 final feature inventory and scoped qualification](3.0.0_FINAL_UI_UX_QUALIFICATION.md) for current route counts and evidence. The final qualification must not use an Android emulator. Perform the available host/Robolectric tests and both APK builds, then manually verify Android on an approved physical device. The historical emulator smoke harness remains a developer tool, not part of this assignment.

The Windows homepage distinguishes selected preferences from recent actual output ownership. Engine-derived output, V2/V1 stereo, native and test output are separate states; detected DLLs or declarations are not actual live acquisition. Android shows saved PC preferences and does not infer the Windows active processing path from them. Adaptive LLM profiling is exclusive to authorized engine acquisition, and the stereo route is universal with no game-specific profile. Unqualified AI separation is not selectable. While PC profiling is active, the host and companion reject launch/settings mutation; cancellation and local phone settings remain available.

### 2.7.0 feature navigation audit

The primary dashboard actions use direct shortcuts, ordinary app-owned
functions are reachable within three navigation taps/clicks, and advanced
controls are grouped under descriptive sections. See the actual
[Windows rendered interaction and click-count audit](2.7.0_WINDOWS_NAVIGATION_AUDIT.md)
and [Android source-level route and test audit](2.7.0_ANDROID_NAVIGATION_AUDIT.md).
The latter does not claim a full physical Android UI pass.

#### Navigation acceptance criteria (both frontends)

* **Depth:** From the normal dashboard, primary user-facing features should
  be reachable in one or two clicks/taps, ordinary features in at most
  three, and specialized app-owned features in at most five. A route must
  be straightforward, not merely a theoretical shortest path.
* **Discoverability:** A first-time user should be able to identify the
  entry point without knowing the application hierarchy. Use descriptive
  section labels, relevant context, readable controls, accessible names and
  tooltips where appropriate. Check that the action is actually revealed
  after opening a section; a control hidden beyond a long unrelated list
  fails this criterion even if its click count is small.
* **Easy exit:** Every modal or multi-step workflow needs a clear, readily
  reachable Cancel, Done, Back, or Home route, including when its content
  scrolls. Back should behave predictably. Cancelling must stop outstanding
  operation(s) safely when appropriate and preserve previously valid
  settings/profiles; never silently discard or commit an unfinished draft.
* **No artificial compliance:** Keep the main gallery focused on the most
  common actions. Group secondary tasks by purpose, keep advanced
  settings in labeled sections, and preserve readable responsive layouts.
  Do not add redundant shortcuts, obscure icons, or clutter simply to
  satisfy a numeric depth target.
* **Workflow exemption:** Intrinsic steps in calibration, pairing,
  permission/security confirmation, selecting a file/device, and similar
  required workflows are excluded from navigation depth. They must still
  be understandable, cancellable where safe, and no longer than necessary.
  Do not skip approval, safety gates or required evidence to meet a click
  target.

Acceptance evidence must distinguish actual rendered interactions, source
inspection, and unmet physical/environmental prerequisites. Record the
route and click count, whether its labels are self-explanatory, whether
its controls and exit remain visible in a narrow or scrolled view, and
whether the dashboard remains uncluttered. Fix genuine usability problems
rather than inventing changes to pass a checklist.

The current Windows audit includes real Avalonia headless pointer
interactions at narrow and wide sizes: direct Spatial Lab, persistent All
games return, and named profile/phone-access sections that reveal their
actions. The compact rail uses localized tooltips and accessible names.
The Android audit includes source-level route review, compilation and
modal/Back state regression tests. Android full-screen discoverability,
small/large-text layouts and visible dismissal still require a running
physical-device check; no emulator is permitted for this milestone; do not describe the source audit as completed visual
acceptance. The supplied audits exclude required calibration, pairing and
security workflow steps and preserve those gates.
