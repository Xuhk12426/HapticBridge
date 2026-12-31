# Isolated Unity single-publisher candidate

The original stock observation lost 96 records solely to GateUnavailable
(Start 66, Update 30), with main high-water 4, not capacity. This candidate
implements the prior bounded [proposal](dfu-producer-gate-correction-proposal.md)
without changing the default shared exporter. A separately built
`HB_EXPERIMENTAL_SINGLE_PUBLISHER` MonoObserver passes the verified Awake
thread ID (including when the next-launch feed is constructed by a worker).
No shipped package pin, new game run, inference or semantic result is claimed.

The tagged FIFO has 192 physical slots and retains existing logical admission:
ordinary 96 main, terminals 128 main, plus 64 overflow terminal requests.
The writer still takes up to 16 records. No producer waits for the writer,
filesystem or former monitor; Interlocked publication order and a single FIFO
avoid independent queue ordering races. Atomic admission and close-request
state excludes newly arriving producers, allows a previously admitted writer
signal to settle, and only disposes the notification after producer settlement.
The existing writer-age/orphan behavior and Stop exemption are unchanged.
A wrong-thread call returns/refuses before mutation of Voice state or health.
On actual writer failure, unattempted private-batch/queued records are counted
as WriterAbandoned; attempted/partial flush remains uncertain. Disposer retains
bounded 1 s join. DropDiagnosticsFinal means the writer has settled; legacy
callers must still quiesce to obtain final concurrent caller counters.

## Portable verification

Exact .NET SDK 10.0.405, C# 7.3, Release build: 0 warnings, 0 errors.
Commands (use writable CLI home):

```sh
dotnet build tests/LegacyEffects -c Release -m:1
dotnet tests/LegacyEffects/bin/Release/net10.0/LegacyEffects.dll single-publisher NEW_EMPTY_DIR
dotnet tests/LegacyEffects/bin/Release/net10.0/LegacyEffects.dll drop-diagnostics NEW_EMPTY_DIR
dotnet tests/LegacyEffects/bin/Release/net10.0/LegacyEffects.dll health NEW_EMPTY_DIR
```

Scoped results: exact 192 tagged ring slots and FIFO, correct rejection at
96 ordinary/64 overflow, forced close before publication then exact final
drain, 20,000 concurrent wraps without reordered/lost accepted items, real
legacy monitor held on another thread while opt-in publisher accepts, wire
lifecycle Start/Stop/Start/Stop with wrong-thread Update/Stop rejected and
no output after dispose. Existing legacy reasons and health suite passed.
These are controlled tests, not exact Mono runtime compilation or live stock
qualification. Actual producer overhead, matched game loss and output,
fault-injection and stale acceptance controls remain open; no deployment.

### Focused writer follow-up

The SPSC writer is also exercised with explicitly seeded stale Start, fresh
measured Update and Stop records (same instance/voice); output was recovered
Start then Stop, original stale Start rejected and exactly one recovered start.
A second fixture waits for the actual flushed epoch then closes its private file
handle. It seeds a controlled batch larger than the writer's private 16-record
batch while holding a synthetic admission open, forcing actual writer IO failure.
The writer cannot declare settled or close its signal before that admission
releases; at least 16 known never-attempted records are counted as
WriterAbandoned, total agrees with reason matrix and subsequent public
publication fails. This is adversarial test-only ring seeding, not purported
game behavior. Build again 0 warnings/errors and focused command passed
four consecutive actual runs. Real game/Mono compilation, performance
and independent qualification remain outstanding.

## Matched pilot diagnostics correction (pre-qualification)

The prior controlled SPSC fixture proved wrong-thread Update/Stop refusals
only indirectly by the wire output. These calls were rejected before `Add`,
so `Dropped == 0` could conceal unsupported producer-thread usage. The
fixed implementation checks public Update/UpdatePositioned/Stop/Pulse and
RuntimeHealth at their entry (before reading mutable Voice state, allocating
an instance, geometry, spectrum or timing validation). A positioned update
counts once even if its arguments are invalid. Wrong-thread API invocations
now increment a separate four-kind fixed atomic long counter. Such a call
may have been a no-op or invalid on the legal thread and has no actual
record phase yet; it must not be called a lost Start or added to the existing
record drop matrix. Unity also records the actual off-game-thread Harmony
one-shot callback refusal separately (`wrongThreadShotCallbacks`), since the
observer's existing unsafe-coverage guard prevents these reaching the
transport API. These checks do not permit or retry wrong-thread work.

Both transports now report fixed per-kind Add `Attempted.*`,
`Accepted.*`, and `AdmissionUnavailable.*` counters, plus their totals
`attemptedRecords`, `acceptedRecords`, `unavailableAdmissions`. Attempted
means an actual queue-record Add invocation; accepted means queue admission,
not proven write. `AdmissionUnavailable` covers closed/failed/rejected
admission fence, which existing phase loss diagnostics do not count. Existing
record Drop reasons, including after-admission WriterAge, WriterOrphan and
WriterAbandoned, retain their prior semantics. `attemptedRecords -
acceptedRecords` is not the general Drop total. The separate
`wrongPublisherCalls` / `WrongPublisherThread.*` counter covers only
rejected API invocations before a record exists and is not a denominator
for transport losses. `DropDiagnosticsFinal` describes writer settlement;
final producer/callback counter interpretation also requires all callers
to be quiescent. No extra buffers, waits, retries, locks or per-call logging
were introduced. Normal nonexperimental code remains on the legacy queue;
no shipping package/catalog pin is changed.

