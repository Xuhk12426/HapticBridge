# Final exact implementation regression

Tested GitHub revision: **0e327513c6b7835048a983b8a9d8176cf1f865a0**, tree 757489d5e4af35913d19280b83b5f1a298a9b641.

Every run below uses the fetched clean candidate; one serial run avoids competing model/game work during measurements. Counts labelled PASS markers are not MSTest case counts. Failed/retried tests are retained, not erased. Native Windows and physical controller acceptance are separate. No Android emulator or signing.

| Suite | Exit | Actual result / count |
|---|---:|---|
| native-feed | 0 | 11 PASS markers |
| openal-sdk | 0 | 6 PASS markers |
| source-taps | 0 | 3 PASS markers |
| fmod-transparency | 0 | 1 PASS markers; build 0 warnings/0 errors |
| wwise-16 | 0 | 8 PASS markers |
| wwise-17 | 0 | 8 PASS markers |
| wwise-master | 0 | 8 PASS markers |
| fmod-20123-build | 0 | Exit recorded; build 27 warnings/0 errors |
| fmod-20123-test | 0 | 1 PASS markers |
| fmod-20205-build | 0 | Exit recorded; build 23 warnings/0 errors |
| fmod-20205-test | 0 | 1 PASS markers |
| fmod-20218-build | 0 | Exit recorded; build 0 warnings/0 errors |
| fmod-20218-test | 0 | 1 PASS markers |
| fmod-20315-build | 0 | Exit recorded; build 31 warnings/0 errors |
| fmod-20315-test | 0 | 1 PASS markers |
| spatiallab | 0 | 71 PASS markers |
| primary-spectrum-benchmark | 0 | Exit recorded |
| observation-benchmark | 0 | Exit recorded |
| observation-churn | 0 | Exit recorded |
| discovery | 0 | 26 PASS markers |
| prior-build-hint | 0 | 3 PASS markers |
| legacy-source | 0 | 3 PASS markers; build 0 warnings/0 errors |
| spatial-providers | 0 | Exit recorded |
| kemar | 0 | Exit recorded |
| natural | 0 | Exit recorded |
| portable | 0 | 106/106 passed, 0 failed, 0 skipped; 3m 34s 692ms; build 22 warnings/0 errors |
| additional-host-dotnet | 2 | 123/127 passed, 3 failed, 1 skipped; 5s 476ms; Three Windows-only checks fail on Linux (two native TCP-owner proof cases, one Windows Registry inspection); exact original failure retained. |
| signer-guard | 8 | 0/6 passed, 0 failed, 6 skipped; 390ms; Expected fail-closed: all six trusted signing callers explicitly skip before certificate lookup. MSTest all-skipped exit 8; no signed updater qualification. |
| HeadlessSpatialDialogsRenderAndInteract | 0 | 1/1 passed, 0 failed, 0 skipped; 49s 297ms |
| HeadlessDashboardAndDiagnosticsRender | 0 | 1/1 passed, 0 failed, 0 skipped; 20s 129ms |
| AppearancePickerChangesRealWindowFontAndSavesLanguage | 0 | 1/1 passed, 0 failed, 0 skipped; 13s 843ms |
| mobile-host | 1 | Exit recorded; Invocation used absent platform directory; compile errors are missing SDK classes, not source errors; exact API29 path rerun separately. |
| localization | 0 | 2 PASS markers |
| artemis-source | 0 | 1 PASS markers |
| alpha-stage | 0 | Exit recorded |
| diff | 0 | Exit recorded |
| mobile-host-api29 | 0 | 1 PASS markers; Rerun with verified Android 10 API29 platform jar after wrong path; actual host Java fixtures. |
| additional-portable-reviewed | 0 | 123/124 passed, 0 failed, 1 skipped; 6s 592ms; Rerun excludes only the explicitly identified three native-only cases; Windows file-sharing skip persists. |
| fallback-phase-probe | 0 | Exit recorded; Supplemental independent actual V2 waveform sensitivity probe; numerical behavior is not a pass/fail physical claim. |

## Commands and failure details

Paths shown as <workspace> refer to the independent test workspace containing the fetched candidate and legally accessible pinned game/SDK inputs. Substitute your own authorized paths on native Windows; do not redistribute SDKs or model weights.

### native-feed (exit 0)

```sh
bash tools/test-native-event-feed.sh
```

### openal-sdk (exit 0)

```sh
bash tools/test-openal-event-feed.sh
```

### source-taps (exit 0)

```sh
bash tools/test-source-taps.sh
```

### fmod-transparency (exit 0)

```sh
bash tools/test-fmod-fft-transparency.sh
```

