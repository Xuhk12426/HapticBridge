# HapticBridge 2.6.2 Alpha 5 development qualification

Status: **not qualified for publication**. This is a working implementation based on
Alpha 4, commit f41d14c88b2a5e846282f9d1835bb07117c866ed. The Alpha 3 comparison
starts at 301057cad213ab9819ada4b72d8ca86e4a136c71. The public stable remains 2.6.1.
No physical phone, controller, or wireless ADB was used.

## Issue dispositions

The Alpha 4 descriptions below come from its qualification report and the
corresponding source changes. Verification describes this development pass.

| Issue | Alpha 4 and independent review | Change and remaining work |
| --- | --- | --- |
| 1 | Renamed Haptics settings across navigation and guidance. Reviewed the retained navigation and emulator controls. | Preserved. Emulator smoke checks the Haptics entry. No physical check needed for wording. |
| 2 | Separated controller detection from USB authorization. Reviewed the service readiness and controller metadata paths. | Preserved. Host tests cover permission and detach state. Physical attach, denial, and reattach remain untested. |
| 3 | Selected Wireless at Windows startup. Reviewed dashboard initialization. | Preserved. Windows suite covers startup state. |
| 4 | Removed automatic legacy launch and separated controller ownership from Apollo management. Reviewed the Windows acquisition and Artemis gates. | Removed the USB initialization prerequisite for video launch. Actual phone-first and Apollo-first ownership and virtual-controller uniqueness need a live host. |
| 5 | Removed Stream haptics navigation. Reviewed remaining setup and controller references. | **Incomplete.** The legacy setup engine, DS4Windows adapters and prerequisite packages still compile. Shared VIIPER code uses DS4Windows installation lookup. Separate shared lookup and retire exclusive paths. |
| 6 | Removed External audio navigation. Reviewed audio endpoint and setup references. | **Incomplete.** Removed the unused dependency-inventory diagnostics service. Voicemeeter, SoundSync and VB-CABLE setup implementations remain. Native listening remains unchanged. |
| 7 | Added host polling feedback and a companion-address probe. Reviewed the generated Artemis host manager. | Saved labels now use the database at service startup. Discovery status follows the mDNS request and failure callback. Build verifies integration; real discovery, address changes and retries remain unverified. |
| 8 | Restored Android Back navigation. Reviewed the integrated host actions and navigation path. | Preserved. Emulator smoke exercises entry and return. In-game return remains unverified. |
| 9 | Added exclusive local playback handoff and stale PCM discard. Reviewed the writer gate tests. | Preserved. Host tests exercise handoff and cancellation. Physical output and input continuity remain unverified. |
| 10 | Enabled rendering changes through the writer gate. Reviewed selection and output readiness paths. | Preserved. Emulator smoke switches F to E without USB. Hardware E/F/G transitions and failure recovery remain unverified. |
| 11 | Hid disconnected artwork and retained controller drawings. Reviewed the existing presentation. | Preserved. Emulator smoke checks disconnected controls. Physical model artwork remains unverified. |
| 12 | Added TLS hotspot offers and network-specific sockets. Reviewed the request, reconnect and process-binding paths. | **Incomplete.** Pending offers expire after 30 seconds and process on resume. Changed offers can retry after failure. Direct degradation uses three five-second windows of packet gaps, lateness and jitter; reconnect uses capped backoff. The existing connection still closes before replacement authentication because Windows serves one session at a time. Native Artemis routing and automatic video recovery remain unverified. Radio approval, denial and rollback need device tests. |
| 13 | Added timeouts and separate connection states. Reviewed generated launch gates and connection teardown. | **Incomplete.** Removed USB initialization from video readiness, removed misleading ready-stage text and allowed companion reconnection after gameplay loss. No actual video session was established. Automatic stream resumption and the original failure remain unresolved. |
| 14 | Exposed native Apollo PIN management. Reviewed authenticated management and pairing test paths. | Preserved. Mock and protocol tests cover authorization and rejection; live new pairing remains unverified. |
| 15 | Removed Game library and Legacy/Cortex navigation. Reviewed the remaining routes. | Preserved. Legacy setup internals remain under issues 5 and 6. Emulator smoke checks the streamlined navigation. |
| 16 | Added fixed-size in-memory events. Reviewed event transport, shutdown and Windows report generation. | **Incomplete.** Added private bounded journals, host-scoped failed-session replay, a negotiated acknowledgement, intentional-stop markers, bounded Windows persistence and runtime summaries. Host crash recovery and isolation pass. Full structured failure context, interrupted transfer fault injection and Windows/Android disconnect race qualification remain outstanding. |
| 17 | Kept Apollo Starting until readiness or deadline. Reviewed polling and startup state tests. | Preserved. Windows tests exercise delayed readiness and configuration. Real service crash and shutdown races remain unverified. |

## Evidence and limits

- Android host suites exercised controller mapping, framing, ownership handoff,
  updater selection and journal rotation. Separate JVMs exercised abrupt termination
  and host isolation. Route quality tests use simulated counters.
- Integrated Android debug assembly and 52/52 Robolectric tests passed from
  the committed source. API 29 emulator interaction exercised Haptics, rendering
  selection, local cue gating, Diagnostics, Settings and Stream to phone.
- The Windows suite passed 201/201, including Java TLS interoperability and
  bounded store tests. A repeated run exposed test storage sharing; the test
  server now uses an in-memory store.
- Host controller serialization benchmark measured median 174 ns/report disabled
  and 168 ns/report enabled over five alternating 100,000-report runs. This
  synthetic in-process sink excludes TLS, disk, Android scheduling and USB.
  The difference is within measurement noise and establishes no device latency gain.
- Version 78 and prerelease ordering allow an Alpha 3 or 4 selection directly.
  An API 29 emulator accepted an in-place debug-signed 77 to 78 upgrade.
  Official signing identities and updater installation remain unverified.
- Emulator screenshots are in [screenshots](screenshots/). They show the
  qualification build before the version-only upgrade.
- No physical radio, Apollo video, controller tactile or listening verification
  was performed. No release assets were signed, uploaded or verified.
  ApolloService was stopped and no authorized live streaming session was available.

## Release blockers

Complete retirement of exclusive legacy setup code, exercise real Artemis
streaming and recovery, qualify direct route migration and diagnostics shutdown
under injected failures, and verify official signed upgrade and release assets
before publishing. Preserve existing Profile E/F/G algorithms and signing pins.
