# Runtime next launch, private candidate only

This coordinator source is deliberately dormant in the shipping app. The original
direct-launch observer package pins are unchanged. NextLaunchPins is empty and
NativeNextLaunchQualified is false. No native Windows qualification is asserted.

Run `dotnet run --project tests/RuntimeNextLaunchCoordinator` to check exact
one-use grant plus independent process-watch binding, wrong process, policy/profile
change, expiry, package drift and teardown using controlled fake process identity.
Run existing SpatialLab host arm and RuntimeNextLaunchClient fixtures too. These
do not prove Windows pipe, loader or stock game execution.

For private source-level native qualification only:
1. Use actual authorized exact Windows Unity 2019.4.40f1 or 2022.3.5f1 Mono x64 game with existing permitted BepInEx. Record actual reference hashes/layout. Build HapticBridge-owned observer with runtime-mono/build-next-launch-candidate.py using C# 7.3 compiler and no proprietary assembly redistribution. Compare two deterministic compiler builds and ZIP hashes. Packages contain only the plugin and manifest.
2. Explicitly pin the exact private candidate ZIP and assembly in *separate* NextLaunchPins compile-gated by HB_EXPERIMENTAL_NEXT_LAUNCH_HOST. Do not replace direct package pins. Leave NativeNextLaunchQualified false.
3. Build Windows-targeted app with that flag, stage only approved owned candidate in its RuntimeAdapters directory. Install via explicit allowed offline action; confirm game build and adapter identity changed, only scoped files installed. Verify receipt, loader and actual bytes. Do not use store rows without exact registered player executable.
4. Configure automatic engine observation and enforce idle before explicitly arming the next launch. Test launch within 30 seconds from exact registered executable while listening audio unchanged. Record kernel PID, creation FILETIME, exact image and build, grant health, measured source data and lifecycle. Try wrong game, second process, prior process, timeout, package change and explicit cancel. No engine ownership before grant, independent scan and measured nonce heartbeat; observe-only renders V2.
5. Confirm host pipe closure immediately revokes health; game exit and ambiguous process retire the session. Application restart must have no inherited arm. Profile/policy changes must revoke the original session. New permissions require explicit arm.
6. Verify actual observation/classification profiling, partial-policy ownership and normal fallback independently. Windows controller and physical response separately. Reversible removal only of receipt-owned unchanged files.

The optional Linux installer fixture archive is never pinned; its ELF manifest
only permits exercising receipt/rollback logic using an independently acquired
stock Linux layout. A real Windows-labeled archive must be rejected there. No
evidence from a Linux fixture proves native Windows runtime compatibility.
