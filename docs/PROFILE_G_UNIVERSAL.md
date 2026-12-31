# Profile G — Sensa HD Universal (custom provider)

Profile G is an experimental, capability-driven PCM-to-Sensa pipeline. It is included in the Android app and can be selected during the same per-attachment approval flow as Profile F. On V2 Pro it is available as an explicit PCM reconstruction preview. Profile E remains the default.

## Data path

Incoming 4 kHz stereo PCM is analyzed once into a common logical frame containing independent grip bands, four within-frame amplitude points and transient events. A `SensaHdCapabilities` record is created only for an identified USB route. `SensaUniversalProvider` applies the route's reported software limits and encodes through that route's existing report codec. `SensaHdOutput` owns USB discovery, permission, acknowledgement, cancellation, silence and cleanup. Both imported/local playback and wireless PCM use this path; Artemis uses the existing wireless source.

This is a **custom USB provider**, not the official Interhaptics controller provider. Profile F remains available with its existing selectable render modes. Profile G chooses one route mode automatically and does not use the Interhaptics ARM64 engine for controller output. The public engine SDK defines provider callbacks, but the official Android Sensa controller provider remains unavailable. See [the 2.6.1 research](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/docs/SENSA_ANDROID_RESEARCH_2.6.1.md).

## Qualified software routes

| Identified USB route | Profile G mode | Logical limits used | Qualification boundary |
| --- | --- | --- | --- |
| Kishi V3 Pro `1532:0724` | SDK 10 ms | 3 bands, 2 transients, stereo | Existing Profile F interface and report/ACK path; firmware approval remains required |
| Kishi Ultra `1532:071a` | Ultra 10 ms | 1 band per grip, no transients | Existing Ultra 20-byte report codec and route-specific endpoint |
| Kishi V3 Pro XL `1532:0727` | XL HID design 10 ms | 3 bands, 2 transients, stereo | Existing metadata/design negotiation and restore lifecycle; model path only |
| Kishi V3 Pro XL `1532:0729` | XL dual 30 ms | 2 bands, no transients, stereo | Existing stream-only Android report path; never sends the 0727 design commands |

Capabilities here are qualified software route limits, not standardized metadata advertised by the hardware. The app rejects unidentified PIDs, interfaces, endpoints, modes and unapproved attachments. There is no claim that branding or a future controller guarantees compatibility. For routes that carry fewer bands or events, Profile G fits the available carriers and reduces the common representation to supported report fields. It adds no independent safety gain.

## V2 Pro reconstruction preview

Choose **Devices → Review rendering options** on the recognized V2 Pro and select a G target. The selector also returns to E. Approval lasts for the attachment. The target choices are V2 reference effects, Ultra, V3 Pro, XL HID and XL Android dual.

The preview uses `SensaUniversalProvider` for the same analysis and encoded fields used by the production G routes. It decodes those fields and synthesizes independent stereo PCM with continuous oscillator phase, interpolated amplitude keys and causal transient pulses. These synthesis choices are an evaluation model. The V2 USB initialization and native PCM packet writer remain unchanged. No Sensa report is sent to the V2. The preview counts PCM clipping and applies no automatic normalization or additional gain. Existing user strength and grip controls remain active.

Haptics cues, imported WAVs and the wireless stream use this path. Missed live deadlines discard stale input, reset the renderer and send silence before resuming. The existing V2 stop path sends silence and releases USB ownership. Preview results describe the reconstruction on the V2 actuators. They do not verify another controller's firmware, actuator response or timing.

## 2.6.5 response and quiet-effect improvements

Profiles F and G have independent, draggable strength-response graphs, applied on the next playback/session. Default response is identity; E is unchanged. The V2 Pro reference PCM path preserves quiet fitted carriers before device quantization, and its stereo meters reflect successful reconstructed digital output rather than input signal or measured actuator motion. These changes do not qualify physical Sensa HD output on the Ultra or V3 devices.

## Verification

`SensaRouteTests` exercises both grips on all four routes through synthetic PCM, renderer, model codec, report decoding (where the wire format is known), initial silence and final stop silence. Existing Sensa route tests continue to cover ACK failures, route isolation, missed slots and 0727 design negotiation. These are software transport simulations. These simulations do not establish physical Sensa HD output, actuator safety, real device acknowledgement or hardware latency. The owner physically confirmed Profile G output on Kishi V2 Pro in Horizon Forbidden West on 2.6.5 Alpha 5. Final stable physical and reconnect behavior, other preview targets, and actual Sensa HD controllers remain unqualified.

Build the host suite with:

```sh
tools/test-mobile-host.sh /path/to/android-29/android.jar
```

## Official integration and limitations

The Android game-facing Interhaptics engine experiment in Alpha 6 demonstrated dynamic parametric effect authoring against the ARM64 rendering engine with virtual body parts. It did not demonstrate a controller provider. Profile G does not bundle restricted SDK/runtime binaries or impersonate another app. Official runtime device discovery and future-controller compatibility therefore remain unavailable. The custom provider continues to depend on the current model-specific USB report adapters and explicit user approval.

Physical Sensa HD controllers were unavailable for this revision. Profile G remains experimental on every Sensa route until real devices and firmware versions are verified. A successful simulation or APK build is not physical compatibility evidence.
