# Profile G — Sensa HD Universal (custom provider)

Profile G is an experimental, capability-driven PCM-to-Sensa-HID pipeline. It is included in the Android app and can be selected during the same per-attachment approval flow as Profile F.

## Data path

Incoming 4 kHz stereo PCM is analyzed once into a common logical frame containing independent grip bands, four within-frame amplitude points and transient events. A `SensaHdCapabilities` record is created only for an identified USB route. `SensaUniversalProvider` applies the route's reported software limits and encodes through that route's existing report codec. `SensaHdOutput` owns USB discovery, permission, acknowledgement, cancellation, silence and cleanup. Both imported/local playback and wireless PCM use this path; Artemis uses the existing wireless source.

This is a **custom USB provider**, not the official Interhaptics controller provider. Profile F remains available with its existing selectable render modes. Profile G has a distinct capability-selected pipeline and chooses one route mode automatically; it does not reuse the Interhaptics ARM64 engine for controller output. The official Android controller provider was not found in the publicly accessible integration materials reviewed for Alpha 6, and no new public provider interface is available in this implementation.

## Qualified software routes

| Identified USB route | Profile G mode | Logical limits used | Qualification boundary |
| --- | --- | --- | --- |
| Kishi V3 Pro `1532:0724` | SDK 10 ms | 3 bands, 2 transients, stereo | Existing Profile F interface and report/ACK path; firmware approval remains required |
| Kishi Ultra `1532:071a` | Ultra 10 ms | 1 band per grip, no transients | Existing Ultra 20-byte report codec and route-specific endpoint |
| Kishi V3 Pro XL `1532:0727` | XL HID design 10 ms | 3 bands, 2 transients, stereo | Existing metadata/design negotiation and restore lifecycle; model path only |
| Kishi V3 Pro XL `1532:0729` | XL dual 30 ms | 2 bands, no transients, stereo | Existing stream-only Android report path; never sends the 0727 design commands |

Capabilities here are qualified software route limits, not standardized metadata advertised by the hardware. The app rejects unidentified PIDs, interfaces, endpoints, modes and unapproved attachments. There is no claim that branding or a future controller guarantees compatibility. For routes that carry fewer bands/events, Profile G reduces the common representation to the supported report fields; it does not attenuate amplitudes by a user-independent safety factor.

## Verification

`SensaRouteTests` exercises both grips on all four routes through synthetic PCM, renderer, model codec, report decoding (where the wire format is known), initial silence and final stop silence. Existing Sensa route tests continue to cover ACK failures, route isolation, missed slots and 0727 design negotiation. These are software transport simulations. No physical output, actuator safety, real device acknowledgement or end-to-end hardware latency has been verified by HapticBridge.

Build the host suite with:

```sh
tools/test-mobile-host.sh /path/to/android-29/android.jar
```

## Official integration and limitations

The Android game-facing Interhaptics engine experiment in Alpha 6 demonstrated dynamic parametric effect authoring against the ARM64 rendering engine with virtual body parts. It did not demonstrate a controller provider. Profile G does not bundle restricted SDK/runtime binaries or impersonate another app. Official runtime device discovery and future-controller compatibility therefore remain unavailable. The custom provider continues to depend on the current model-specific USB report adapters and explicit user approval.

Physical Sensa HD controllers were unavailable for this revision. Profile G remains experimental on every Sensa route until real devices and firmware versions are verified. A successful simulation or APK build is not physical compatibility evidence.
