"""Scheduled supervisor and independent inspection for one local campaign."""
from __future__ import annotations

import argparse
import ctypes
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import time
import traceback

import psutil

from local_guard import GB, RECOVERY, Guard, Pause, atomic, check_capacity, digest, read, training_gpu, used

HERE = Path(__file__).resolve().parent
ROOT = Path(r"D:\HapticBridge-Training")
STAGES = [
    ("prepare", "data.py", ["prepare", "--steam", "--production"]),
    ("preflight", "local_preflight.py", []),
    ("train", "train.py", ["--production"]),
]
TERMINAL = {"failed", "finished", "stopped"}
BUDGET = 48 * 3600
# Reserve time for one poll, sensor timeout and safe shutdown. An interrupted
# supervisor charges the full reservation rather than forgetting the last poll.
SHUTDOWN_RESERVE = 120


def job_limits():
    """Install hard job limits *before* creating children. Caller retains handle."""
    import win32api
    import win32job
    handle = win32job.CreateJobObject(None, "")
    info_type = win32job.JobObjectExtendedLimitInformation
    limits = win32job.QueryInformationJobObject(handle, info_type)
    limits["BasicLimitInformation"]["LimitFlags"] |= (
        win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | win32job.JOB_OBJECT_LIMIT_JOB_MEMORY)
    limits["JobMemoryLimit"] = 12 * GB
    win32job.SetInformationJobObject(handle, info_type, limits)
    # JOBOBJECT_CPU_RATE_CONTROL_INFORMATION, ENABLE | HARD_CAP, 1/100 percent.
    rate = (ctypes.c_uint32 * 2)(1 | 4, 7500)
    if not ctypes.windll.kernel32.SetInformationJobObject(
            ctypes.c_void_p(int(handle)), 15, ctypes.byref(rate), ctypes.sizeof(rate)):
        raise ctypes.WinError()
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    win32job.AssignProcessToJobObject(handle, win32api.GetCurrentProcess())
    return handle.Detach()  # close at process exit, not during interpreter cleanup


def gpu():
    result = subprocess.check_output([
        "nvidia-smi",
        "--query-gpu=name,uuid,driver_version,temperature.gpu,memory.used,memory.total,utilization.gpu",
        "--format=csv,noheader,nounits",
    ], timeout=6, text=True)
    rows = [[v.strip() for v in line.split(",")] for line in result.splitlines()
            if training_gpu(line.partition(",")[0])]
    if len(rows) != 1:
        raise Pause("RTX 2080 unavailable or ambiguous")
    try:
        name, uuid, driver, temp, used_mib, total_mib, pct = rows[0]
        temp, used_mib, total_mib, pct = map(int, (temp, used_mib, total_mib, pct))
    except ValueError as exc:
        raise Pause("incomplete GPU telemetry") from exc
    if (not uuid.startswith("GPU-") or len(uuid)<=4 or not driver or
            temp<0 or not 0<=pct<=100 or not 0<=used_mib<=total_mib or total_mib*2**20<7*GB):
        raise Pause("invalid GPU telemetry")
    return dict(gpu=name, uuid=uuid, driver=driver, temp=temp, gpu_pct=pct,
                vram=used_mib * 2**20, vram_total=total_mib * 2**20)


def sample(root):
    # SYSTEM_POWER_STATUS starts with ACLineStatus; 255 (unknown) is unsafe.
    power = (ctypes.c_ubyte * 12)()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(power)) or power[0] != 1:
        raise Pause("AC unavailable")
    rss = 0
    cpu_seconds = 0.
    errors = (psutil.NoSuchProcess, psutil.ZombieProcess)
    me = psutil.Process()
    for process in [me, *me.children(recursive=True)]:
        try:
            rss += process.memory_info().rss
            cpu = process.cpu_times()
            cpu_seconds += cpu.user + cpu.system
        except errors:
            pass
    return dict(**gpu(), rss=rss, available=psutil.virtual_memory().available,
                cpu_seconds=cpu_seconds, free=shutil.disk_usage(root).free)


