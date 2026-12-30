# Wwise WAAPI metadata diagnostic (not an isolated-source adapter)

The official [Apache-2.0 WAAPI JavaScript client](https://github.com/audiokinetic/waapi-client) connects to the Wwise authoring application. This diagnostic only calls GetInfo and GetVoices using an already authorized locally connected active profiler capture. It will not connect a game on its own, initiate capture, modify a project, alter soundbanks or claim per-voice PCM. An empty, absent, or inaccessible connection is not runtime support. The authoring application's version is not the game's runtime version.

Install the official waapi-client package in a private qualification working directory using its documented installation instructions. Verify client package version and license. Copy this source there and run:

```sh
node waapi_probe.cjs --authorized-existing-local-capture
```

A compatible actual Wwise authoring application and a communication-enabled game build must already be running and connected by the user. We do not have that environment here. Retail builds with communication disabled cannot be assumed accessible; purchasing an SDK is not the same as exposing the interface. The probe only reports bounded metadata and never emits haptics. Independent fixture `node test-waapi-probe.cjs` checks read-only calls, truncation, malformed/failed responses, and no false qualified statuses. Real connection and isolated source acquisition remain unverified. Use the matching documented SoundEngine interfaces or permitted plugin access for actual PCM; the profiler voice list and soundbank parsing alone cannot establish real-time haptic support.
