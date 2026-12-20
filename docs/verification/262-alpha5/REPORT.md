# HapticBridge 2.6.2 Alpha 5 qualification

The implementation continues Alpha 4 at f41d14c and the Alpha 5 development
base at 140fdd5. The Alpha 3 comparison starts at 301057c. The release remains
a prerelease. Version 2.6.1 remains the stable release.

## Issue dispositions

Each row summarizes the Alpha 4 implementation, the independent review and
the resulting work. Physical checks are listed separately from software
evidence. No physical phone, controller, wireless ADB or physical-device
installation was used.

| Issue | Alpha 4 and review | Alpha 5 change and evidence | Physical verification |
| --- | --- | --- | --- |
| 1 | Alpha 4 unified Haptics settings wording. Reviewed navigation and accessibility text. | Preserved the wording. Windows bindings and emulator interaction cover the entry. | None for terminology. |
| 2 | Alpha 4 separated controller detection from USB authorization. Reviewed enumeration, permission and detach handling. | Preserved the independent readiness path. Host tests cover detection and input state, and the emulator shows the disconnected state. | Attach, deny permission, reattach and return from gameplay on the controller. |
| 3 | Alpha 4 made Wireless the initial Windows page. Reviewed dashboard construction. | Preserved the default. Windows startup and headless rendering tests cover it. | None for initial page selection. |
| 4 | Alpha 4 separated Apollo management and controller ownership. Reviewed both startup orders and stream gates. | Removed the remaining Apollo DS4 setup gate and obsolete controller launcher. Local tests observe the live wireless controller. Windows tests exercise startup and controller lease handling. | Verify both start orders, one virtual controller and return from a real stream. |
| 5 | Alpha 4 removed Stream haptics navigation while its setup and launcher code remained. Traced the Windows setup, controller and integration references. | **Software complete.** Removed exclusive setup, DS4Windows integration and launcher paths, with their obsolete tests. VIIPER, live input and shared PCM remain. Windows compilation and controller lifecycle tests cover the retained paths. | Check a real VIIPER controller during PC play and streaming. |
| 6 | Alpha 4 removed External audio navigation. Reviewed endpoint selection, setup and capture dependencies. | **Software complete.** Removed Voicemeeter, VB-CABLE and SoundSync setup and routing. Native capture and listening remain. Generic virtual-endpoint filtering keeps virtual sinks out of the physical output picker. Windows audio and playback tests cover the retained paths. | Verify audible listening and haptics on the intended outputs. |
| 7 | Alpha 4 added polling feedback and a known-address probe. Reviewed the upstream discovery binder, saved database and host identity. | **Software complete.** The page uses actual mDNS request and failure state, labels saved hosts from the startup database, probes the authenticated companion address, and retains manual entry. Pinned identity permits address relocation. Host fixtures cover matching and fallback, and integrated UI tests cover navigation. | Verify real mDNS discovery, pairing and address changes across both networks. |
| 8 | Alpha 4 restored Android Back handling. Reviewed the integrated activity and host navigation paths. | Preserved Back and dashboard behavior. API 29 emulator interaction covers host entry, settings and return. | Verify paired library and gameplay return on the device. |
| 9 | Alpha 4 introduced exclusive local playback and stale PCM discard. Reviewed the output gate and cancellation. | Preserved the gate. Host suites cover handoff, interruption, timeouts and writer failures. Emulator interaction selects cues and checks unavailable USB behavior. | Test actual wireless and WAV output, repeated requests, detach and input continuity. |
| 10 | Alpha 4 allowed live renderer changes. Reviewed E/F/G selection and active output. | Preserved waveform algorithms and hardware checks. Emulator interaction switches the selection, and host suites exercise writer ownership and supported routes. | Verify E/F/G output, unsupported hardware and recovery while connected. |
| 11 | Alpha 4 removed the disconnected placeholder artwork. Reviewed the artwork resolver. | Preserved the bundled artwork and empty presentation. Host fixtures and emulator interaction cover the disconnected state. | Confirm each physical controller model. |
| 12 | Alpha 4 added hotspot offers and network binding. Review found offers could be lost in the background and the original connection could close before candidate authentication. | **Software complete.** Eligible offers wait for foreground and permission, expire after 30 seconds and respect denial. A pinned TLS probe authenticates the candidate before releasing a modern host session. Older hosts use bounded break-before-make. Failed migration releases the binding and retries the ordinary route. Changed credentials reset backoff. Sustained packet gaps, lateness and jitter trigger fallback with hysteresis. Robolectric covers background, delayed permission, denial, failed candidate and changed credentials. Java/Windows TLS tests cover probe authorization and pin rejection. | Android approval and reuse, radio loss, sleep/wake, real route selection and sustained gameplay quality need physical testing. |
| 13 | Alpha 4 separated connecting states and added timeouts. Reviewed companion authentication, Apollo association, library loading, VIIPER ownership, native startup and decoder teardown. | **Software implementation complete.** Removed the unrelated USB initialization gate, retained the authenticated host and controller ownership checks, and report streaming only after a decoder buffer is submitted. Native connection start and stop serialize ownership. Interrupted streams can relaunch the same authorized app after companion recovery with bounded retries and the same host pin. Integrated compilation and association, controller and connection fixtures cover the software paths. | ApolloService was stopped and starting it required unavailable administrator approval. No real video session was established. Verify paired Desktop, Steam and Virtual Desktop launch, actual video and audio, route changes and recovery on a configured host. |
| 14 | Alpha 4 exposed native Apollo PIN management. Reviewed authenticated management requests, rejection and confirmation. | Preserved the authorized pairing path. Windows management and protocol fixtures cover success and failure responses. | Confirm new PIN pairing and cancellation with a live Apollo host. |
| 15 | Alpha 4 removed misleading Game library and Legacy/Cortex navigation. Reviewed retained navigation. | Preserved the streamlined Remote play page. Exclusive legacy internals are also removed under issues 5 and 6. Windows rendering and emulator interaction cover the visible routes. | None for navigation. |
| 16 | Alpha 4 added in-memory fixed-size events and a Windows summary. Review found missing crash retention, incomplete context and fragile final delivery. | **Software complete.** Private bounded journals keep the active and most recent failed session, plus a short-lived intentional-stop receipt. Negotiated synchronization replays host-scoped events with sequence deduplication and acknowledgements. A bounded Windows worker persists and rotates reports outside the controller path. Reports include USB, renderer, network, audio, Artemis, Apollo and VIIPER context. Windows supports search, refresh and combined export. Android offers a settings share action. JVM crash/restart, isolation and stop tests, Windows store and TLS tests, and emulator settings interaction cover these behaviors. | Verify a real failure and recovery with the Kishi attached, and physical output continuity during synchronization. |
| 17 | Alpha 4 kept the Apollo starting state pending until readiness. Reviewed polling and duplicate starts. | Preserved the pending state and removed the unrelated DS4 requirement. Windows tests cover delayed readiness and startup state. | Verify real service crash and shutdown races on a configured host. |

