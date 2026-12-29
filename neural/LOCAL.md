# Local execution and fault isolation

Use the repository's laptop handoff and SPEC.md for scope. The commands below assume a dedicated, clean, reviewed Windows x64 checkout. Keep the checkout available at its original path after launch. Never run an unreviewed PowerShell script. The commit parameter checks identity. It cannot authenticate an independent review.

## Start and control

Run in Windows PowerShell 5.1 as the ordinary interactive account that owns Steam and will sign in after a restart. Git, curl, Windows Task Scheduler, a usable NVIDIA driver with nvidia-smi, AC and the RTX 2080 are prerequisites. The script respects local execution policy. A rejected task registration or a failed live scheduler probe is a blocker.

```powershell
# $ReviewedCommit must be the full SHA approved by the independent reviewer.
.\neural\local.ps1 setup -ReviewedCommit $ReviewedCommit
.\neural\local.ps1 status
.\neural\local.ps1 pause
.\neural\local.ps1 resume
.\neural\local.ps1 inspect
.\neural\local.ps1 stop
```

Use these separately. Setup starts the scheduled operation. Pause keeps the monitor running. Stop ends supervision after a safe exit. Resume also restarts a stopped supervisor. Neither restarts a failed or completed training run. Read state.json and the current stage log before intervening. A successful scheduling command only proves that a monitor update arrived. Status can immediately report a pause, e.g. when AC is disconnected.

Setup creates D:\HapticBridge-Training with a marker. It refuses existing unmarked directories. For eligible local assets, follow DATA.md to place rights.json in the managed root **before preparation ingests the corpus**. To pre-stage those grants, create a new, empty directory at that exact location and write HB-managed-workspace-v1 as one ASCII line in managed.hb, then add rights.json. Do not mark a pre-existing personal directory. Omitted grants leave the Steam inventory available but do not authorize training. Keep the whole root private and outside Git. The public sources alone do not establish production coverage. Preflight refuses missing train, validation or test classes. After resolving missing.json or another intake failure, setup can rerun before corpus lock. Never remove a lock or holdout.used to requalify a model.

Setup pins CPython 3.12.10 (NuGet), PyTorch 2.7.1 CUDA 12.6, the .NET 10.0.405 SDK, vgmstream r2168 and Temurin 17.0.21.1+2. It redirects TEMP, TMP, NuGet, CUDA and ML caches, disables pip caching and records installed.txt. The software archive hashes come from upstream release metadata or direct package downloads. Direct Python packages are pinned, transitive packages are recorded after installation. The Windows environment was not installed in Linux. Neither visual C++ runtime availability nor native wheel loading is inferred from package metadata. Installation checks imports, builds NeuralLab and verifies a scheduled observer before starting the supervisor. No signing, release or game-launch steps run here.

## What is supervised

* HapticBridge-Neural-Campaign starts immediately and at user logon. It uses an exclusive OS file lock, a persisted stage index, a single child stage and a Windows job object. No Codex process is required. An ordinary reboot resumes after the account next logs in. A logged-off user does not get a background service.
* Stage 0 runs data.py prepare --production --steam. Stage 1 benchmarks a GRU with real mixtures from train, exports the fixed 40-frame deployment ABI through the actual quantizers, tests FP32 CPU P99, checks coverage and freezes the manifest hash. Stage 2 invokes train.py --production. The trainer owns evaluation, recovery generations and candidate disposition. A finished stage means process exit zero. Inspect candidate.json and all qualification evidence separately.
* HapticBridge-Neural-Inspection runs every three hours. Setup verifies the repetition interval and a newly written report. It uses Python independently of the trainer. It checks recent state, age of progress, load time, class validation errors versus the previous inspection, stage ETA, remaining budget, sensor limits and checkpoint sidecars. A transient hash mismatch during rotation needs rechecking. The ETA estimates the current training stage only. When codex.exe is on PATH during stage 2, the task also requests an ephemeral, read-only review of numerical telemetry. It sends no raw manifest, logs or audio. CLI credentials, quotas and actual AI review must be checked separately via the resulting text. No direct Dot scheduler has been verified. Failure of this optional review cannot change training parameters or stop the supervisor.
* Inspect state.json, monitor.json, heartbeat.json and inspections/latest.json. GPU percent, temperature, dedicated bytes, free drive bytes, CPU and process RSS are sampled. Installed driver, flushed disk write throughput, aggregate pinned host-to-device transfer, CPU P50/P99, mixed precision failures and trial data are in trials.json and preflight-ort.json. The link measurement includes active CUDA transfer overhead. It cannot isolate Thunderbolt latency from host or driver overhead. Compare sustained behavior with inspection records. A short probe cannot establish thermal equilibrium.

