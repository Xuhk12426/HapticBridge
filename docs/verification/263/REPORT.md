# 2.6.3 qualification

## Automated and simulated checks

- Windows build succeeded. Final Windows regression passed 173, failed 0, skipped 11 of 184. Skips include opt-in live and Java interoperability tests.
- Six targeted PC Setup tests passed. They cover version and hash comparison, installation eligibility, explicit approval, simulated cancellation and integrity failure.
- Avalonia headless rendering passed at 640 and 1040 pixels in light and dark themes. Captures are in the local cache under hb-263-pc-setup-ui.
- Android host compilation and protocol, rendering and update tests passed. Android source behavior is unchanged. Only the manifest version changed.
- Windows release-mode framework-dependent x64 publication succeeded locally. The candidate is unsigned and has no release update manifest.

## Configured Windows PC

An opt-in test created a virtual DualSense through the production VIIPER bridge, found its active audio endpoint, played a virtual test signal and received packets through production WASAPI capture. The bridge removed its owned bus afterward. The first test attempt incorrectly excluded reused inactive endpoint IDs. The corrected test passed.

Downloaded vendor packages were checked against pinned hashes. Windows reported valid signatures for USB/IP and HidHide. The pinned Apollo installer was unsigned. No dependency installer was executed on the configured PC.

## Remaining qualification

No clean Windows VM or Windows Sandbox was available through the checked tools. Real missing-component installation, repair, elevation cancellation, restart behavior and Apollo configuration preservation still need isolated testing. Simulated cancellation and integrity failure do not establish vendor installer behavior.

Signed Windows and Android packages, in-place update and rollback, and live release-feed discovery remain unqualified. Android emulator installation was not performed. No physical phone or controller testing was performed.

Publication is withheld pending essential qualification. The latest published stable release remains [2.6.2](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.2).
