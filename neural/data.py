"""Pinned non-musical shards, quality screening and group-independent splits."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from http.client import IncompleteRead
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys
import tarfile
import time
import urllib.request
import zipfile

import numpy as np
import soundfile as sf

from local_guard import Guard, Pause, atomic, digest

MT = "2617ea9081882955f16a98bb0298fab656e351eb"
FSDD = "26eb9aaf76e81b692f806f9140c2d2777410d7a1"
META = "a35af6ccc89efbb119778d41d12db03ecafb3889"
OGA = "https://opengameart.org/sites/default/files/"
ZIP = {
    "mt": ("https://codeload.github.com/luanti-org/minetest_game/zip/"+MT,
           "674c682d964f32dd80f44d22493e61aafb4e2dcf6d23c76ad5a8b9838b17cb39", "CC0-1.0", "validation"),
    "rubber": (OGA+"100-CC0-SFX_0.zip",
               "a5c135878c132f1c59cca54e60061c296cd0ac27ad031ca2c41b8cd5cab3c706", "CC0-1.0", "train"),
    "feet": (OGA+"footsteps_0.zip",
             "542564e7f6b3a0b89a0d08542438e030e77a46303855fe5bf1644a48185861e9", "CC-BY-3.0", "test"),
    "digits": ("https://codeload.github.com/Jakobovski/free-spoken-digit-dataset/zip/"+FSDD,
               "beaca4fb849cad13103b2cffba913b3d7fdb5f15222da4ddd07187b3c38a757a", "CC-BY-SA-4.0", "train"),
}
# Restrict to sounds specifically attributed under CC0 in each mod README.
MT_ALLOW = re.compile(r"(?:default_(?:dug_metal|dig_choppy|dig_snappy|metal_footstep|sand_footstep|gravel_dig|gravel_dug|snow_footstep|place_node_metal|furnace_active|item_smoke)|tnt_(?:explode|ignite|gunpowder_burning)|doors_glass_door_(?:open|close)|env_sounds_(?:water|lava))(?:\.\d+)?\.ogg")
LIBRI = {
    "dev-clean": ("76f87d090650617fca0cac8f88b9416e0ebf80350acb97b343a85fa903728ab3", 360_000_000),
    "train-clean-100": ("d4ddd1d5a6ab303066f14971d768ee43278a5f2a0aa43dc716b0e64ecbbbf6e2", 6_600_000_000),
}
MB = 10**6


EXTRA = {
    "100-CC0-wood-metal-SFX": (OGA+"100-CC0-wood-metal-SFX.zip",
        "be6eba63b03409ac0c77787a956b1503a7c186403d04aef9725c52644a4b7878", "CC0-1.0", "train"),
    "sfx_100_v2": (OGA+"sfx_100_v2.zip",
        "0fc61b4494e2e893c0c015ced4877b3f689c7d84a48cb61daecd7ddb52db797b", "CC0-1.0", "train"),
    "sci-fi-sfx": (OGA+"sci-fi-sfx.zip",
        "7824c08e54b5b68d6c70ced9d8fe9e47f86ce19c1d8d47d093e1dc1b579f78ec", "CC0-1.0", "train"),
}


def download(g, url, p, expected, cap, reserved=False):
    """Resume partial responses only with an exact Content-Range start."""
    if p.is_file() and digest(p) == expected:
        return
    if not reserved:
        g.reserve(cap)
    tmp = p.with_name(p.name + ".part")
    for attempt in range(3):
        try:
            off = tmp.stat().st_size if tmp.exists() else 0
            if off and digest(tmp) == expected:
                tmp.replace(p)
                return
            headers = {"Range": f"bytes={off}-"} if off else {}
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=45) as r:
                if r.status == 206:
                    if not r.headers.get("Content-Range", "").startswith(f"bytes {off}-"):
                        raise ValueError("range mismatch")
                elif r.status == 200:
                    off = 0
                else:
                    raise ValueError("unexpected status")
                with tmp.open("ab" if off else "wb") as f:
                    while block := r.read(MB):
                        g.check()
                        g.progress("download", shard=p.name, bytes=f.tell())
                        if f.tell() + len(block) > cap:
                            raise ValueError("download exceeds approved size")
                        f.write(block)
            if digest(tmp) != expected:
                tmp.unlink()
                raise ValueError("corrupt shard")
            tmp.replace(p)
            return
        except (OSError, ValueError, IncompleteRead) as e:
            if getattr(e, "code", None) == 416:
                tmp.unlink(missing_ok=True)
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def put(p, payload):
    if not p.exists() or digest(p) != hashlib.sha256(payload).hexdigest():
        tmp = p.with_suffix(".part")
        tmp.write_bytes(payload)
        tmp.replace(p)


def asset(p, source, origin, version, license, label, group, split, **extra):
    return dict(path=str(p), source=source, origin=origin, version=version,
                license=license, label=label, group=group, split=split, eligible=True,
                confidence=.99 if label == "dialogue" else .90, history=["original bytes"],
                distribution="review required", **extra)


def archives(g, root, extended=False):
    for source, (url, sha, license, split) in (ZIP | EXTRA if extended else ZIP).items():
        p = root / (source+".zip")
        download(g, url, p, sha, 25*MB)
        out = root / source
        out.mkdir(exist_ok=True)
        g.reserve(60*MB)
        with zipfile.ZipFile(p) as z:
            if sum(i.file_size for i in z.infolist()) > 60*MB or z.testzip():
                raise ValueError(f"bad archive: {source}")
            for n in sorted(z.namelist()):
                g.check()
                name = Path(n).name
                group, label, credit = source, "effect", source
                if source == "mt":
                    if "/sounds/" not in n or not MT_ALLOW.fullmatch(name):
                        continue
                    credit = url + "#" + n.split("/sounds/")[0] + "/README.md"
                    if name.startswith("env_sounds"):
                        label = "environment"
                elif source == "digits":
                    if "/recordings/" not in n or not name.endswith(".wav"):
                        continue
                    speaker = name.split("_")[1]
                    group = "digits:" + speaker
                    label = "dialogue"
                    split = {"jackson": "validation", "lucas": "test"}.get(speaker, "train")
                elif source == "feet":
                    if not n.startswith("footsteps/") or not name.endswith(".ogg"):
                        continue
                    credit = "congusbongus / " + z.read(n.rsplit("/", 1)[0]+"/license.txt").decode()
                    name = Path(n).parent.name + "_" + name
                else:
                    if not name.endswith(".ogg"):
                        continue
                    credit = "rubberduck"
                    if source in EXTRA:
                        group = "rubber"
                        if "misc" in name or (source == "sci-fi-sfx" and not re.search("explosion|laser|rocket|shoot", name)):
                            label = "uncertain"
                        if source == "sfx_100_v2" and re.search("loop_(ambient|highway|construction|water)", name):
                            label = "environment"
                    if name.startswith(("weird", "other", "noise", "bell", "gong")):
                        label = "uncertain"
                dst = out / name
                put(dst, z.read(n))
                yield asset(dst, source, url+"#"+n, sha, license, label, group, split, credit=credit)
    out = root / "oculus"
    out.mkdir(exist_ok=True)
    for position, line in enumerate(Path(__file__).with_name("data_meta.sha256").read_text().splitlines()):
        g.check()
        sha, rel = line.split()
        url = f"https://raw.githubusercontent.com/facebookincubator/Meta-open-sound/{META}/corpora/oculus-audio-pack/{rel}"
        dst = out / Path(rel).name
        if position % 16 == 0:
            g.reserve(161*MB)
        download(g, url, dst, sha, 10*MB, reserved=True)
        label = "environment" if dst.name.startswith("AMB") else "effect"
        yield asset(dst, "oculus", url, META, "CC-BY-4.0", label, "oculus", "train", credit="Oculus VR, LLC")


def libri_groups(lines, subset):
    """Connected components of readers, projects and books within one edition."""
    parent = {}

    def find(a):
        while parent.setdefault(a, a) != a:
            a = parent[a]
        return a

    for line in lines:
        if not line or line.startswith(";"):
            continue
        _, speaker, _, partition, project, book, *_ = [x.strip() for x in line.split("|")]
        if partition == subset:
            for k, val in [("project", project), ("book", book)]:
                if val and val != "0":
                    a, b = find("reader:"+speaker), find(k+":"+val)
                    parent[max(a, b)] = min(a, b)
    return {key[7:]: find(key) for key in parent if key.startswith("reader:")}


def libri(g, root, subset, streaming=False):
    expected, cap = LIBRI[subset]
    p = root / (subset+".tar.gz")
    url = "https://us.openslr.org/resources/12/"+p.name
    download(g, url, p, expected, cap)
    out = root / subset
    out.mkdir(exist_ok=True)
    g.reserve(10*MB if streaming else 2*cap)
    groups = {}
    remaining = 2*cap
    with tarfile.open(p, "r|gz") as z:
        for m in z:
            g.check()
            name = Path(m.name).name
            if m.name == "LibriSpeech/CHAPTERS.TXT" and m.size < 10*MB:
                groups = libri_groups(z.extractfile(m).read().decode().splitlines(), subset)
            if not m.isfile() or not re.fullmatch(r"\d+-\d+-\d+\.flac", name):
                continue
            remaining -= m.size + 8192
            if m.size > 10*MB or remaining < 0:
                raise ValueError("libri extraction cap")
            dst = out / (".audit.flac" if streaming else name)
            put(dst, z.extractfile(m).read())
            speaker = name.split("-")[0]
            group = groups[speaker]
            part = int(hashlib.sha256(group.encode()).hexdigest(), 16) % 10
            split = {8: "validation", 9: "test"}.get(part, "train")
            yield asset(dst, "LibriSpeech", url+"#"+m.name, expected, "CC-BY-4.0",
                        "dialogue", "LibriSpeech:"+group, split, credit="Panayotov et al.", speaker=speaker)
    if streaming:
        (out/".audit.flac").unlink(missing_ok=True)


def analyze(path):
    """RMS, sustained clipping, empirical spectral support and gain-invariant fingerprint."""
    with sf.SoundFile(path) as f:
        rate, channels = f.samplerate, f.channels
        if not (1 <= channels <= 8 and 4000 <= rate <= 192000 and 0 < len(f) <= min(900*rate, 50_000_000)):
            raise ValueError("unsupported audio dimensions")
        total = clips = energy = peak = 0
        buf = []
        for block in f.blocks(65536, dtype="float32", always_2d=True):
            if not np.isfinite(block).all():
                raise ValueError("nonfinite")
            if total < rate*10:
                buf.append(block)
            total += len(block)
            peak = max(peak, float(np.abs(block).max()))
            clips += int((np.abs(block) >= .99997).sum())
            energy += float(np.sum(block**2, dtype=np.float64))
        if total != len(f):
            raise ValueError("short read")
    y = np.concatenate(buf)[:rate*10]
    # Analyze strongest channel, avoiding cancellation for anti-phase stereo.
    x = y[:, (y*y).mean(axis=0).argmax()]
    n = 1024
    frames = np.pad(x, (0, -len(x) % n)).reshape(-1, n)
    power = np.abs(np.fft.rfft(frames * np.hanning(n)))**2
    psd = power.mean(axis=0)
    bins = np.flatnonzero(psd > psd.max()*1e-5)
    bandwidth = int(bins[-1]*rate/n) if len(bins) else 0
    # A faint high-frequency artifact can inflate the support cutoff.
    # Record energy percentiles as a separate measured descriptor; do not
    # reinterpret old bandwidth values or source sample rate.
    cumulative=np.cumsum(psd,dtype=np.float64)
    total_power=float(cumulative[-1])
    def occupied(q):
        return int(np.searchsorted(cumulative,total_power*q)*rate/n) if total_power>0 else 0
    bandwidth95,bandwidth99=occupied(.95),occupied(.99)
    # 8 time x 8 absolute frequency buckets.
    edges = np.array([0, 100, 250, 500, 1000, 2000, 4000, 8000, 100000])
    bands = np.searchsorted(edges, np.fft.rfftfreq(n, 1/rate), side="right")-1
    cells = np.zeros((8, 8))
    for j, chunk in enumerate(np.array_split(power, 8)):
        cells[j] = np.bincount(bands, chunk.sum(axis=0), minlength=8)
    log = np.log1p(1e4*cells/(cells.sum()+1e-20))
    bits = np.packbits(log > log.mean()).tobytes().hex()
    fingerprint = hashlib.sha256(np.round(log*10).astype("u1").tobytes()).hexdigest()
    return dict(rate=rate, duration=total/rate, channels=channels, peak=peak,
                rms=(energy/(total*channels))**.5, clipped=clips/(total*channels),
                bandwidth_hz=bandwidth, energy_bandwidth95_hz=bandwidth95, energy_bandwidth99_hz=bandwidth99, stereo="mono" if channels == 1 else "unverified",
                fingerprint=fingerprint, sketch=bits, vector=log.ravel().astype(np.float32))


def audit(rows, g):
    seen, audio, index = {}, {}, defaultdict(list)
    for row in rows:
        g.check()
        g.progress("audit", files=len(seen))
        p = Path(row["path"])
        reasons = []
        try:
            sha = row["sha256"] = digest(p)
            if "parent_sha256" in row and row.get("stream") == "0" and sha != row["parent_sha256"]:
                raise ValueError("approved source changed")
            row.update(analyze(p))
            vector = row.pop("vector")
            if row["rms"] < 1e-5 or row["duration"] < .02:
                reasons.append("silent or too short")
            if row["clipped"] > .005 or row["peak"] > 1.1:
                reasons.append("overload")
            confidence=row.get("confidence")
            if (row.get("eligible") is not True or row.get("label") not in
                    ("physical","effect","environment","dialogue","music") or
                    not isinstance(confidence,(float,int)) or isinstance(confidence,bool) or
                    not math.isfinite(confidence) or not .8<=confidence<=1 or
                    not isinstance(row.get("license"),str) or not row["license"].strip()):
                reasons.append("rights or classification review")
            if not reasons:
                fp = row["fingerprint"]
                dup = seen.get(sha) or audio.get(fp)
                duration = row["duration"]
                d = round(np.log(duration)*20)
                keys = [(i, row["sketch"][i:i+4]) for i in range(0,16,4)]
                if not dup:
                    for i, key in keys:
                        for j in (d, d-1, d+1):
                            for prior, old in index[i, key, j]:
                                if abs(prior["duration"]/duration-1) < .03 and np.linalg.norm(vector-old) < 1.5:
                                    dup = prior
                                    break
                            if dup:
                                break
                        if dup:
                            break
                if dup:
                    reasons.append("duplicate" if sha in seen else "possible acoustic duplicate")
                    row["duplicate_of"] = dup["sha256"]
                else:
                    seen[sha] = audio[fp] = row
                    for i, key in keys:
                        index[i, key, d].append((row, vector))
        except (OSError, ValueError, sf.LibsndfileError) as e:
            reasons.append(str(e))
        if reasons:
            row["split"] = "quarantine"
        row["reasons"] = reasons
        yield row


def write_manifest(root, rows):
    groups, samples = {}, defaultdict(list)
    counts, seconds = Counter(), Counter()
    out = root / "manifest.jsonl"
    temp = out.with_suffix(".new")
    with temp.open("w", encoding="utf8", newline="\n") as f:
        for row in rows:
            split = row["split"]
            if split != "quarantine" and groups.setdefault(row["group"], split) != split:
                raise ValueError(f"group crosses partitions: {row['group']}")
            key = "/".join([split, row["source"], row["label"]])
            counts[key] += 1
            seconds[key] += row.get("duration", 0)
            if split in ("train", "validation", "quarantine") and row.get("sha256"):
                samples[key].append(row["sha256"])
            f.write(json.dumps(row, sort_keys=True)+"\n")
        f.flush()
        os.fsync(f.fileno())
    identity = digest(temp)
    lock = root / "corpus.lock"
    if lock.exists() and lock.read_text().strip() != identity:
        raise ValueError("locked corpus changed, create a separate reviewed campaign")
    temp.replace(out)
    atomic(root/"audit.json", dict(sha256=identity, counts=counts, seconds=seconds,
                                   review={k: sorted(v)[:10] for k, v in samples.items()}))
    print(json.dumps(dict(sha256=identity, counts=counts)))


def main():
    arg = argparse.ArgumentParser()
    arg.add_argument("action", choices=("prepare", "survey"))
    arg.add_argument("--root", type=Path, required=True)
    arg.add_argument("--steam", action="store_true")
    arg.add_argument("--production", action="store_true")
    arg.add_argument("--libri", choices=LIBRI)
    args = arg.parse_args()
    root = args.root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    g = Guard(root)
    if args.action == "prepare" and (root/"corpus.lock").exists():
        raise ValueError("locked campaign. Verify existing files instead of preparing again")
    g.check()
    g.reserve(500*MB)
    def sources():
        yield from archives(g, root, args.production or args.action == "survey")
        subset = args.libri or ("train-clean-100" if args.production else None)
        if subset:
            yield from libri(g, root, subset, args.action == "survey")
        if args.steam or (root/"rights.json").exists():
            from data_steam import local
            yield from local(root, g, args.steam)
    if args.action == "survey":
        folder = root / "survey"
        folder.mkdir(exist_ok=True)
        def metadata():
            for row in audit(sources(), g):
                # A streaming audit has no materialized clips for subsequent training.
                row.pop("path")
                yield row
        write_manifest(folder, metadata())
    else:
        write_manifest(root, audit(sources(), g))


if __name__ == "__main__":
    try:
        main()
    except Pause as error:
        print(error, file=sys.stderr)
        sys.exit(75)