def reason(m, paused=False):
    if m["temp"] >= (75 if paused else 80):
        return "GPU temperature"
    if m["vram"] >= 7 * GB:
        return "GPU memory"
    if m["available"] < 4 * GB or m["rss"] > 11.5 * GB:
        return "host memory"
    try:
        check_capacity(m["occupied"], m["free"], RECOVERY, True)
    except Pause as exc:
        return str(exc)
    return None


def approved(commit):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(HERE), *args], text=True).strip()
    if (not commit or git("rev-parse", "HEAD") != commit or
            git("status", "--porcelain", "--untracked-files=all", "--", "..")):
        raise RuntimeError("expected the clean reviewed worktree")


def command(stage, root):
    _, script, args = STAGES[stage]
    return [sys.executable, "-u", str(HERE / script), *args, "--root", str(root)]


def checkpoint_health(root):
    result = {}
    files = [f for prefix in ("", "*/", "*/*/") for f in root.glob(prefix + "checkpoints/*.pt")]
    for f in sorted(files):
        key = f.relative_to(root).as_posix()
        try:
            expected = f.with_suffix(".pt.sha256").read_text().split()[0]
            result[key] = digest(f) == expected
        except (OSError, IndexError):
            result[key] = False
    return result


def inspect(root, use_ai=False):
    """Independent read-only observer. A missing AI CLI never controls training."""
    folder = root / "inspections"
    folder.mkdir(exist_ok=True)
    state = read(root / "state.json", {})
    mon = read(root / "monitor.json", {})
    beat = read(root / "heartbeat.json", {})
    prev = read(folder / "latest.json", {})
    alarms = []
    now = time.time()
    checks = checkpoint_health(root)
    if state.get("status") == "running" and now - mon.get("at", 0) > 90:
        alarms.append("missing monitor")
    if state.get("status") in {"failed", "paused"} or state.get("retries"):
        alarms.append("review pause or failures")
    if state.get("stage") == 2 and state.get("status") == "running":
        if now - beat.get("at", 0) > 900:
            alarms.append("stale progress")
        if not any(checks.values()):
            alarms.append("no valid checkpoint yet")
    if not all(checks.values()):
        alarms.append("checkpoint mismatch; verify again after rotation")
    if mon.get("pause"):
        alarms.append("resource threshold")
    limit = max(0, BUDGET - state.get("train_seconds", 0))
    eta = None
    if isinstance(beat.get("step"), int) and beat["step"] and "goal" in beat and "elapsed_s" in beat:
        eta = max(0, beat["elapsed_s"] * (beat["goal"] / beat["step"] - 1))
    last = prev.get("heartbeat") or {}
    if last.get("kind") == beat.get("kind"):
        for cls, values in beat.get("validation", {}).items():
            old = last.get("validation", {}).get(cls, {}).get("error")
            if old is not None and values["error"] > 1.1 * old:
                alarms.append(f"validation error rose >10% for {cls}")
    summary = dict(at=now, current_stage_eta_sec=eta, budget_remaining_sec=limit, state=state,
                   monitor={k: v for k, v in mon.items() if k not in {"uuid", "token"}},
                   heartbeat=beat, previous_heartbeat=prev.get("heartbeat"), alarms=alarms,
                   checksums=checks)
    file = folder / f"{int(now)}.json"
    atomic(file, summary)
    atomic(folder / "latest.json", summary)
    print(json.dumps(summary, indent=2))
    cli = shutil.which("codex.exe")
    if use_ai and cli and state.get("stage") == 2 and state.get("status") not in TERMINAL:
        # Restrict prompt to numerical telemetry. No assets, paths, UUID or logs.
        def numbers(d):
            return {k: numbers(v) if isinstance(v, dict) else v for k, v in (d or {}).items()
                    if isinstance(v, (int, float, dict))}
        data = {k: numbers(summary[k]) for k in ("state", "monitor", "heartbeat", "previous_heartbeat")}
        data.update(alarms=alarms, budget_remaining_sec=limit, current_stage_eta_sec=eta,
                    checksums=list(checks.values()))
        prompt = ("Review this HapticBridge training telemetry only. No tools, files or "
                  "changes. Identify convergence, regressions, utilization, temperature, RAM, "
                  "storage, stalls, retries, checkpoint integrity, data loading, ETA and need "
                  "for intervention. Distinguish missing evidence. " + json.dumps(data))
        subprocess.run([cli, "exec", "--skip-git-repo-check", "--ephemeral", "--sandbox",
                        "read-only", "-o", str(file.with_suffix(".txt")), prompt],
                       cwd=folder, timeout=600, check=True)