## Networking and streaming

Android uses the system Wi-Fi approval flow on Android 10 and newer. Credentials
travel through the authenticated encrypted connection and are discarded after
the offer or permission window. A failed direct probe leaves the existing
connection intact. Direct socket factories and process binding cover companion
traffic and native Artemis sockets respectively. Binding is released on loss
or stop. Native streaming is restarted when a route change invalidates its
connection. Recovery is bounded and checks the original companion and Apollo
identities. Android controls whether a previously approved network reconnects
without another system prompt.

The generated Artemis source uses the pinned upstream checkout. Discovery
continues on ordinary and direct networks. The companion address is probed
directly and the upstream host database retains the host UUID. The library
timeout and the native video submission signal represent different stages.
Source inspection and compilation establish these paths. Live Apollo video
and radio routing remain unverified.

## Diagnostics

The negotiated channel retains compatibility with older clients. Structured
events contain session IDs, sequence numbers, timestamps and bounded numeric
context. They exclude credentials, pairing PINs, keys and PCM samples.
Android keeps at most 128 events per session and rotates failed sessions.
An intentional stop retains a temporary receipt for delivery or at most
15 minutes. Acknowledgement removes transferred failure evidence. Interrupted
delivery is replayed only to the same authenticated host. Windows keeps at
most two sessions of 128 events for the current phone, with explicit exports
outside automatic retention. The report includes unavailable values when
measurements are absent.

