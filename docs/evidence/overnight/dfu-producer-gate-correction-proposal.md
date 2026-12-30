# Measured producer gate loss: next corrective experiment

Status: root cause verified in source and measured in stock-game replay.
Correction is **proposed, not implemented or qualified**. The active sealed
gameplay/profile qualification must continue using its exact pinned package;
do not change the package to improve its results retrospectively.

## Observed cause

The revised Daggerfall Unity runtime feed reported 96 producer drops, exactly
66 `GateUnavailable.Start` and 30 `GateUnavailable.Update`. Queue high-water
was 4, terminal mailbox high-water 1, 3,174 accepted records and 295 closed
instances, with no reader drops. No measured capacity, writer-age or orphan
loss explains these 96 records.

In `integrations/authorized-unity/LegacyEffectFeed.cs`, `Add` attempts
`Monitor.TryEnter(gate)` exactly once. `TakeBatch` holds the same monitor while
extracting/reversing terminal mail, merging queues and draining up to 16
records. It enters repeatedly as individual batches become available. A
producer may lose an otherwise valid measurement even with 124 empty slots:
writer mutex ownership, not capacity, is sufficient. Scheduler preemption
while holding the monitor makes even an O(1) critical section vulnerable.
Retries/spin would merely mask this and add work on the game update path.
Increasing queue capacity or extending freshness would not fix the cause.

## Narrow experiment: single publisher, independent bounded ring

The stock Mono observer is already a single game-thread publisher:
`ObserveShot` validates the current thread against `gameThread` before
observing, `LateUpdate` enumerates and updates voices, and on destruction the
same game lifecycle stops them. The experimental handoff background worker
constructs/transfers the feed; it is not an audio measurement publisher.
`Voice` instance, started/measured, last-start and feed ownership state are
not independently thread-safe, so do not imply arbitrarily concurrent
same-voice support. Other authorized exporters retain the old branch until
their caller concurrency is separately verified.

Prototype a separate explicit single-game-thread producer option for the
shared feed, initially selected only by the Mono runtime observer. Reject
wrong-thread publisher calls without blocking or acquiring audio data. Keep
the legacy default constructor behavior and terminal contention fixtures
intact. No mixer callback, new listening-audio processing or changed source
observations are introduced.

Use **one fixed 192-slot SPSC ring**, a single FIFO in producer order, tagged
with normal versus overflow-terminal admission. Logical limits stay unchanged:

* Main occupancy max 128; new ordinary Start/Update/health/pulse accepted
  only while main occupancy is below 96.
* A Stop may occupy main capacity up to 128; when main capacity is full, the
  existing terminal overflow budget remains 64 actual terminal requests.
* Track independent main and terminal counts/high-water values; no ordinary
  record consumes terminal overflow. The off-ring writer batch remains 16.
* Producer fills slot then publishes its write index with release semantics
  using old-profile-compatible Interlocked operations. Reader observes the
  published write index with acquire semantics, takes exactly one slot in
  order, clears it, adjusts its occupancy and advances read index. Check
  actual ring occupancy before reuse independently of logical counters.
* Use the existing event notification/writer-only wait behavior; a producer
  may signal an AutoResetEvent but must not wait for the writer or filesystem.
  Writer waits at most its existing 10 ms idle timeout when no data is queued,
  and drains available batches immediately.
* Maintain a publication/closing fence: atomically mark a producer admission
  in progress before checking close; close excludes new admissions, and writer
  exits only after all admitted publications have settled and the queue is
  empty. Do not dispose notification while producer may still signal it.
  Preserve bounded existing shutdown and fail-closed health behavior.
* Preserve original stamp/TTL/Stop exception, 80 ms explicit Start refresh,
  100 ms writer freshness, heartbeat semantics, sequence numbers, measured
  Update recovery, wire schema and renderer acceptance. No invented events,
  increased gain, stale lease or altered physical timing.

Why not two independent FIFOs? Even SPSC, a consumer might see ordinary FIFO
empty, producer publish ordinary A followed by overflow Stop B, then consumer
see B and emit it before A. A single tagged FIFO eliminates this snapshot race.
The original generic mailbox also assigns Order before publication; arbitrary
MPSC cannot guarantee sorted publication with independent queues. Do not
replace this with an approximate concurrent priority merge. In particular,
an older Stop must precede a new Start for a restarted voice, and no producer
must publish a record after the writer has declared it settled.

## Acceptance before new stock package

1. Keep existing legacy producer diagnostics tests, ownership/transport tests,
   and actual renderer wire tests. Build source against the exact Unity refs
   and supported C# 7.3/legacy runtime API (no dependency on newer concurrent
   collection or Volatile types).
2. Controlled writer-stall fixture: 96 ordinary admissions accepted, 97th
   rejected for capacity, 32 additional Stops fit main capacity, 64 additional
   actual Stops fit overflow, next overflow drops for exact reason. Assert
   normal/terminal high-water values, bounded total occupancy and no blocking
   game thread. Keep fixture physically separate from real-time timing tests.
3. Controlled writer-owned old-monitor comparison: when queue has free space,
   old route ordinary publication drops on the monitor, new independent mode
   accepts. Pausing the new consumer must not block producer, and releasing it
   must drain in FIFO without duplicate/lost accepted fresh records.
4. Force interleaving at index publication, consumer's slot release, close,
   and event notification. Exercise ring wraparound over thousands of records,
   simultaneous Stop and restart, producer vs shutdown, wrong-thread
   publication, queue-full-to-free transitions and rejected updates. Writer
   must not observe an uninitialized slot, duplicate records, reverse Stop /
   Start for the same voice, publish orphan Stop, accept publication after
   close, or deadlock. Use monotonic test barriers, not assumptions about
   scheduler timing. Count exactly every publication/drop.
5. Keep existing deterministic writer-age and orphan-recovery fixtures:
   stale Start must not give ownership or orphan Stop; a genuinely fresh
   positive measurement may re-establish Start at its original timestamp.
   Valid idle health requires earlier measured source; wrong/expired nonce,
   stale health and shutdown still revoke ownership without old vibration.
6. Measure bounded game-thread submission median/P95/P99/worst-case and writer
   delay at realistic low occupancy and genuine bursts. Verify no significant
   CPU or allocation regression, no waits in producer, and no altered fallback
   or renderer timing. Compare paired identical scripted controls first;
   then independently repeat the same actual stock gameplay on a newly pinned
   candidate. Preserve original stock executable and game assembly hashes.
7. New package only after implementation, adversarial audit and independent
   qualification. Compare reason-specific drops, missing unique instances,
   actual count of strictly measured/lifecycled physical effects, receiver
   drop/recovery and retained digital haptic output. Do not claim physical
   actuator fidelity or semantic qualification from improved queue delivery.