### Private paired stock-game plan (not yet executed)

Use the exact same authorized stock Daggerfall Unity 1.1.1 CVE-fixed Linux
x64 build, path-local private saves and BepInEx 5.4.23.6, verified immutable
stock assets and reversible independent copies. Build two private adapters
from the same source and compiler inputs using:

```sh
python integrations/authorized-unity/runtime-mono/build-single-publisher-candidate.py \
  /private/authorized-stock/DaggerfallUnity.x86_64 /private/paired-candidates \
  --compiler /private/roslyn-csc --authorized-offline-copy
```

The emitted receipt pins both DLL digests and exact source/reference hashes.
The two builds differ only by `HB_EXPERIMENTAL_SINGLE_PUBLISHER` for the
experimental transport. Do not install either into a production package.
Each launch uses a fresh private ordinary JSONL path, no raw capture grant,
no model worker, and the same saved-game restore and private isolated display
and sound sink. On separate sequential runs, select Load Saved Game, choose
the same previously existing save, and use identical predeclared normal
movement inputs (5.5 s wait for load, screenshot, 1 s wait, backward 0.7 s,
left 0.6 s, jump/use 0.3 s, 0.5 s wait, right 0.6 s, jump/use 0.3 s,
screenshot, 0.5 s wait, forward/backward 0.7 s each, screenshot). Observe
actual HUD and stop further movement if the game returns to a menu; use
normal visible Exit. Record actual elapsed action timestamps and any
workload divergence. Do not simulate an exact deterministic gameplay replay
or claim two unequal workloads are identical. Compare actual per-kind queue
admission fractions, writer losses/recovered starts, wrong-thread API and
callback counters, queue/terminal high-water, decoded positive and complete
lifecycles, stable-ID/instance coverage and immutable pre/post game/adapter
hashes. The earlier pilot's 162 lost requests are a diagnosis, not matched
new baseline data or an acceptance target. A zero admission-loss count does
not establish complete acquisition, producer overhead, physical rendering or
runtime coverage. Keep production activation explicitly deferred.

### Actual diagnostic controlled verification and candidate pins

The .NET SDK 10.0.405 targeted build succeeded with 0 warnings/errors.
Actual `single-publisher`, `drop-diagnostics`, and three consecutive `health`
commands passed (exit 0) after the test correction below. The controlled
SPSC test verifies seven wrong API calls (three measurement, two Stop, one
Pulse, one RuntimeHealth), no wrong-thread instance allocation, only four
legitimate admitted Start/Stop records, and a separate post-dispose Add
attempt rejected as unavailable without altering the record drop matrix.
The exact wire lifecycle remains unchanged. The controlled legacy gate
fixture reports one attempted/zero admitted and one GateUnavailable drop;
capacity reports 98 attempted/97 admitted; the writer-age/orphan fixture
reports three attempted/three admitted and three later writer drops; the
terminal mailbox reports 130 attempted/129 admitted, 65 terminal attempts,
64 admitted. These independently illustrate why admission and writer loss
populations must not be combined.

The first ancillary health run failed at an unguarded expected legacy
measurement admission, and one of three repeat runs returned the separate
unguarded zero-measurement rejection (code 10). Three fresh builds of the
prior exact source's health invocation completed successfully; the
observed failure is not demonstrated to predate the diagnostics. However,
source inspection shows the fixture required successful immediate Add
against a deliberately nonblocking contended gate; that is not the actual
legacy transport contract. Only the fixture sections whose purpose is
measurement-first ownership/metadata semantics now use the existing
fixture-owned monitor around the required admissions. Existing intentional
contention, age, expiry, mailbox and capacity tests remain intact, and no
production retry, threshold, delay or gate behavior was changed. The three
consecutive corrected health runs then passed. The additional producer
atomics may alter scheduling; actual overhead and comparative losses must
still be measured during stock gameplay rather than inferred from tests.

Independent source-only review confirmed the counters' distinct semantics,
pre-mutation wrong-thread refusal and existing writer settlement fence.
`CaptureAuthorized` before the Harmony thread guard uses only route flags or
the next-launch client's volatile state; no Unity object API is called.
The paired compiler script ran successfully against exact stock Unity
2019.4.40f1 and BepInEx 5.4.23.6 references, Roslyn 5.9.0-1.26570.119,
no warnings/errors. Exact private candidates:

- Instrumented ordinary legacy FIFO DLL SHA256
  `3bc0f3ba678718445f48b3a4d53af293027fd339732416e1ab1317ea920c6ac0`.
- Experimental SPSC FIFO DLL SHA256
  `4fb6561c5f7fa968ac5794ea22737de570d0b36002edfe34583a8c253f706a6c`.