Host crash tests terminate a separate JVM and reopen the journal. Loopback
TLS tests exercise negotiated events, replay, pairing rejection, candidate
authentication, controller reconnect and resource cleanup over 100 sessions.
The Android fallback uses the standard share chooser. The separate Android
Diagnostics navigation was removed.

## Legacy components

Removed the external streaming and audio setup paths, legacy controller launcher,
DS4Windows setup gate, Voicemeeter adapter, SoundSync adapter, prerequisite
installer and their dedicated UI and tests. VIIPER installation lookup still
recognizes a historical DS4Windows installation location because the current
VIIPER backend may reside there. Endpoint classification recognizes known
virtual audio names to exclude them from the physical listening picker.
The Android CortexConfiguration name remains on the shared Kishi firmware
command implementation used by the supported native renderer. Profile E
remains the default and F/G reconstruction and hardware approval checks remain
unchanged.

## Verification

- Windows host suite with Java TLS interoperability passed 170 tests. The
  100-session stress fixture checks controller leases, capture cleanup and
  established sockets. Windows updater tests exercise signed installation,
  rejection and rollback using disposable fixtures.
- The mobile host suites passed controller, PCM, output ownership, journal
  recovery, updater selection, discovery and renderer fixtures.
- The clean Android integrated build produced all four ABIs and passed
  55 Robolectric tests with no failures or skips. Three direct-route tests
  cover foreground and delayed permission, denial, and candidate failure with
  changed credentials. The API 29 emulator interaction smoke covers
  Play, Haptics, renderer selection, settings, export entry and Stream to phone.
- Headless Avalonia rendering captured the Windows Wireless and Diagnostics
  screens. Android screenshots were captured from the emulator. See
  [screenshots](screenshots/).
- The host controller serialization benchmark measured median 424 ns/report
  with diagnostic events disabled and 381 ns/report enabled over five
  alternating 100,000-report runs. It uses an in-process sink and excludes
  TLS, disk, Android scheduling and USB. The difference is measurement noise.
  The mobile Sensa host benchmark reported median 213.5 microseconds and
  P95 390.9 microseconds for its synthetic workload.
- All four signed APKs passed signer, branding, version, ABI and native hash
  checks. The signed Windows package passed its pinned signature and integrity
  verifier. An API 29 emulator accepted an in-place upgrade from the signed
  2.6.1 x86_64 APK directly to the signed Alpha 5 APK. The host updater tests
  select Alpha 5 directly from 2.6.1 and Alpha 3/4 with prereleases enabled.
  Live feed and public asset verification follow publication. A library display,
  network join or enabled control alone does not establish video, routing or
  tactile output.

## Publication and remaining physical checks

The release manifest records the exact source commit and asset digests.
The Windows package and release manifests use the established signing identity.
The four Android APKs retain the existing package identity and signer.
Keep 2.6.1 as the latest stable release. The release notes record the
post-publication feed and asset checks.

After updating once, connect the Kishi, pair with the PC, test both Apollo
startup orders, approve or decline the hotspot, and launch a real game.
Check video, listening audio, input, haptics, renderer transitions, return to
PC display, disconnect and recovery. Export the combined report if a problem
occurs. Physical radio, USB, tactile and streaming checks remain pending.
