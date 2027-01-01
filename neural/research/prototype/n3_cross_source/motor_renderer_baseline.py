"""Actual unchanged clean-source renderer baseline for two native motor recordings."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

import numpy as np
import soundfile as sf


def sha(b):
    return hashlib.sha256(b).hexdigest()


def corr(a, b):
    if len(a) < 3 or np.std(a) == 0 or np.std(b) == 0:
        return None
    return float(np.corrcoef(a, b)[0, 1])


def summaries(mic, acc, out, hop):
    n = len(mic) // hop
    m = mic[:n*hop].reshape(n, hop)
    a = acc[:n*hop].reshape(n, hop, 3).astype(np.float64)
    y = out[:n*hop].reshape(n, hop, 2)
    # Per-window AC acceleration RMS on native aligned frames, not an absolute
    # controller target or a threshold defining physically perceptible effects.
    a -= a.mean(axis=1, keepdims=True)
    ar = np.sqrt(np.mean(a*a, axis=(1, 2)))
    mr = np.sqrt(np.mean(m.astype(np.float64)**2, axis=1))
    yr = np.sqrt(np.mean((y.astype(np.float64)/32768)**2, axis=(1, 2)))
    active = np.any(y != 0, axis=(1, 2))
    q25, q75 = np.quantile(ar, [.25, .75])
    quiet = (ar > 0) & (ar <= q25)
    strong = ar >= q75
    return dict(window_ms=1000*hop/48000, windows=n, nonzero_relative_accel_windows=int(np.count_nonzero(ar > 0)),
                accel_rms_min=float(ar.min()), accel_rms_q25=float(q25),
                accel_rms_median=float(np.median(ar)), accel_rms_q75=float(q75),
                accel_rms_max=float(ar.max()),
                native_mic_rms_min=float(mr.min()), native_mic_rms_median=float(np.median(mr)),
                native_mic_rms_max=float(mr.max()), active_digital_windows=int(active.sum()),
                relatively_quiet_accel_windows=int(quiet.sum()),
                relatively_quiet_accel_with_output=int((quiet & active).sum()),
                stronger_accel_windows=int(strong.sum()), stronger_accel_with_output=int((strong & active).sum()),
                accel_mic_envelope_correlation=corr(ar, mr), accel_digital_envelope_correlation=corr(ar, yr),
                tail_frames_excluded=len(mic)-n*hop)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True, help="Private data root from acquire_motor.py")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dotnet", default="dotnet")
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[4]
    dll = repo/"tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll"
    core = dll.with_name("HapticBridge.Core.dll")
    profile = repo/"tests/NeuralLab/static.json"
    profile_hash = sha(profile.read_bytes())
    if profile_hash != "dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672":
        raise RuntimeError("Unexpected profile; use the unchanged clean-source reference profile")
    pinned = json.loads(Path(__file__).with_name("motor-acquisition.json").read_text())
    rows = []
    for m in pinned["members"]:
        if not m["path"].endswith(".wav"):
            continue
        path = args.source/"pairs"/m["path"]
        if sha(path.read_bytes()) != m["sha256"]:
            raise RuntimeError("Source mismatch: " + m["path"])
        raw, rate = sf.read(path, dtype="float32", always_2d=True)
        if rate != 48000 or raw.shape != (m["frames"],7) or not np.isfinite(raw).all():
            raise RuntimeError("Unexpected sample shape/format")
        native = raw[:,3]
        source = native[:len(native)//240*240]
        if source.min() < -1 or source.max() > 32767/32768:
            raise RuntimeError("Unrepresentable original level; no clipping or gain adjustment")
        quant = np.rint(source*32768).astype("<i2")
        pcm = np.repeat(quant[:,None],2,axis=1)
        with tempfile.TemporaryDirectory(dir=args.source) as tmp:
            p=Path(tmp); ip=p/"input.pcm"; op=p/"output.pcm"
            ip.write_bytes(pcm.tobytes())
            subprocess.run([args.dotnet, str(dll), "reference", str(ip), str(op), str(profile)],
                           check=True, stdout=subprocess.DEVNULL, timeout=120)
            out_raw=op.read_bytes()
        y=np.frombuffer(out_raw, "<i2").reshape(-1,2)
        if y.shape != pcm.shape:
            raise RuntimeError("Renderer changed frame count")
        rows.append(dict(source=m["path"], source_sha256=m["sha256"], original_frames=len(raw),
                         rendered_frames=len(source), original_tail_frames=len(raw)-len(source),
                         native_peak=float(np.max(np.abs(source))), native_rms=float(np.sqrt(np.mean(source*source))),
                         pcm16_peak_lsb=int(np.abs(quant.astype(np.int32)).max()),
                         pcm16_nonzero_samples=int(np.count_nonzero(quant)),
                         pcm16_input_sha256=sha(pcm.tobytes()), output_sha256=sha(out_raw),
                         output_peak_lsb=int(np.abs(y.astype(np.int32)).max()),
                         aligned_hops=summaries(source,raw[:len(source),:3],y,240),
                         aligned_coarse=summaries(source,raw[:len(source),:3],y,12000)))
    receipt=dict(scope="Unchanged native-level clean-source mono mic channel duplicated to two renderer inputs, no boost or normalization, no policy or training. Input/acceleration use same frames from single interleaved 48kHz file. Relative accel quartiles are diagnostic only, not quiet tactile ground truth. No controller response, exact sensor transfer/propagation delay or L/R calibration; no assumed physical timing.", renderer_sha256=sha(dll.read_bytes()), core_sha256=sha(core.read_bytes()), profile_sha256=profile_hash, rows=rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as f:
        json.dump(receipt,f,indent=2,allow_nan=False)
        f.write("\n")
    print(json.dumps(receipt,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