No actual gameplay pair, production package pin or provider activation has
occurred at this checkpoint; both candidates are private research binaries.

## Actual matched-input stock Daggerfall FIFO pair — narrow transport result

Both exact private candidate builds above were actually launched in separate
stock DFu v1.1.1 CVE-fixed Linux x64 copies with the same authorized
BepInEx 5.4.23.6 runtime, identical genuine pre-existing 12-file save manifest
(SHA256 `49b16158865ebe37b4251967c55d20086a2962ac65479eaf967e0ad15af973cc`),
identical game settings SHA256
`9d00ea9e37f357291e8eb8e60e898f3b03cc3335189be114f4f82a031c3bd9b5`,
private authenticated Xvfb and separate isolated local PulseAudio sinks.
All 2,298 inventoried pre-existing files were identical between the two
copies except the separately pinned candidate DLL, and all remained
unchanged after each launch. The original executable and original managed
assembly hashes separately passed. Neither launch used the raw PCM research
capture, a model, renderer profile, controller output or ownership nonce.
Each had distinct private ordinary observation JSONL feed and normal
`Exit` process code 0, settled/nonfailed writer. The original stock game
was not modified and no production runtime pin was changed.

The action-plan hash was identical:
`c06352034440b9e270ddd2da0472fb8d9bff9df5f62b24fea32e33b2b965d91c`.
Both loaded the same visible restored save, with the exact same private
load-menu screenshot digest, and performed all seven planned key holds,
with actual dungeon HUD screenshots, then death cinematic, planned Escape
and normal visible Exit. Load click to third HUD screenshot was 12.282 s
ordinary and 12.355 s SPSC; load to return Escape 31.550 vs 35.731 s;
load to Exit click 39.605 vs 44.934 s. Operator inspection/scene timings
and game event activity were different; this is a matched input plan, not an
identical simulation replay. No repeated attempts were made to obtain a
preferred result.

| Actual metric | Ordinary legacy | Candidate SPSC |
|---|---:|---:|
| Add attempts | 1,162 | 984 |
| Queue admissions | 1,149 (98.881%) | 984 (100% observed) |
| Start attempted/admitted | 389 / 383 | 338 / 338 |
| Update attempted/admitted | 593 / 586 | 509 / 509 |
| Stop attempted/admitted | 180 / 180 | 137 / 137 |
| Admission loss | 13 (6 Start, 7 Update, GateUnavailable only) | 0 observed |
| Unavailable admission | 0 | 0 |
| WriterAge/WriterOrphan/WriterAbandoned | 0 / 0 / 0 | 0 / 0 / 0 |
| Recovered starts | 0 | 0 |
| Wrong publisher API/one-shot callback | 0 / 0 | 0 / 0 |
| Queue / terminal high-water | 4 / 1 | 5 / 0 |
| Decoded ordinary events | 1,149 | 984 |
| Decoder rejections / gaps / orphans | 0 / 0 / 0 | 0 / 0 / 0 |
| Positive measurements | 860 | 793 |
| Positioned measurements | 251 | 338 |
| Observed stable source IDs | 169 | 121 |
| Observed instances / complete positive instances | 180 / 180 | 137 / 137 |
| Start refresh records | 203 | 201 |

All decoded events remained Unknown. There were 120 stable IDs in common,
49 ordinary-only and one SPSC-only. These differences plus the 178 fewer
candidate Add attempts prohibit causal claims about source coverage, user
visible missing effects, acquisition intensity or throughput. The ordinary
feed was 543,036 bytes (1,150 lines including epoch), SHA256
`b4756133850169a5f584ad22f7846e095064e4962eea282a4d50bbd4316b48ec`;
SPSC 494,831 bytes (985 lines including epoch), SHA256
`d5602900b19ac8bd3a5a4a82758cfe0845b4da93a65090440515d75395d006da`.
These exact successfully closed feeds were decoded independently using
shared Core `AuthorizedEventFeed.TryDecodePacket` from main integration
commit `ae4530dff981d22f549ae5f62d31f663a5b4ac2f` (Release build 0 warnings,
0 errors). Actual aggregate private verifier/decoder receipts' SHA256 are
`631d20cf033dcb6364424e8e70be23d2ebea2191f2397195500796835b08d335`
and `054889eff686139f093c9dddb7526f397a860b6e758689d7f17ffb97a95b8bea`.
The equivalent reproducible verification source and recorded action-plan
script are in `tests/UnityFifoPairEvidence`; raw feeds, saves, game material,
private screenshots and model data remain uncommitted.

**Independent reviewer cross-checked actual final receipt arithmetic,
packet hashes, complete lifecycles and overlap.** The opt-in FIFO eliminated
observed GateUnavailable losses in the single stock candidate run, compared
with a 1.119% admission loss in the ordinary arm. This is narrow actual
engine-producer queue qualification on this sampled workload, not proof of
universal zero loss, improved per-source coverage, timing/CPU overhead,
live renderer ingestion, provider output, semantic classification, physical
haptics or complete existing-game integration. The independent decoder
performed offline validation only. Continue holding production activation
and package/catalog pins until the remaining appropriate runtime,
concurrency/performance and end-to-end gates are independently established.
