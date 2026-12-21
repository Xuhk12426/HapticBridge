# HapticBridge 2.6.2 — Known limitations and troubleshooting

- **Windows publisher warning:** the established Authenticode certificate is self-signed. Verify the release digest and signed package manifest. Never disable validation.
- **Sensa HD:** F/G are experimental, limited to supported device/firmware routes with per-attachment approval. The official Android provider remains unconfirmed. V2 Pro Profile G is a reconstruction preview through V2 PCM, not evidence of newer actuators' output.
- **Artemis:** integrated streaming remains experimental despite successful owner testing on Alpha 8. Network-specific recovery and other hardware combinations are not guaranteed. Prefer a PC hotspot if direct Wi-Fi is unstable on your setup.
- **USB:** detection/input does not imply initialized haptics. Use the app's permission or initialization retry, and enable OTG if required. Controller-only mode requires readiness; streaming may work without haptics.
- **Diagnostics:** meters indicate digital signals; end-to-end tests bypass an actual game's own implementation. Direct wireless tests also bypass WASAPI capture. Local tests bypass the Windows and network stages.
- **Qualification limits:** owner acceptance covers the tested Kishi V2 Pro setup. Stable automated regression, upgrade and updater checks passed; fresh driver install and UAC were not repeated. Do not generalize to all models, networks or games.

See [stable qualification](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.2/HapticBridge-2.6.2-Qualification.md), [release notes](RELEASE_2.6.2.md), and [streaming status](ARTEMIS_STATUS.md).