## Decision rules and recovery

| Risk | Detection, action and evidence |
| --- | --- |
| RAM and CPU | A 12 GB job commit ceiling, 75% hard CPU rate, below-normal priority and one BLAS thread per process. Pause on over 11.5 GB summed worker RSS or under 4 GB available. Shared memory can be counted twice. A refused job assignment stops startup. |
| GPU and power | Pin the single NVIDIA RTX 2080 UUID, verify Turing 7.5, cap PyTorch allocation at 6 GB, pause when total device usage reaches 7 GB, temperature reaches 80°C, AC is unknown or disconnected, or telemetry fails. Resume below 75°C after a thermal pause. No iGPU or NPU work. |
| Storage | Decimal 175 GB working ceiling and 25 GB free. Bootstrap reserves 25 GB of installation headroom. Training reserves a further 1 GB of recovery margin before a pause. The sequential writer checks projected capacity before managed downloads and large writes. The monitor rescans at one-minute intervals and checks volume free space each sample. Disk checks cannot impose a filesystem quota against external writers or predict metadata overhead on arbitrary filesystems. Use ordinary NTFS with 4 KiB clusters and no links or junctions. |
| Stability | Compare FP16 and FP32 across batch 4/16/32, workers 0/2 and prefetch 0/1/2. Select highest observed stable sequences per second under the 5.8 GB reserved-memory trial gate. Accumulate to 32 sequences. Fixed 40-frame ABI, no persistent feature cache, default supported cuDNN kernels. This is a small bounded grid with correlated choices, not exhaustive kernel tuning. Sequence length is constrained by ABI 1. |
| Freeze or worker exit | Poll roughly every four seconds while running. Pause, stop or stale lease signals the worker. Give it 90 seconds to exit before killing descendants. If checkpointing is impossible, recovery starts from the last verified generation. Deadlines are 24 hours for one intake attempt, 30 minutes for preflight, 20 minutes without training progress. Exit 2 is permanent. Other errors permit three retries per stage. Over six worker pauses in half an hour trips a failure. Preserve logs and supervisor-error.json. |
| Budget | An independent wall-time watchdog charges the whole training stage, including validation and export, against 48 hours. Its persistent counter can lose a polling interval on abrupt termination. The trainer has additional per-stage limits. A failure during locked evaluation must be investigated before any fresh qualification. |

Limits are sampled except for job restrictions and the PyTorch allocator cap. CPU/memory job limits cover the supervisor and descendants. Dependency bootstrap and the separate inspection task run outside that job. OS and CLI account state may still touch the system drive. Logs rotate across restarts above 50 MB. A sustained log flood, hardware disappearance between polls or the loss of write access can prevent a fresh recovery point.

## Verification record

* Run `python neural/local_test.py -v` with the training dependencies. Nine Linux checks passed for storage boundaries, link rejection, state persistence, thermal hysteresis, GPU ambiguity, retry exhaustion, torn checkpoints and regression alerts, all three CLI parsers, and manifest locking. PowerShell 7.5.4 parsed local.ps1 without syntax errors. No native Task Scheduler or Windows job test ran.
* local-probe.json records one Linux CPU `export_probe(Candidate("gru"), root)` on 16 actual training scenes with random initial weights, during simultaneous Java, .NET and Python qualification work. The FP32 median was 0.248 ms, P99 was **40.455 ms**. This run missed the latency target. Weight initialization was unseeded in that standalone probe. The real preflight sets a seed and must be repeated on the laptop. The probe demonstrates export and CPU execution only.
* Independently test pause/resume, stop, ordinary restart, child termination, an interrupted transfer, a corrupted generation, thermal and AC alarms, job limits and the interactive logon trigger on a disposable Windows account before relying on unattended operation. Simulate sensor faults first. Never intentionally overheat or unplug an active eGPU. Check trigger recurrence, resulting inspection timestamp, and the optional AI report. Compare process counters against Windows Task Manager and confirm that browser headroom and controller-independent operation remain acceptable.
