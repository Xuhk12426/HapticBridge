# Matched streaming review

The [recording and simulator](service_replay.py) evaluate the trained 512/128
subband cascade with fixed 240-sample stereo arrivals at 48 kHz. The CPU graph
trace freezes only the model hop. Python still drives analysis, synthesis,
buffer management and queue handling. TorchScript tracing fixes the input
shape and is not a deployment benchmark for other windows or batch sizes.

## Method

Two 240-tick epochs of the same controlled broadband burst fixture run through
separate eager and traced streams. Both start fresh each epoch. Execution order
alternates every tick and reverses across epochs. The timer covers each push,
pending FX reassembly and cloning complete blocks. The maximum difference
across all emitted stem samples was exactly zero in both recordings. The
worker data contain no PCM, classifier labels or private weights.

Per-input elapsed times rounded up to whole microseconds drive two identical
consumer schedules for each arm. One polls on time. One wakes 20 ms late at
ticks 40, 120 and 200 in each epoch, then catches up. Replies completed exactly
at the poll count as available. New inputs arrive after the poll. The modeled
FIFO limits are three waiting inputs plus one in flight and three replies.
The worker resets at the first accepted input after a missing block or handoff.
Stale replies cannot fill a later slot. The consumer drops remaining tails
at handoff and end. The simulator counts missed predictions separately from
late consumer ticks. SHA-256 binds the binary fallback sequence in each case.

Service duration stays attached to the original input after simulated resets.
Real reset costs, cache effects and changed hop count after drops may differ.
No OS scheduling, renderer processing, hardware latency or live ownership
guarantee follows from this counterfactual. In the synchronous digital pipe
test the renderer can also delay polling. A later poll can rescue an otherwise
late neural result while still delivering a late digital block. Report both
fallback counts and scheduled first-sample to renderer reply timing.

## Results

Each pair shows eager then traced fallback counts. The 15 ms case emits 474
blocks, the 20 ms case emits 472.

| Service recording | Median ms | 15 ms on time | 15 ms stalled | 20 ms on time | 20 ms stalled |
|---|---:|---:|---:|---:|---:|
| [Concurrent jobs](SERVICE_REPLAY.json) | 10.151 / 7.769 | 474 / 474 | 474 / 474 | 472 / 467 | 472 / 467 |
| [Repeat](SERVICE_REPEAT.json) | 2.665 / 1.896 | 163 / 130 | 190 / 153 | 81 / 45 | 119 / 82 |

The repeat started without another Python or dotnet job visible. Resource
isolation was not enforced. Tracing lowered median service time, yet the
traced repeat had a 73.118 ms maximum against 13.303 ms eager. At 20 ms
without injected stalls the repeat still dropped 15 eager and 11 traced
inputs. Neither arm supports a readiness claim. Even with zero service time,
15 ms loses 29 of 237 predictions per epoch from hop alignment alone.

## Reproduction

From this directory with CPU PyTorch on PYTHONPATH, the existing private
checkpoint and report are needed only for new measurements.

```bash
python -m unittest test_service_replay test_subband
python service_replay.py --verify SERVICE_REPLAY.json
python service_replay.py --verify SERVICE_REPEAT.json
OMP_NUM_THREADS=1 python service_replay.py --record /tmp/matched > /tmp/new-services.json
```

The verification commands require only Python's standard library. They replay
saved service observations deterministically. Fresh timing observations vary.

### Explicit POC4 replay selection

The historical timing observations above used the legacy width-16 subband
cascade. They do not qualify the POC4 width-48 ordered-frequency baseline or
width-40 multiscale head. The current replays accept those variants explicitly,
loading the completed `current.pt` and matching `run.json` from a privately
verified handoff. The expected SHA-256 must come from the handoff receipt,
not from an unchecked local file; source/config/parameter consistency is
checked before tracing. Example commands (use exact verified paths and hashes):

```bash
OMP_NUM_THREADS=1 python -m unittest test_traced_hop test_service_replay test_subband
OMP_NUM_THREADS=1 python service_replay.py --record /private/poc4/baseline --variant poc4-baseline --checkpoint-sha256 "$BASELINE_CURRENT_PT_SHA256"
OMP_NUM_THREADS=1 python paced_replay.py /private/poc4/multiscale --variant poc4-multiscale --checkpoint-sha256 "$MULTISCALE_CURRENT_PT_SHA256" --delay 4 --traced
```

The graph unit test uses seeded numerical input and untrained weights for
streaming mechanics only; it is not separation-quality or renderer evidence.
