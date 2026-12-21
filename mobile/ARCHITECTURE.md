# HapticBridge Mobile architecture

## Current 2.6.2 architecture

The released first-party Android interface uses Kotlin and Jetpack Compose Material 3. The Java backend remains responsible for activity lifecycle, USB permission and initialization, source preparation, playback, controller events and service actions. Existing native touch/controller views remain embedded where appropriate. The Artemis player and library remain in place.

- [CompanionScreen.kt](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/mobile/src/dev/hapticbridge/mobile/CompanionScreen.kt): navigation, preparation and controller gameplay.
- [Controls.kt](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/mobile/src/dev/hapticbridge/mobile/Controls.kt), [Studio.kt](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/mobile/src/dev/hapticbridge/mobile/Studio.kt), [Settings.kt](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/mobile/src/dev/hapticbridge/mobile/Settings.kt): UI controls, haptics and settings.
- [MainActivity.java](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/mobile/src/dev/hapticbridge/mobile/MainActivity.java), [PlaybackSession.java](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/mobile/src/dev/hapticbridge/mobile/PlaybackSession.java), [UsbController.java](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/mobile/src/dev/hapticbridge/mobile/UsbController.java): actual lifecycle, exclusive USB playback and permission state.
- [WirelessReceiver.java](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/mobile/src/dev/hapticbridge/mobile/WirelessReceiver.java): authenticated live PCM transport.

Required USB initialization gates DualSense controller entry; optional motion calibration does not replace readiness. Stream exit releases session resources without erasing saved pairing. The live stereo meters report digital signal peaks, not physical output. Profile E remains the default V2 Pro route; F/G are experimental and G is now a capability-driven provider with a V2 PCM preview, not the earlier isolated experiment.

[Frontend guide](../docs/FRONTENDS.md) · [Stable release](../docs/RELEASE_2.6.2.md) · [Current limitations](../docs/KNOWN_ISSUES_2.6.2.md)

## Historical architecture notes

The remaining sections document earlier development phases and are retained as protocol history, not as current profile strength or UI specifications.


> [Alpha 6 architecture and SDK experiment](../docs/RELEASE_2.6.0-alpha.6.md) · [Alpha 5 native workspaces and Direct route table](../docs/RELEASE_2.6.0-alpha.5.md). Earlier milestone notes follow.

HyperSense Native is automatic on Kishi V2 Pro. Sensa HD Direct requires per-attachment approval and model-specific validation. Sensa HD Universal is an isolated developer experiment. It shares the native PCM front end and pre-quantization spectral fit, with no APK provider, hardware transport or user setting. [Historical Profile E verification](../docs/FIRMWARE_NATIVE_2.5.0.md) · [Device compatibility](../docs/COMPATIBILITY_2.5.0.md)

