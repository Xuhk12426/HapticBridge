# HapticBridge 2.6.2 Alpha 7

This prerelease improves connection recovery and Apollo association handling, fixes a Windows Apollo view crash, and refines the Android and Windows interfaces.

- Preserve authenticated fallback during Direct Wi-Fi handoff and bound retries.
- Refresh invalid signed Apollo associations and use the authenticated companion address for video after identity verification.
- Handle detached Avalonia theme resources safely and keep navigation available during refresh.
- Release delayed controller input and resume on fresh reports.
- Show the live DualSense illustration on Haptics. Simplify touchpad settings and improve landscape scrolling and PC selection.

## Verification and limitations

Windows regression passed 176 tests with zero skipped. Android integrated tests passed 57 cases. All four APK ABIs passed signer, branding and native checks. Windows package signature and integrity passed using the established self-signed identity.

The owner confirmed live Desktop video on the existing Apollo pairing through the PC hotspot. Direct Wi-Fi migrated successfully during physical testing, then reset after approximately 80 seconds and recovered on home Wi-Fi. Extended Direct stability remains unqualified and the owner accepts this network limitation. Physical Kishi verification remains pending. Windows rapid navigation was responsive during the observed test.

Alpha 7 is a prerelease. Stable qualification remains pending.
