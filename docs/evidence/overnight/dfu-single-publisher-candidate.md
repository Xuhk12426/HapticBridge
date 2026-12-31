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
