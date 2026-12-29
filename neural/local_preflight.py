"""Short Windows-only, real-data GPU calibration before entering the campaign."""
from __future__ import annotations

import argparse
import gc
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

import onnxruntime as ort
import psutil
import torch

from local_guard import Guard, Pause, atomic, digest, read, training_gpu
from mix import Scenes, verify
from models import Candidate, export
from train import loss_parts


def export_probe(model, root):
    # Exercise the exact deployed fixed-window ABI and both quantization paths.
    scenes = Scenes(root, "train", frames=40, level=2)
    x = torch.stack([torch.from_numpy(scenes[i][0]) for i in range(16)])
    calibration = torch.stack([torch.from_numpy(scenes[i][0]) for i in range(16,32)])
    results = export(model, x, root / "preflight-model", calibration, Guard(root))
    atomic(root / "preflight-ort.json", results)
    p50, _, p99 = results["fp32"]["ms_p50_p95_p99"]
    return dict(ort_ms_p50=p50, ort_ms_p99=p99)


def disk_probe(root):
    # Windows may cache this. Measure flushed write wall time, not device IOPS.
    data = os.urandom(16 * 1024**2)
    start = time.monotonic()
    p = root / "preflight-disk.tmp"
    with p.open("wb") as f:
        for _ in range(4):
            f.write(data)
        f.flush()
        os.fsync(f.fileno())
    seconds = time.monotonic() - start
    p.unlink()
    return 64 / seconds


def link_probe():
    # Host wall time, including synchronization, over the active CUDA path.
    x = torch.rand(4 * 1024**2, pin_memory=True)
    y = torch.empty_like(x, device="cuda")
    torch.cuda.synchronize()
    start = time.monotonic()
    for _ in range(32):
        y.copy_(x, non_blocking=True)
    torch.cuda.synchronize()
    return 512 / (time.monotonic() - start)


def trial(root, guard, batch, workers, prefetch, amp):
    data = Scenes(root, "train", frames=40, level=2)
    loader = iter(torch.utils.data.DataLoader(
        data, batch_size=batch, num_workers=workers, sampler=range(10 * batch),
        prefetch_factor=prefetch or None, pin_memory=True))
    net = Candidate("gru").cuda().train()
    optimizer = torch.optim.AdamW(net.parameters())
    scaler = torch.amp.GradScaler("cuda", enabled=amp, init_scale=256.)
    state = net.initial(batch).cuda()
    step = 0
    elapsed_loading = 0.
    samples = []
    psutil.cpu_percent(None)
    torch.cuda.reset_peak_memory_stats()
    while step < 10:
        guard.check()
        if step == 2:
            torch.cuda.synchronize()
            start = time.monotonic()
            elapsed_loading = 0.
        t = time.monotonic()
        x, y = next(loader)
        elapsed_loading += time.monotonic() - t
        x, y = [a.to("cuda", non_blocking=True).float() for a in (x, y)]
        optimizer.zero_grad(set_to_none=True)
        with torch.autocast("cuda", enabled=amp):
            masks, _ = net(x, state)
        mse, env, delta, pan = loss_parts(x, masks.float(), y)
        loss = mse + .2 * env + .1 * delta + .1 * pan
        samples.append(loss.detach())
        scaler.scale(loss).backward()
        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_(net.parameters(), 2., error_if_nonfinite=True)
        scaler.step(optimizer)
        scaler.update()
        step += 1
    torch.cuda.synchronize()
    total = time.monotonic() - start
    if not torch.isfinite(torch.stack(samples)).all():
        raise FloatingPointError("invalid preflight loss")
    return dict(batch_size=batch, workers=workers, prefetch=prefetch,
                accumulation=32 // batch, amp=amp,
                sequences_s=8 * batch / total, load_fraction=elapsed_loading / total,
                system_cpu_pct=psutil.cpu_percent(None),
                cuda_peak_bytes=torch.cuda.max_memory_reserved(),
                monitor=read(root / "monitor.json"))