### wwise-16 (exit 0)

```sh
bash tools/test-wwise-sdk-headers.sh <workspace>/wwise-includes16/SDK/include
```

### wwise-17 (exit 0)

```sh
bash tools/test-wwise-sdk-headers.sh <workspace>/wwise-includes17/SDK/include
```

### wwise-master (exit 0)

```sh
bash tools/test-wwise-sdk-headers.sh <workspace>/wwise-includes-master/SDK/include
```

### fmod-20123-build (exit 0)

```sh
dotnet build tests/FmodAdapterContract -c Release -m:1 -t:Rebuild -p:FmodBindings=<workspace>/fmod-official201-bindings -p:FmodSystemGuid=true -p:Fmod203Plus=false
```

### fmod-20123-test (exit 0)

```sh
dotnet tests/FmodAdapterContract/bin/Release/net10.0/FmodAdapterContract.dll
```

### fmod-20205-build (exit 0)

```sh
dotnet build tests/FmodAdapterContract -c Release -m:1 -t:Rebuild -p:FmodBindings=<workspace>/fmod-officialmaster-bindings -p:FmodSystemGuid=false -p:Fmod203Plus=false
```

### fmod-20205-test (exit 0)

```sh
dotnet tests/FmodAdapterContract/bin/Release/net10.0/FmodAdapterContract.dll
```

### fmod-20218-build (exit 0)

```sh
dotnet build tests/FmodAdapterContract -c Release -m:1 -t:Rebuild -p:FmodBindings=<workspace>/celeste-stable/Source/Audio/FMOD -p:FmodSystemGuid=false -p:Fmod203Plus=false
```

### fmod-20218-test (exit 0)

```sh
dotnet tests/FmodAdapterContract/bin/Release/net10.0/FmodAdapterContract.dll
```

### fmod-20315-build (exit 0)

```sh
dotnet build tests/FmodAdapterContract -c Release -m:1 -t:Rebuild -p:FmodBindings=<workspace>/fmod-official203-bindings -p:FmodSystemGuid=false -p:Fmod203Plus=true
```

### fmod-20315-test (exit 0)

```sh
dotnet tests/FmodAdapterContract/bin/Release/net10.0/FmodAdapterContract.dll
```

### spatiallab (exit 0)

```sh
dotnet run --project tests/SpatialLab -c Release
```

### primary-spectrum-benchmark (exit 0)

```sh
dotnet run --project tests/SpatialLab -c Release -- primary-spectrum-benchmark <workspace>/evidence-overnight/final-exact-0e327513c6b7835048a983b8a9d8176cf1f865a0/primary-spectrum.json
```

### observation-benchmark (exit 0)

```sh
dotnet run --project tests/SpatialLab -c Release -- observation-benchmark <workspace>/evidence-overnight/final-exact-0e327513c6b7835048a983b8a9d8176cf1f865a0/observation-benchmark.json
```

### observation-churn (exit 0)

```sh
dotnet run --project tests/SpatialLab -c Release -- observation-churn 90 <workspace>/evidence-overnight/final-exact-0e327513c6b7835048a983b8a9d8176cf1f865a0/observation-churn.json
```

### discovery (exit 0)

```sh
dotnet run --project tests/SpatialLab -c Release -- discovery-contract
```

### prior-build-hint (exit 0)

```sh
dotnet run --project tests/SpatialLab -c Release -- prior-build-source-hint
```

### legacy-source (exit 0)

```sh
bash tools/test-legacy-effect-feed.sh
```

### spatial-providers (exit 0)

```sh
bash tools/test-spatial-providers.sh
```

### kemar (exit 0)

```sh
timeout -k 5s 180s bash tools/test-kemar-dsp.sh
```

### natural (exit 0)

```sh
timeout -k 5s 240s bash tools/test-natural-dsp.sh
```

### portable (exit 0)

```sh
bash tools/test-portable-dotnet.sh
```

### additional-host-dotnet (exit 2)

