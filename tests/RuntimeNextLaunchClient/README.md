# Experimental dormant Windows Mono client and long-session shared sources

Source-only next revision. Existing pinned/previously qualified prebuilt
observer packages are intentionally unchanged. The default Mono observer
still uses only its explicitly supplied `HB_GENERIC_EVENT_FEED`; the
external-launch path requires a separately built
`HB_EXPERIMENTAL_NEXT_LAUNCH` observer, with no approved package or native
qualification claim yet.

## Client contract

`RuntimeNextLaunchClient.Start()` starts one bounded background connection
attempt on native Windows x64; other platforms return dormant/revoked.
`TryGetGrant(out RuntimeNextLaunchGrant)` and `Pending` / `IsAlive` are
nonblocking state reads. The immutable grant exposes the exact fixed
`FeedPath`, token, session nonce (null for ObserveOnly), policy, process ID
and process creation FILETIME. `Dispose()` immediately revokes state and
queues independent control-pipe closure; it never joins the game thread.

- Exact local named pipe and local Windows server PID; the current and
  server process TOKEN_USER SID buffers are compared with bounded native
  token reads. The request contains only protocol version and random
  request nonce. The actual kernel current-process PID / creation time must
  match the reply. This is same-user coordination, not protection against
  a hostile same-user fake server or a compromised game.
- Four-byte little endian bounded frame, strict ASCII subset of the host's
  actual seven fields, no extra/duplicate/nested fields, escapes or exotic
  numeric formats. Only ObserveOnly (null session nonce) or PartialIsolated
  (valid nonce) accepted. No path or other action from host accepted.
- The fixed generated local-data parent chain must already exist on a
  fixed local drive, with no traversal or links/reparse points; the feed
  leaf must not exist. The experimental writer factory additionally checks
  the granted path immediately before CreateNew and the actual opened
  Windows file handle immediately before starting the writer. This is not
  a hostile-filesystem sandbox; game-local files must not be concurrently
  manipulated by an untrusted same-user process.
- Control stays open; EOF, any subsequent byte, handshake timeout, exception
  or disposal revokes it. The host's lifetime reader stops independently.
  Unity capture starts only from LateUpdate after a valid still-live grant
  and completed background writer creation. The hook and scanning path
  check authorization; a native call already in progress cannot be
  interrupted. Harmony install/unpatch uses the Unity thread, but disk and
  writer disposal are background work. No unqualified controller output.
- No automatic reconnect, profile activation, game launch, local model
  invocation, or permanent authorization. Native Windows transport,
  process/SID/file-handle verification and actual game startup/exit/host
  cancellation require independently reproduced local qualification.

## Shared source correction

The previous static set retained historical source IDs forever, and at
4,096 entries even another one-shot on an already marked source caused
global coverage loss. The new main-thread tracker retains at most 4,096
**live managed source wrappers** with public Unity fake-null/native
equality, pruning actual destroyed objects once a second and at capacity.
A repeated existing source at exact capacity is allowed; a real excess
of concurrently live shared sources fails closed. No reconstructing mixed
one-shot audio.

An independent assumption review found that a GC-cleared weak reference
cannot distinguish a still-live native object with a recreated managed
wrapper from an actual destroyed/reused native ID using public Unity APIs.
A bounded managed-wrapper reference is used instead: native explicit
Destroy still occurs and fake-null provides authoritative evidence. Active
and inactive live shared sources stay conservatively excluded from
mixed-source capture; destroyed/reused IDs are discarded. This is not a
claim of verified behavior under all Unity scene lifetime patterns.

## Reproduce

```sh
dotnet run --project tests/RuntimeNextLaunchClient
dotnet run --project tests/SharedSourceTracker
mkdir -p /tmp/hb-legacy-next-launch-health
dotnet run --project tests/LegacyEffects -- health /tmp/hb-legacy-next-launch-health
```

The client controlled-stream cases use the production host
`RuntimeNextLaunchProtocol.ReadRequest/WriteGrant` and real client source.
The strict decoder, fragmented replies, nonce/PID/FILETIME, policy, size,
path/link, malformed/unknown/duplicate fields, writer gate (no bytes before
opened-handle authorization), timeout, EOF/unexpected post-grant data,
immediate Dispose, non-Windows dormant cases all passed. The environment
denied local portable NamedPipeServerStream socket creation
(`SocketException: Permission denied`), so a real named-pipe end-to-end
test was not qualified. No attempt to bypass environment restrictions.

The pure C# 7.3 tracker fixture passed 5,000 historical sources, destroyed
ID reuse, same native identity, inactive-live retention, conflicting
live identity fail-closed, repeated exact-capacity capture, actual live
overflow rejection and destroyed-entry capacity recovery. Existing
legacy measured-first ownership, health/idle/stale and actual Daggerfall
metadata fixtures passed unchanged.

The final observer compiled against actual authorized Unity Mono
2019.4.40f1 and 2022.3.5f1 + BepInEx references with C# 7.3, both default
and explicit `-define:HB_EXPERIMENTAL_NEXT_LAUNCH`. Include
`MonoObserver.cs`, `SharedSourceTracker.cs`, `RuntimeNextLaunchClient.cs`,
`LegacyEffectFeed.cs`, `UnityAudioFeed.cs`, and `UnityClipFeed.cs` in the
private compiler invocation. The default setup helper includes these
source files but does **not** enable the experimental define. No game
was launched for this source revision and no package was distributed,
published or repinned.