Mobile uses Java 8-compatible source and targets Android 10/API 29. Android owns controller input interfaces 0–2 throughout playback. The finite playback API below describes the Phase 1 path. See [2.3.3 wireless playback](#233-wireless-playback) for the connected path.

| Layer | Source and responsibility |
| --- | --- |
| Android application | [MainActivity.java](src/dev/hapticbridge/mobile/MainActivity.java) handles controls, the document picker, controller events and foreground lifecycle. Its source worker prepares one finite cue or WAV at a time. |
| Controller discovery | [UsbController.java](src/dev/hapticbridge/mobile/UsbController.java) enumerates the compatible profile, watches attachment, checks permission, and sends an explicit single-use request to the private [UsbPermissionReceiver](src/dev/hapticbridge/mobile/UsbPermissionReceiver.java). |
| Session | [PlaybackSession.java](src/dev/hapticbridge/mobile/PlaybackSession.java) owns readiness, the source submission ticket, one PCM slot, one active USB operation, cancellation and status snapshots. A process-wide serial USB executor prevents Activity replacement from running two USB operations at once. |
| USB transport | [HyperSenseOutput.java](hypersense/src/dev/kishilab/diagnostics/HyperSenseOutput.java) checks the profile and endpoint layout, claims interface 3 with regular then forced fallback, writes the six reports, releases 3, claims 4 and writes to endpoint 0x03. Every operation releases claims and closes its connection. |
| Wire format | [HyperSenseProtocol.java](hypersense/src/dev/kishilab/diagnostics/HyperSenseProtocol.java) is byte-identical to the Phase 0 baseline. The first signed PCM word drives the left grip and the second drives the right on that rig. This class owns startup commands, packet framing and checksum. |
| PCM engine | [PcmClip.java](hypersense/src/dev/kishilab/diagnostics/PcmClip.java) validates and conditions finite PCM. [PcmPlayback.java](hypersense/src/dev/kishilab/diagnostics/PcmPlayback.java) schedules waveform packets at the internal default of 1,000 packets/s, checks complete writes and attempts three silent packets after waveform playback began. [TestSignals.java](hypersense/src/dev/kishilab/diagnostics/TestSignals.java) supplies the lab's bounded sustained cue and left/right isolation variants. |
| Update channel | [UpdateChecker.java](src/dev/hapticbridge/mobile/UpdateChecker.java) fetches the GitHub Releases feed, [UpdateVersion.java](src/dev/hapticbridge/mobile/UpdateVersion.java) parses and compares semver, [UpdatePolicy.java](src/dev/hapticbridge/mobile/UpdatePolicy.java) picks the newest release per channel, [UpdateDownloader.java](src/dev/hapticbridge/mobile/UpdateDownloader.java) downloads with resume and SHA-256 verification and [UpdateInstaller.java](src/dev/hapticbridge/mobile/UpdateInstaller.java) installs through PackageInstaller. [Automatic updates](../docs/AUTO_UPDATE.md) |

## Playback API

An Android caller refreshes discovery and uses UsbController.requestPermission() when needed. PlaybackSession is independent of Android types and uses a device identifier through its internal backend. Its public operations are thread-safe.

1. Call connect() after Android grants USB access. Status advances through Initializing to Ready when all six reports and one silent packet complete and the USB connection closes. Ready means the current attachment has passed that check. Each subsequent Start performs the same initialization before sending waveform packets.
2. Call beginSubmission() before preparing PCM. A nonzero ticket identifies one submission in the current foreground attachment. Pass it to submitStereo(ticket, samples) for interleaved left/right signed 16-bit PCM at 12,000 pairs/s, or to submit(ticket, PcmClip.readWave(stream)) for a prepared WAV clip. One pair through 96,000 pairs fit. submitStereo() copies and conditions the caller's data, so a caller may reuse the array when the method returns. A malformed submission throws IllegalArgumentException. reject(ticket, message) reports preparation errors. A superseded ticket returns false on submission.
3. Call start() to consume the staged clip. setStrength(0–100) applies attenuation to the next Start. At 100% the conditioned waveform is unchanged. Peak is capped at 8,500 codes and per-channel 100 ms RMS at 6,000 codes, with stereo balance preserved by a shared conditioning gain.
4. Call status() for permission, connection and playback states, buffered and remaining pairs, USB packet and delivered-pair rates, cumulative transfer failures and the latest error. Rates are computed from completed waveform packets and count all twelve wire pairs per packet, including final padding. They measure host delivery.
5. Call stop() to discard staged PCM and request cancellation, disconnect() to additionally invalidate readiness, or close() when disposing the session. Preparation results from a canceled or superseded ticket cannot queue. A canceled operation owns the worker until its cleanup returns.

Phase 1 prebuffers a whole finite clip. Starting with an empty slot produces an error, normal end sends stop silence, and a missed scheduling deadline or short transfer ends the run. A live stream would need a bounded producer ring with an explicit underrun policy and a source-loss signal. It can use the same stereo format and reuse the verified USB and packet layers.

## Android lifecycle

Pausing the Activity drops queued PCM and cancels work in progress. Rotation uses Android configuration handling, preserving the foreground Activity instance. Returning after canceled work requires a fresh Connect and Start. Idle USB readiness can survive the file picker for the same attachment. Detach cancels the active operation and invalidates all source tickets. A fresh launch starts idle. The USB control and waveform calls have 500 ms and 20 ms per-call timeouts respectively. A cable pulled during playback can prevent delivery of stop silence.

Finite local playback belongs to the active Activity. The Phase 3 foreground service owns wireless playback separately. If background USB playback is introduced, review the connectedDevice foreground service type, its permission and USB prerequisites, and OS restrictions on starting it. Controller event dispatch here depends on the focused Activity. A foreground service does not give that service access to those input events. [Android foreground services](https://developer.android.com/develop/background-work/services/fgs/service-types) · [Android controller input](https://developer.android.com/games/sdk/game-controller/controller-input)

## Phase 2 Windows PCM capture

The Windows source and tests were brought into the 2.x worktree from local release 1.4.2 at `f1524af0a5232a67e32cdffa310efe90390b3878`. Keep using its existing VIIPER virtual DualSense and endpoint enumeration. The live endpoint exposed 48 kHz, four-channel 32-bit IEEE float with mask 0x33 (FL, FR, BL, BR in ascending mask order). The existing channel validator also accepts the equivalent side-pair layout (0x603) and signed PCM16.

[WasapiHapticCapture.cs](../src/HapticBridge.Audio/Wasapi/WasapiHapticCapture.cs) reuses the endpoint activation, format validation and packet drain from [WasapiLoopbackRoute.cs](../src/HapticBridge.Audio/Wasapi/WasapiLoopbackRoute.cs). It copies the rear left/right pair directly from each shared-mode loopback packet, before the four-channel route's ring and VB-CABLE forwarding. The existing VIIPER speaker feedback and Windows listening output are separate. Their mixing, output conversion and physical endpoint volume are downstream of the tap. The tap preserves the bytes and sample rate reported by WASAPI. Windows shared-mode mixing, application/session gain and endpoint processing that occur before loopback cannot be removed by it.

- Pass an active DualSense render endpoint from [WindowsAudioEndpointService](../src/HapticBridge.Audio/Services/WindowsAudioEndpointService.cs) and a packet handler to `StartAsync(endpoint, handler, token)`. It returns the capture lifetime task. `Status` exposes state, native stereo format, frames read, discontinuity count and the last error. Endpoint or consumer failures also fault the lifetime task.
- The synchronous handler gets native little-endian interleaved left/right bytes, the format, frame count, endpoint position in frames, and the first frame's WASAPI QPC time in 100 ns units. A timestamp error flag invalidates the timing fields for that packet. Discontinuity flags mark gaps and silent flags represent zero-filled packets. The buffer is valid until the handler returns. Copy the data into a bounded queue for a consumer on another thread and return promptly.
- Call `StopAsync()` to signal and await shutdown. The supplied token can also end capture. Duplicate starts while a session is active fail explicitly. Start a fresh session after a stop or endpoint loss. Capture changes no endpoint volume, default routing or VIIPER state.

## 2.3.3 wireless playback

Windows listens on TCP 37843 for a local client. In the standard flow Mobile discovers the PC, shows a six-digit PIN, and waits for Windows and Mobile confirmation. Saved trust allows reconnection with the pinned Windows certificate and a device token. Standalone sessions use HB05 with input, touchpad, motion and readiness on the same authenticated connection. HB03 is the older haptics-only mode and HB04 adds controller input without the companion fields. [Windows listener](../src/HapticBridge.Audio/Wasapi/WirelessHapticServer.cs) · [Mobile receiver](src/dev/hapticbridge/mobile/WirelessReceiver.java) · [Mobile saved hosts](src/dev/hapticbridge/mobile/SavedHosts.java)

Each TLS connection is a distinct stream. A fixed 976-byte record contains a signed 64-bit big-endian sequence, a 64-bit big-endian sender elapsed time in milliseconds, and 960 bytes of 48 kHz signed little-endian stereo PCM. Each waveform record carries 240 frame pairs. Sequence -1 represents idle silence. The capture callback queues at most four records and the sender skips records older than 40 ms. An idle record is sent after 100 ms without waveform packets. The receiver validates ordering and rejects packets delayed by more than 60 ms relative to its observed baseline, with limited clock drift adjustment. TCP head-of-line delays can cause dropped PCM or a reconnect.

Current Mobile maps 48 kHz PCM to 4 kHz through a centered stereo FIR. HyperSense Native sends 12 pairs per 3 ms USB packet. Live playback targets an 18 ms refill, with a 15 ms escape for short cues. The queue trims toward 30 ms and discards samples and filter history older than 40 ms. Idle messages let fresh buffered PCM drain. Small sequence gaps insert silence and large gaps discard the queue. Direct uses a separate per-model envelope cadence.

The connected-device foreground service keeps the live session active across Activity pauses, including switching to Artemis. It authenticates with or without the Kishi and initializes permitted USB hardware with silence once pairing and the controller are available. A 600 ms read timeout cancels the current stream and USB playback. The service can retry temporary failures with a fresh buffer. USB detach cancels playback, and local playback and the service share serialized USB ownership. The connected UI waits for readiness. The [Vivo reconnect and motion observations](../PROGRESS.md#233-alpha-2-hardware-handoff) identify open physical lifecycle issues.

Optional listening audio uses a separate PCM lane and an Android AudioTrack worker. Kishi buttons and analog axes come from Android events while the Activity is focused. Touchpad and sensor fields share the standalone controller snapshots. See the [production latency audit](../docs/ARCHITECTURE.md#233-production-latency-audit) for timing boundaries, buffering assumptions and uncertainty.

### Local verification commands

With the existing DualSense test mode active, use the .NET 10 SDK from the 2.x checkout. Use fresh output paths for each capture.

```powershell
dotnet test ./tests/HapticBridge.Tests/HapticBridge.Tests.csproj
dotnet run --project ./tools/HapticPcmCheck -- list
dotnet run --project ./tools/HapticPcmCheck -- check captures
dotnet run --project ./tools/HapticPcmCheck -- record native-raw.wav
ffmpeg -i native-raw.wav -af aresample=12000 -t 8 -ac 2 -c:a pcm_s16le -map_metadata -1 -fflags +bitexact -flags:a +bitexact native-mobile.wav
```

The check uses the original left/right cues and speaker tones on the selected DualSense endpoint. The record command waits up to 45 seconds for rear-channel activity and saves up to eight seconds. Run it while the game is ready and the built-in cues are idle. Import the converted WAV in Mobile and start playback. FFmpeg is only needed for this offline preview.

## Automatic updates

Mobile checks the GitHub Releases feed for `Xuhk12426/HapticBridge` at startup and at least every six hours while resumed. [UpdateSettings.java](src/dev/hapticbridge/mobile/UpdateSettings.java) persists the channel, last check and last result; the default channel follows the installed version's prerelease suffix. The stable channel ignores prereleases and compares core versions only; the prerelease channel compares full semver, with prerelease tails ranked below the same core release. A newer release prompts once per tag; dismissing records the tag.

Download runs on a worker thread with progress and cancel, resumes partial files, retries three times and requires the release's SHA-256 digest before install. Install uses a PackageInstaller session on API 29 with unknown-sources consent and reports the installer's final status. Signature mismatches between release and local debug builds fail with an explicit message, and the offer warns that updating replaces an Artemis-integrated build. [Automatic updates](../docs/AUTO_UPDATE.md) · [UpdateTests.java](tests/UpdateTests.java) runs in the build script.