```sh
dotnet exec --runtimeconfig <workspace>/evidence-overnight/final-exact-0e327513c6b7835048a983b8a9d8176cf1f865a0/core-only.json tests/HapticBridge.Tests/bin/Debug/net10.0-windows/HapticBridge.Tests.dll --filter \(FullyQualifiedName~ApolloAdminTests\|FullyQualifiedName~ApolloAssociationResponderTests\|FullyQualifiedName~AppearancePreferenceTests\|FullyQualifiedName~ControllerGraphicsTests\|FullyQualifiedName~DiagnosticExportTests\|FullyQualifiedName~HapticPcmCaptureTests\|FullyQualifiedName~MobileDiagnosticStoreTests\|FullyQualifiedName~NativeTestSessionTests\|FullyQualifiedName~PcSetupTests\|FullyQualifiedName~ReadinessTests\|FullyQualifiedName~SetupRecoveryTests\|FullyQualifiedName~SetupRepairTests\|FullyQualifiedName~ComprehensiveUnitTests\|FullyQualifiedName~WasapiLoopbackTests\|FullyQualifiedName~WasapiTestSignalTests\|FullyQualifiedName~WirelessAssociationTests\|FullyQualifiedName~PlaybackPathPresentationTests\|FullyQualifiedName~GameFeatureCompatibilityTests\)\&Name\!~LiveInstalledHostIdentity --results-directory <workspace>/evidence-overnight/final-exact-0e327513c6b7835048a983b8a9d8176cf1f865a0/additional-results
```

Failure excerpt (sanitized):
```text
System.Net.Http.HttpRequestException: Unable to load shared library 'iphlpapi.dll' or one of its dependencies. In order to help diagnose loading problems, consider using a tool like strace. If you're using glibc, consider setting the LD_DEBUG environment variable:
(localhost:33321) ---> System.DllNotFoundException: Unable to load shared library 'iphlpapi.dll' or one of its dependencies. In order to help diagnose loading problems, consider using a tool like strace. If you're using glibc, consider setting the LD_DEBUG environment variable:
--- End of inner exception stack trace ---
Assert.Inconclusive failed. Windows file-sharing semantics required.
failed NormalInspectionNeverClaimsOperational (10ms)
Test method HapticBridge.Tests.SetupRecoveryTests.NormalInspectionNeverClaimsOperational threw exception:
Test run summary: Failed! - <workspace>/hb-proto-source-final/tests/HapticBridge.Tests/bin/Debug/net10.0-windows/HapticBridge.Tests.dll (net10.0|x64)
failed: 3
```

### signer-guard (exit 8)

```sh
dotnet exec --runtimeconfig <workspace>/evidence-overnight/final-exact-0e327513c6b7835048a983b8a9d8176cf1f865a0/core-only.json tests/HapticBridge.Tests/bin/Debug/net10.0-windows/HapticBridge.Tests.dll --filter \(FullyQualifiedName~WindowsUpdateEndToEndTests\|Name~InPlaceInstallReplacesFilesAndCommits\|Name~FailedStartupRollsBackToPreviousVersion\|Name~LockedFileFailureRestoresBackup\) --results-directory <workspace>/evidence-overnight/final-exact-0e327513c6b7835048a983b8a9d8176cf1f865a0/signer-guard-results
```

Failure excerpt (sanitized):
```text
Assert.Inconclusive failed. Trusted signing tests require native Windows and explicit maintainer opt-in; unsigned qualification must not sign.
Assert.Inconclusive failed. Trusted signing tests require native Windows and explicit maintainer opt-in; unsigned qualification must not sign.
Assert.Inconclusive failed. Trusted signing tests require native Windows and explicit maintainer opt-in; unsigned qualification must not sign.
Assert.Inconclusive failed. Trusted signing tests require native Windows and explicit maintainer opt-in; unsigned qualification must not sign.
Assert.Inconclusive failed. Trusted signing tests require native Windows and explicit maintainer opt-in; unsigned qualification must not sign.
Assert.Inconclusive failed. Trusted signing tests require native Windows and explicit maintainer opt-in; unsigned qualification must not sign.
failed: 0
```

### HeadlessSpatialDialogsRenderAndInteract (exit 0)

```sh
dotnet exec --runtimeconfig <workspace>/evidence-overnight/final-exact-0e327513c6b7835048a983b8a9d8176cf1f865a0/core-only.json tests/HapticBridge.Tests/bin/Debug/net10.0-windows/HapticBridge.Tests.dll --filter FullyQualifiedName~HeadlessSpatialDialogsRenderAndInteract --results-directory <workspace>/evidence-overnight/final-exact-0e327513c6b7835048a983b8a9d8176cf1f865a0/HeadlessSpatialDialogsRenderAndInteract-results
```

### HeadlessDashboardAndDiagnosticsRender (exit 0)

```sh
dotnet exec --runtimeconfig <workspace>/evidence-overnight/final-exact-0e327513c6b7835048a983b8a9d8176cf1f865a0/core-only.json tests/HapticBridge.Tests/bin/Debug/net10.0-windows/HapticBridge.Tests.dll --filter FullyQualifiedName~HeadlessDashboardAndDiagnosticsRender --results-directory <workspace>/evidence-overnight/final-exact-0e327513c6b7835048a983b8a9d8176cf1f865a0/HeadlessDashboardAndDiagnosticsRender-results
```

