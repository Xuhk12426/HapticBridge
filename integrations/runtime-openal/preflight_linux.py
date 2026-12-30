#!/usr/bin/env python3
"""Read-only structural preflight for the experimental private Linux adapter.
Never launches the game, installs a library, or clears an activation gate.
The known Dust Racing teardown failure prevents automatic activation regardless
of the outcome. No ldd: readelf inspects files without executing them.
"""
from __future__ import annotations
import argparse
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

# Exact locally built v3 binary measured in the runtime integration matrix.
# The hash is an evidence binding, not a product signature or approval.
MEASURED_V3 = "04c7460325ccf7860dd443a4345d7f4908541d4fbbc2f154051d5c9a6f09daec"
LIB = "libopenal.so.1.25.2"
SONAME = "libopenal.so.1"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def ordinary_file(path: Path, maximum: int) -> None:
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= maximum, f"Not a bounded ordinary file: {path.name}")
    require(not info.st_mode & (stat.S_ISUID | stat.S_ISGID), "Privileged executable/library not supported")
    require(not info.st_mode & 0o022, "Group/world writable executable/library not supported")
    try:
        capabilities = os.getxattr(path, "security.capability", follow_symlinks=False)
        require(not capabilities, "Executable file capabilities not supported")
    except OSError as e:
        if e.errno not in (errno.ENODATA, errno.ENOTSUP):
            raise


def digest(path: Path) -> str:
    with path.open("rb") as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
        return h.hexdigest()


def readelf(path: Path) -> tuple[set[str], str | None, bool, str]:
    cp = subprocess.run(["/usr/bin/readelf", "-W", "-h", "-d", str(path)],
                        text=True, check=True, capture_output=True, timeout=10,
                        env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})
    h = cp.stdout
    require(re.search(r"Class:\s+ELF64\b", h) and
            re.search(r"Data:\s+2's complement, little endian", h) and
            re.search(r"Machine:\s+Advanced Micro Devices X86-64", h),
            "Only observed ELF x64 evidence shape supported")
    require("Dynamic section at offset" in h, "No dynamic section")
    require(not cp.stderr, "readelf reported warnings")
    elf_type = re.search(r"Type:\s+(\S+)", h)
    sonames = re.findall(r"\(SONAME\).*?\[([^\]]+)\]", h)
    require(len(sonames) <= 1 and elf_type, "Ambiguous ELF metadata")
    needed = set(re.findall(r"\(NEEDED\).*?\[([^\]]+)\]", h))
    return needed, sonames[0] if sonames else None, bool(re.search(r"\((?:RPATH|RUNPATH)\)", h)), elf_type[1]


def check(game: Path, private: Path, environment: dict[str, str]) -> dict:
    require(sys.platform == "linux", "Linux qualification only; Windows activation unverified")
    require(not any(k.startswith("LD_") or k == "HB_OPENAL_RUNTIME_FEED" for k in environment),
            "Inherited dynamic-loader/feed overrides are not supported")
    require(game.is_absolute() and private.is_absolute(), "Use explicit absolute paths")
    require(game.resolve(strict=True) == game and private.resolve(strict=True) == private,
            "Noncanonical/symlink paths are not supported")
    ordinary_file(game, 128 * 1024 * 1024)
    require(game.stat().st_mode & 0o111, "Game is not executable")
    info = private.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077,
            "Adapter directory must be private to the current user (mode 0700)")
    require(private != game.parent and private not in game.parents and game.parent not in private.parents,
            "Use a separate private library directory, not the game installation")
    require(set(p.name for p in private.iterdir()) == {LIB, SONAME},
            "Private directory must contain only the measured library and exact SONAME alias")
    library = private / LIB
    ordinary_file(library, 16 * 1024 * 1024)
    require((private / SONAME).is_symlink() and os.readlink(private / SONAME) == LIB,
            "SONAME alias must be the exact local relative symlink")
    require(digest(library) == MEASURED_V3, "Library is not the measured v3 hash")
    needed, _, rpath, game_type = readelf(game)
    require(game_type in {"DYN", "EXEC"} and SONAME in needed,
            "No direct exact OpenAL SONAME import")
    require(not rpath and not any("/" in item for item in needed),
            "RPATH/RUNPATH or absolute dependencies require independent analysis")
    _, soname, lib_rpath, lib_type = readelf(library)
    require(lib_type == "DYN" and soname == SONAME and not lib_rpath,
            "Unexpected private library ELF metadata")
    return {"structuralPreflightPassed": True, "activationAllowed": False,
            "gameSha256": digest(game), "adapterSha256": MEASURED_V3,
            "directOpenALDependency": SONAME, "architecture": "ELF x64",
            "reason": "Partial acquisition only; unresolved Dust teardown failure and runtime loading not verified by preflight."}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--game", type=Path, required=True)
    p.add_argument("--private", type=Path, required=True)
    a = p.parse_args()
    try:
        print(json.dumps(check(a.game, a.private, dict(os.environ)), indent=2))
        return 0
    except (ValueError, OSError, subprocess.SubprocessError) as e:
        print(json.dumps({"structuralPreflightPassed": False, "activationAllowed": False,
                          "reason": str(e)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
