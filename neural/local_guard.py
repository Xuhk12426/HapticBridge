"""Shared local resource policy. Disk is decimal GB, GPU readings are MiB."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import time

GB = 10**9
LIMIT = 175 * GB
FREE = 25 * GB
# Keep space for checkpointing and atomic bookkeeping at a pause boundary.
RECOVERY = GB


def training_gpu(name):
    # Match driver variants of the requested board, excluding Ti/SUPER.
    return name.strip().casefold() in {"nvidia geforce rtx 2080", "geforce rtx 2080", "rtx 2080"}


class Pause(RuntimeError):
    pass


def read(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def atomic(path: Path, value):
    payload = json.dumps(value, allow_nan=False, sort_keys=True).encode()
    tmp = path.with_name(f".{path.name}.{os.getpid()}.new")
    with tmp.open("wb") as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
    for attempt in range(5):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:  # Concurrent status reader on Windows.
            if attempt == 4:
                raise
            time.sleep(.05)


def atomic_torch(path: Path, value):
    """Commit a torch checkpoint atomically after content flush."""
    import torch
    tmp=path.with_name(f".{path.name}.{os.getpid()}.partial")
    with tmp.open('wb') as f:
        torch.save(value,f);f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def used(root: Path):
    """Conservative 4 KiB accounting. Refuse junctions and links out of scope."""
    def charge(info):
        if (stat.S_ISLNK(info.st_mode) or
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise Pause("unexpected link in managed storage")
        return ((info.st_size + 4095) // 4096 + 1) * 4096

    total = charge(root.lstat())
    pending = [root]
    while pending:
        with os.scandir(pending.pop()) as entries:
            for entry in entries:
                try:
                    info = entry.stat(follow_symlinks=False)
                    total += charge(info)
                    if stat.S_ISDIR(info.st_mode):
                        pending.append(entry.path)
                except FileNotFoundError:
                    pass  # concurrent atomic rename
    return total


def check_capacity(occupied, free, incoming, local):
    if incoming < 0:
        raise ValueError("negative reservation")
    if occupied + incoming > LIMIT or free - incoming < (FREE if local else 0):
        raise Pause(f"disk guard: occupied={occupied} free={free} incoming={incoming}")


class Guard:
    def __init__(self, root):
        self.root = Path(root)
        self.last_check = self.last_beat = self.scan = float("-inf")
        self.rights_sha256 = None
        self.rights_stamp = None

    def bind_rights(self, expected):
        if not expected:
            raise ValueError("missing permission record identity")
        self.rights_sha256 = expected
        self.rights_checked = float("-inf")
        self.check_rights(time.monotonic())

    def check_rights(self, now):
        if self.rights_sha256 is None:
            return
        path = self.root / "rights.json"
        try:
            st = path.stat()
            stamp = st.st_ino, st.st_mtime_ns, st.st_size
            if now - self.rights_checked >= 30 or self.rights_stamp != stamp:
                if digest(path) != self.rights_sha256:
                    raise ValueError("permission record changed")
                self.rights_stamp = stamp
                self.rights_checked = now
        except OSError as exc:
            raise ValueError("permission record unavailable") from exc

    def reserve(self, size):
        if size < 0:
            raise ValueError("negative reservation")
        # Sequential writer. Reuse a conservative running total between scans.
        now = time.monotonic()
        need = int(size) + 8192
        if now - self.scan > 30 or self.occupied + need > LIMIT:
            self.occupied = used(self.root)
            self.scan = now
        check_capacity(self.occupied, shutil.disk_usage(self.root).free, need, os.name == "nt")
        self.occupied += need

    def check(self):
        now = time.monotonic()
        if now - self.last_check < .5:
            return
        self.last_check = now
        self.check_rights(now)
        cmd = read(self.root / "control.json", "run")
        if cmd != "run":
            raise Pause(cmd)
        if os.name == "nt":
            monitor = read(self.root / "monitor.json", {})
            token = os.getenv("HB_MONITOR")
            if not token or monitor.get("token") != token or abs(time.time() - monitor["at"]) > 60:
                raise Pause("supervisor missing or stale")
            if monitor.get("pause"):
                raise Pause(monitor["pause"])

    def progress(self, step, **metrics):
        now = time.monotonic()
        if now - self.last_beat >= 5:
            atomic(self.root / "heartbeat.json", dict(step=step, at=time.time(), **metrics))
            self.last_beat = now