### AppearancePickerChangesRealWindowFontAndSavesLanguage (exit 0)

```sh
dotnet exec --runtimeconfig <workspace>/evidence-overnight/final-exact-0e327513c6b7835048a983b8a9d8176cf1f865a0/core-only.json tests/HapticBridge.Tests/bin/Debug/net10.0-windows/HapticBridge.Tests.dll --filter FullyQualifiedName~AppearancePickerChangesRealWindowFontAndSavesLanguage --results-directory <workspace>/evidence-overnight/final-exact-0e327513c6b7835048a983b8a9d8176cf1f865a0/AppearancePickerChangesRealWindowFontAndSavesLanguage-results
```

### mobile-host (exit 1)

```sh
bash tools/test-mobile-host.sh <workspace>/hb-sdk/platforms/android-29/android.jar
```

Failure excerpt (sanitized):
```text
mobile/src/dev/hapticbridge/mobile/SavedHosts.java:5: error: package android.security.keystore does not exist
mobile/src/dev/hapticbridge/mobile/SavedHosts.java:6: error: package android.security.keystore does not exist
mobile/src/dev/hapticbridge/mobile/SavedHosts.java:7: error: package android.util does not exist
mobile/src/dev/hapticbridge/mobile/SavedHosts.java:20: error: cannot find symbol
mobile/src/dev/hapticbridge/mobile/SavedHosts.java:22: error: cannot find symbol
mobile/src/dev/hapticbridge/mobile/ListeningAudio.java:3: error: package android.media does not exist
mobile/src/dev/hapticbridge/mobile/ListeningAudio.java:4: error: package android.media does not exist
mobile/src/dev/hapticbridge/mobile/ListeningAudio.java:5: error: package android.media does not exist
```

### localization (exit 0)

```sh
python tools/test-ui-localization.py
```

### artemis-source (exit 0)

```sh
python tools/test-unified-artemis-source.py <workspace>/hb-artemis-pinned
```

### alpha-stage (exit 0)

```sh
python -m unittest discover -s tools -p test_check_alpha_stage.py
```

### diff (exit 0)

```sh
git diff --check
```

### mobile-host-api29 (exit 0)

```sh
bash tools/test-mobile-host.sh <workspace>/hb-sdk/android-10/android.jar
```

### additional-portable-reviewed (exit 0)

```sh
dotnet exec --runtimeconfig <workspace>/evidence-overnight/final-exact-0e327513c6b7835048a983b8a9d8176cf1f865a0/core-only.json tests/HapticBridge.Tests/bin/Debug/net10.0-windows/HapticBridge.Tests.dll --filter \(FullyQualifiedName~ApolloAdminTests\|FullyQualifiedName~ApolloAssociationResponderTests\|FullyQualifiedName~AppearancePreferenceTests\|FullyQualifiedName~ControllerGraphicsTests\|FullyQualifiedName~DiagnosticExportTests\|FullyQualifiedName~HapticPcmCaptureTests\|FullyQualifiedName~MobileDiagnosticStoreTests\|FullyQualifiedName~NativeTestSessionTests\|FullyQualifiedName~PcSetupTests\|FullyQualifiedName~ReadinessTests\|FullyQualifiedName~SetupRecoveryTests\|FullyQualifiedName~SetupRepairTests\|FullyQualifiedName~ComprehensiveUnitTests\|FullyQualifiedName~WasapiLoopbackTests\|FullyQualifiedName~WasapiTestSignalTests\|FullyQualifiedName~WirelessAssociationTests\|FullyQualifiedName~PlaybackPathPresentationTests\|FullyQualifiedName~GameFeatureCompatibilityTests\)\&Name\!~LiveInstalledHostIdentity\&Name\!~ProtectedCertificateFallbackVerifiesTheWindowsPeerBeforeTls\&Name\!~NormalInspectionNeverClaimsOperational --results-directory <workspace>/evidence-overnight/final-exact-0e327513c6b7835048a983b8a9d8176cf1f865a0/additional-reviewed-results
```

### fallback-phase-probe (exit 0)

```sh
dotnet run --project hb-fallback-phase-probe -c Release
```

## Outcome interpretation

The original serial run intentionally retained nonzero exits, including exactly identified native Windows dependencies, the all-skipped trusted-signing safety gate and an invocation using an absent Android path. Reviewed portable rerun and API29 host rerun use identical code. Do not convert these into native Windows or signed/physical passes. Any remaining genuine failure is separately reported.

## Measurements

Numerical evidence, including actual per-block percentile/allocations and cache/interop counters, is preserved in the accompanying sanitized JSON. Digital output is not physical motor response.
