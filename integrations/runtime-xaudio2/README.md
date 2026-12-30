# XAudio2 runtime acquisition: portable queue correlation, not a stock-game adapter

**Status:** source-level infrastructure only. No automatic existing-game runtime acquisition or Windows gameplay/hardware qualification is established by this directory.

The existing developer-owned `authorized-native/XAudio2.hpp` reads one explicitly supplied, pinned source buffer and uses the documented `IXAudio2SourceVoice::GetState`. It needs a confirmed buffer start. `SourceVoiceCursor.hpp` adds an independent worker-side correlation helper for successive submitted buffers; the caller must own or have permission and lifetime guarantees for decoded PCM and must source the actual stream boundary, running state and queue notifications. No memory hooks, DLL proxy, process injection or audio modifications are provided.

* Track up to 16 distinct, nonzero per-submission context tokens and finite loop durations; infinite loops are accepted only as the last submission.
* Fail closed on duplicate/out-of-order events, ambiguous offset and counter reset, overflow, initial unknown state, and unsupported PCM. EOS invalidates the stream; use a confirmed new boundary to resume. ExitLoop/FlushSourceBuffers, errors and explicit seeks require invalidation and recovery through the host.
* Read a bounded source window only when the currently observed context and playback counter agree. This does not synchronize multiple voices on a common engine clock and is not a post-DSP per-effect measurement.
* Do not retain borrowed pointers beyond the native buffer's lifetime. In particular, an OnBufferEnd notification alone cannot pin PCM until a worker has processed it. A real adapter must use host-managed ownership or bounded copies and serialized worker events, making callback loss observable. This helper is not safe to call from multiple threads or the engine callback; it does not itself acquire source data.

Official references:

- [XAUDIO2_BUFFER](https://learn.microsoft.com/en-us/windows/win32/api/xaudio2/ns-xaudio2-xaudio2_buffer): play/loop regions, context, PCM ownership.
- [XAUDIO2_VOICE_STATE](https://learn.microsoft.com/en-us/windows/win32/api/xaudio2/ns-xaudio2-xaudio2_voice_state): stopped voice may report its next context, counter resets at end-of-stream, multiple-voice position correlation requires engine callback.
- [Source voice callbacks](https://learn.microsoft.com/en-us/windows/desktop/xaudio2/how-to--use-source-voice-callbacks): callbacks are supplied at voice creation.
- [OnBufferEnd](https://learn.microsoft.com/en-us/windows/win32/api/xaudio2/nf-xaudio2-ixaudio2voicecallback-onbufferend): the native owner may release buffer memory after callback.
- [SubmitSourceBuffer](https://learn.microsoft.com/en-us/windows/win32/api/xaudio2/nf-xaudio2-ixaudio2sourcevoice-submitsourcebuffer): buffer/loop semantics and format-dependent restrictions.

## Native qualification checklist

1. On Windows, use a legally available offline, mod-permitted existing game that actually exposes individual native voices via a supported host extension. Record exact version, executable architecture and runtime ABI (2.7 legacy GetState signature, 2.8 Windows 8, 2.9 Windows 10+/redistributable should be separate targets). Do not equate imported DLL filename with voice access. If no permitted interface exposes voice pointers and PCM, report unavailable and use deterministic fallback.
2. Confirm the extension observes actual successful source creation, submission, processing, stop/restart, callback, flush, exit-loop and teardown; context reuse must be disambiguated by submission identity. Native memory lifetime must be guaranteed by the owner, never assumed by the worker.
3. Compare live source buffer cursors with authorized known audible effects. Verify overlapping and looping sounds independently; verify temporarily stopped sources and EOS produce no stale haptics. Record actual sample format, volume/pitch, channel matrices and available listener/position evidence; unknown positional data remains unknown. Encoded/XMA/ADPCM and multichannel data are not treated as stereo PCM.
4. Route undisclosed source identities through the production observation/renderer workflow with independently validated offline profiling. Compare private controller signal and unchanged listening mix with integration disabled, enabled, crashed and removed. Repeat with a held-out existing game on the exact same adapter; qualify physical controller response separately.
5. An API fixture or MinGW header build is not native Windows or existing-game qualification.

Portable regression:
```sh
g++ -std=c++17 -Wall -Wextra -Werror -O2 -pthread tests/NativeEventFeed/xaudio-voice-correlation.cpp -o /tmp/xaudio-voice-correlation
/tmp/xaudio-voice-correlation
```