def lock_corpus(root, identity, *, check_only=False):
    """Lock after coverage checks. Never supersede or silently rewrite a lock."""
    from mix import training_role,valid_confidence
    manifest = root / "manifest.jsonl"
    required = {"effect", "dialogue", "music", "environment"}
    missing = {k: required.copy() for k in ("train", "validation", "test")}
    with manifest.open(encoding="utf8") as rows:
        for row in map(json.loads, rows):
            if (row["split"] in missing and row["eligible"] is True and row.get("license")
                    and not row.get("reasons") and valid_confidence(row.get("confidence"))
                    and row["channels"] in (1, 2)):
                missing[row["split"]].discard(training_role(row["label"]))
    if any(missing.values()):
        atomic(root / "missing.json", {k: sorted(v) for k, v in missing.items()})
        raise ValueError("incomplete supervised corpus; see missing.json")
    if identity != digest(manifest):
        raise ValueError("manifest changed during preflight")
    lock = root / "corpus.lock"
    if lock.exists():
        if lock.read_text().strip() != identity:
            raise ValueError("locked corpus identity mismatch")
        return
    if check_only:
        return
    # Single supervisor lock excludes concurrent controllers.
    tmp = root / "corpus.lock.new"
    with tmp.open("w") as f:
        f.write(identity)
        f.flush()
        os.fsync(f.fileno())
    tmp.rename(lock)


def check_representation(root,guard):
    """Reject an unsuitable training target before committing any optimizer budget."""
    from evaluate import DLL, LAB, quality_gates, stimuli
    from replay_masks import probe

    folder = root/'preflight-replay'
    folder.mkdir(exist_ok=True)
    guard.check()
    guard.reserve(600_000_000)
    waves,fixture = stimuli(root,'validation',12)
    for wave,name,output in zip(waves,('mixed','clean'),('v2','clean')):
        guard.check()
        source = folder/(name+'-input.pcm')
        wave.tofile(source)
        subprocess.run(['dotnet',DLL,'reference',source,folder/(output+'.raw'),LAB/'static.json'],
                       check=True,timeout=300)
    guard.check()
    probe(folder,fixture)
    guard.check()
    summary = read(folder/'probes'/'summary.json')
    failures = quality_gates(summary['stem_ratio'])
    atomic(folder/'failures.json',failures)
    if failures:
        raise ValueError('stem-informed target failed renderer validation. See preflight-replay')
    return digest(root/'fixture-validation-12.json')


def main(root):
    guard = Guard(root)
    guard.check()
    guard.reserve(200_000_000)
    if os.name != "nt" or not torch.cuda.is_available():
        raise RuntimeError("preflight requires Windows with the RTX 2080")
    if (torch.cuda.device_count() != 1 or torch.cuda.get_device_capability() != (7, 5)
            or not training_gpu(torch.cuda.get_device_name())):
        raise RuntimeError("wrong training accelerator")
    torch.set_num_threads(1)
    torch.cuda.set_per_process_memory_fraction(6_000_000_000 / torch.cuda.get_device_properties(0).total_memory)
    torch.manual_seed(42)
    identity = digest(root/"manifest.jsonl")
    lock_corpus(root,identity,check_only=True)
    verify(root,guard)
    representation = check_representation(root,guard)
    trials, failed = [], []
    facts = dict(system=platform.platform(), python=sys.version, cuda=torch.version.cuda,
                 pytorch=torch.__version__, cudnn=torch.backends.cudnn.version(), ort=ort.__version__,
                 gpu=torch.cuda.get_device_name(), manifest=identity, representation=representation,
                 disk_write_mib_s=disk_probe(root), h2d_mib_s=link_probe())
    facts.update(export_probe(Candidate("gru"), root))
    for amp in (True, False):
        for batch, workers, depth in [(4, 0, 0), (16, 2, 1), (32, 2, 2)]:
            try:
                torch.manual_seed(42)
                trial_result = trial(root, guard, batch, workers, depth, amp)
                if trial_result["cuda_peak_bytes"] > 5_800_000_000:
                    raise torch.cuda.OutOfMemoryError("insufficient safety margin")
                trials.append(trial_result)
            except (RuntimeError, FloatingPointError) as exc:
                if isinstance(exc, Pause):
                    raise
                failed.append(dict(batch=batch, workers=workers, amp=amp, error=str(exc)))
            gc.collect()
            torch.cuda.empty_cache()
            atomic(root / "trials.json", dict(facts=facts, trials=trials, failed=failed))
    guard.check()
    if not trials:
        raise RuntimeError("no stable trial; see trials.json")
    if facts["ort_ms_p99"] > 2.:
        raise ValueError("reference FP32 CPU preflight over 2 ms P99; see trials.json")
    lock_corpus(root, facts["manifest"])
    best = max(trials, key=lambda x: x["sequences_s"])
    atomic(root / "preflight.json", dict(**best, **facts, sequence_length=40,
           cache_bytes=0, device="cuda:0", seconds_per_100k_sequences=100000 / best["sequences_s"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    folder = parser.parse_args().root
    try:
        main(folder)
    except Pause as error:
        print(error)
        sys.exit(75)
    except ValueError as error:
        atomic(folder / "failure.json", dict(reason=str(error), stage="preflight"))
        sys.exit(2)
