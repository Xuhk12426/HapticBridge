# Wwise WAAPI metadata diagnostic (not an isolated-source adapter)

The official [Apache-2.0 WAAPI JavaScript client](https://github.com/audiokinetic/waapi-client) connects to the Wwise authoring application, not directly to a game runtime. This diagnostic only reads GetInfo, GetConnectionStatus, GetCursorTime and GetVoices using an already authorized, locally connected active profiler capture. It will not connect a game on its own, initiate capture, modify a project, alter soundbanks or claim per-voice PCM. An empty, absent, or inaccessible connection is not runtime support. The authoring application's version is not the game's runtime version.

Install the official pinned package in a private qualification working directory (do not bundle it with the game or application):

```sh
npm install --ignore-scripts --no-audit --no-fund waapi-client@2017.2.1
node waapi_probe.cjs --authorized-existing-local-capture 'Exact appName shown by Wwise'
```

Copy the probe to that working directory, or set NODE_PATH to its node_modules. A compatible actual Wwise authoring application and a communication-enabled game build must already be running and connected by the user via the loopback address. This intentionally rejects remote hosts, disconnected or unexpected games and non-advancing capture cursors. The operator must confirm that the selected session is the intended game and not a saved capture, and check observations independently. The diagnostic samples one profiler time (not a guaranteed live PCM timestamp or complete lifecycle). It accepts the documented voices array, returns a bounded subset, and drops identities which cannot be represented unambiguously by the JSON-number client. It cannot infer full-spectrum information, stable cross-build identity or semantic classification from a voice's name or GUID.

Retail builds with communication disabled cannot be assumed accessible; purchasing an SDK is not the same as exposing the interface. See [qualification details](../../docs/3.0.0_WWISE_RUNTIME_QUALIFICATION.md). `node test-waapi-probe.cjs` exercises strict fixtures; the actual pinned official client was separately invoked without a Wwise authoring server and returned "Session closed: unreachable" (exit 4). The actual connected-game WAAPI response, per-source acquisition, and gameplay remain unverified. Reusable metadata diagnostics are not an automatic haptics adapter.