def transition(state, code, pause, now):
    if state['stage']==2 and state.get('train_seconds',0)>=BUDGET:
        state.update(status="failed", reason="compute budget exhausted")
    elif code == 0:
        state.update(stage=state["stage"] + 1, retries=0, pauses=[])
        state["status"] = "finished" if state["stage"] == len(STAGES) else "ready"
    elif code == 2:
        state.update(status="failed", reason="permanent stage failure")
    elif pause or code == 75:
        recent = [t for t in state.get("pauses", []) if now - t < 1800] + [now]
        state.update(status="paused" if len(recent) <= 6 else "failed",
                     reason=pause or "worker paused", pauses=recent)
    else:
        count = state.get("retries", 0) + 1
        state.update(status="ready" if count <= 3 else "failed", retries=count,
                     reason=f"worker exit {code}")


def supervise(root):
    import msvcrt
    # Named lock is released by the OS on power loss/process termination.
    with (root / "supervisor.lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        supervise_locked(root)


def supervise_locked(root):
    statefile = root / "state.json"
    state = read(statefile)
    if state["status"] in TERMINAL:
        return
    approved(state["commit"])
    job = job_limits()
    if state["status"] == "running":
        if state["stage"] == 2:
            state["train_seconds"] += SHUTDOWN_RESERVE
        transition(state, -1, None, time.time())  # interrupted outside normal unwind
        atomic(statefile, state)
    token = secrets.token_hex()
    os.environ["HB_MONITOR"] = token
    child = None
    last_sample = {}
    due_scan = deferred = pause_since = 0.
    occupied = 0
    while state["status"] not in TERMINAL:
        cmd = read(root / "control.json", "run")
        now = time.time()
        stage = state["stage"]
        monitor = {"token": token, "at": now}
        pause = None
        if child and stage == 2:
            state["train_seconds"] += max(0., time.monotonic() - tick)
        tick = time.monotonic()
        try:
            if now >= due_scan:
                occupied = used(root)
                due_scan = now + 60
            monitor.update(occupied=occupied, **sample(root))
            if state.get("uuid", monitor["uuid"]) != monitor["uuid"]:
                raise Pause("GPU identity changed")
            if last_sample and now > last_sample["at"]:
                delta = monitor["cpu_seconds"] - last_sample["cpu_seconds"]
                monitor["cpu_pct"] = max(0, delta) * 100 / (now - last_sample["at"]) / psutil.cpu_count()
            last_sample = monitor
            usage = state.setdefault("usage", {})
            for key in ("available", "free", "temp", "occupied", "rss", "vram", "gpu_pct", "cpu_pct"):
                if key in monitor:
                    reducer = min if key in {"available", "free"} else max
                    usage[key] = reducer(usage.get(key, monitor[key]), monitor[key])
            pause = reason(monitor, state["status"] == "paused" and not child)
        except (Pause, OSError, ValueError, psutil.Error, subprocess.SubprocessError) as e:
            pause = f"resource monitor: {e}"
        if state["train_seconds"] + SHUTDOWN_RESERVE >= BUDGET:
            pause = "compute budget exhausted"
        if cmd != "run":
            pause = cmd
        if child and child.poll() is None:
            if stage == 2 and now - max(start, read(root / "heartbeat.json", {}).get("at", 0)) > 1200:
                pause = "training heartbeat stalled"
            if stage == 1 and now - start > 1800:
                pause = "preflight stalled"
            if stage == 0 and now - start > 86400:
                pause = "acquisition timed out"
        if child and pause_since:
            pause = pause or "finishing safe pause"
        monitor["pause"] = pause
        monitor["at"] = time.time()
        atomic(root / "monitor.json", monitor)
        if child:
            if pause:
                pause_since = pause_since or now
                if now - pause_since > 90 and child.poll() is None:
                    for proc in psutil.Process().children(recursive=True)[::-1]:
                        try:
                            proc.kill()
                        except psutil.NoSuchProcess:
                            pass
            if child.poll() is not None:
                code = child.wait()
                child = None
                pause_since = 0.
                transition(state, code, pause, now)
                state["last_exit"] = code
                deferred = now + (min(600, 15 * 2 ** state["retries"]) if code else 0)
                due_scan = 0
        if not child and state["status"] not in TERMINAL:
            if state["train_seconds"] + SHUTDOWN_RESERVE >= BUDGET:
                state.update(status="failed", reason="compute budget exhausted")
            elif pause:
                state.update(status="stopped" if cmd == "stop" else "paused", reason=pause)
            elif now >= deferred:
                approved(state["commit"])
                state.update(uuid=monitor["uuid"], status="running", reason=None)
                os.environ["CUDA_VISIBLE_DEVICES"] = monitor["uuid"]
                os.environ["CUDA_DEVICE_ORDER"] = "PCI_BUS_ID"
                start = time.time()
                log = root / f"{STAGES[state['stage']][0]}.log"
                if log.is_file() and log.stat().st_size >= 50_000_000:
                    log.replace(log.with_suffix(".previous.log"))
                atomic(statefile,state)  # persist stage and retry liability before spawn
                with log.open("a", encoding="utf-8") as stream:
                    child = subprocess.Popen(command(state["stage"], root), cwd=HERE,
                                             stdout=stream, stderr=subprocess.STDOUT)
        atomic(statefile, state)
        if state["status"] not in TERMINAL:
            time.sleep(4 if child else 15)
    # Keep the job object referenced through the last atomic write.
    assert job is not None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["run", "prepare", "pause", "resume", "stop", "inspect", "status"])
    p.add_argument("--commit")
    p.add_argument("--ai", action="store_true")
    args = p.parse_args()
    if os.name != "nt" or not (ROOT / "managed.hb").is_file():
        p.error("use local.ps1 to initialize dedicated managed storage")
    statefile = ROOT / "state.json"
    if args.action == "prepare":
        approved(args.commit)
        Guard(ROOT).reserve(RECOVERY)
        if not statefile.exists():
            atomic(statefile, dict(commit=args.commit, stage=0, retries=0,
                                   status="ready", train_seconds=0))
        elif read(statefile)["commit"] != args.commit:
            p.error("existing campaign belongs to another commit")
        elif read(statefile)["status"] == "failed":
            if (ROOT / "corpus.lock").exists() or read(statefile)["stage"] >= 2:
                p.error("review terminal training failure before initiating a new campaign")
            # Explicit setup after correcting an intake failure. No training has run.
            atomic(statefile, dict(commit=args.commit, stage=0, retries=0,
                                   status="ready", train_seconds=0))
        atomic(ROOT / "control.json", "run")
    elif args.action == "run":
        try:
            supervise(ROOT)
        except Exception:
            atomic(ROOT / "supervisor-error.json", dict(at=time.time(), detail=traceback.format_exc()))
            raise
    elif args.action == "status":
        for name in ["state", "monitor", "heartbeat", "supervisor-error"]:
            print(name, json.dumps(read(ROOT / (name + ".json")), indent=2))
    elif args.action == "inspect":
        inspect(ROOT, args.ai)
    else:
        if args.action == "resume":
            state = read(statefile)
            if state["status"] == "stopped":
                state["status"] = "ready"
                atomic(statefile, state)
            elif state["status"] in TERMINAL:
                p.error("terminal campaign cannot resume")
        atomic(ROOT / "control.json", "run" if args.action == "resume" else args.action)


if __name__ == "__main__":
    main()
