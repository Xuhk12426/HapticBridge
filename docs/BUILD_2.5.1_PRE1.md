# Build HapticBridge 2.5.1-pre.1

The exact prepared Android tree is in `prepared/`. The first-party Windows companion, shared Mobile sources and integration and test scripts are in `first-party/`. The dependency inventory and the source input receipts identify upstream revisions, packages and SHA-256 values. The accompanying release manifest records each distributed library hash and the Android signing certificate.

## Android

Use a short checkout path, JDK 17, Android compile SDK 36 and NDK 27.0.12077973. Set ANDROID_HOME to the SDK root. In `prepared/`, run `gradlew.bat :app:assembleNonRoot_gameDebug` on Windows or `./gradlew :app:assembleNonRoot_gameDebug` on Linux. The Gradle wrapper and build files specify the flavors and dependencies. The experimental package is dev.hapticbridge.artemislab.noirdebug, version code 58, with min SDK 29. Stable Mobile uses a separate package. Build-time and internal Android version strings were retained from the validated candidate.

Read BUILD.md for the pinned OpenSSL archives, original Opus dependency and exact official OpenSSL build procedure. The OpenSSL 4.0.2 dependency sources, CI workflow and licenses are in `native-sources/`.

The ARM APKs use the unmodified official OpenCV 4.12.0 Maven AAR. The OpenCV source release documents its Android AAR build in `platforms/android/build_java_shared_aar.py`. Its separately fetched native components are supplied under `dependency-sources/`. The x86 and x86_64 APKs instead use an IPP-free build of the same OpenCV release. Build once per x86 ABI from the included OpenCV source with NDK 27.0.12077973, Ninja 1.12.1, CMake 3.31.8, Ant 1.10.15 and JDK 17. Use the Android CMake toolchain with API 21, shared libc++, Release, BUILD_LIST=core,imgproc,java, BUILD_SHARED_LIBS=OFF, BUILD_FAT_JAVA_LIB=ON, ANDROID_PROJECTS_BUILD_TYPE=GRADLE, and WITH_IPP, WITH_TBB, WITH_OPENCL, WITH_ITT, WITH_ADE and WITH_FFMPEG all OFF. Disable tests, examples and Android projects. Build the opencv_java target. The supplied PowerShell script records the full tested command line, including 16 KiB ELF page alignment. Its scratch checkout paths can be replaced with the paths of your extracted source, SDK and tools.

For each x86 Gradle output, replace `lib/<abi>/libopencv_java4.so` with the generated `jni/<abi>/libopencv_java4.so`. Preserve all other APK payload entries and remove its prior signature. The included replacement script shows the ZIP entry and compression handling. Run Build Tools 35.0.0 `zipalign -P 16 -f 4` then `apksigner sign` with your own keystore. Use the same key across your own upgrades. Distribution keys are private. Verify with `apksigner verify --print-certs` and `aapt2 dump badging`. A self-built package uses its builder’s signing certificate.

Application and native dependency notices are supplied in the prepared tree and dependency source archives. The Android LLVM libc++ runtime is the unmodified input from the official OpenCV AAR, which lists NDK 27.2.12479018. The source input receipts record the artifact and Android LLVM reference. LiteRT 1.4.0 includes its Bazel dependency definitions and build rules. MiDaS model provenance records Qualcomm’s published artifact digest, the MIT notice, upstream model implementation and original weights.

## Windows

From `first-party/`, use .NET 10 on Windows and run `dotnet test tests/HapticBridge.Tests -c Release` followed by `dotnet publish src/HapticBridge.UI -c Release -r win-x64 --self-contained false -o build/portable`. Run the companion with the Windows x64 .NET 10 Desktop Runtime. Apollo, VIIPER and USB/IP are separately acquired integration dependencies. The source verification lists the 97 distributed Windows portable-PDB document checksums matched to this snapshot.

The prerelease is experimental and can coexist with stable Mobile. To return to stable, close the experimental Windows companion and run the 2.5.0 companion with stable Mobile.
