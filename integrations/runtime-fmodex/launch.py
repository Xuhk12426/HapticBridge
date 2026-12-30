"""Explicit, fail-closed qualification launcher for exact public FMOD Ex ABI."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess

RUNTIME_HASH="b8154736a0c2420f5d7555276e2e1882c6e67364bf5c203df8910192aef81aa1"
NEEDED="libfmodex64.so"
REQUIRED={"FMOD_System_Init","FMOD_System_PlaySound","FMOD_System_Update","FMOD_System_Close","FMOD_System_Release"}

def digest(file):
    with file.open("rb") as stream:return hashlib.file_digest(stream,"sha256").hexdigest()

def inspect(exe,runtime):
    if not exe.is_file() or exe.is_symlink() or not runtime.is_file() or runtime.is_symlink() or runtime.name!=NEEDED:
        raise ValueError("Exact plain executable and runtime files required")
    if not runtime.resolve().is_relative_to(exe.parent.resolve()):
        raise ValueError("Runtime must be part of the authorized private game installation")
    def tool(*args):
        return subprocess.run(args,check=True,text=True,capture_output=True,timeout=10).stdout
    for path in (exe,runtime):
        header=tool("readelf","-h",str(path))
        if "Advanced Micro Devices X86-64" not in header or "ELF64" not in header:
            raise ValueError("Only ELF x64 is currently supported")
    dynamic=tool("readelf","-d",str(exe))
    needed=re.findall(r"Shared library: \[([^\]]+)\]",dynamic)
    if NEEDED not in needed or any("fmod" in x.lower() and x!=NEEDED for x in needed) or "(RPATH)" in dynamic:
        raise ValueError("Game does not declare the exact FMOD Ex runtime, or has conflicting dependencies/loader precedence")
    symbols=tool("objdump","-T",str(exe))
    imports={line.split()[-1] for line in symbols.splitlines() if "*UND*" in line}
    if not REQUIRED.issubset(imports):raise ValueError("Required public FMOD Ex C entry points are not all imported")
    if digest(runtime)!=RUNTIME_HASH:raise ValueError("Unqualified runtime binary digest")
    return {"architecture":"ELF x64","runtimeVersion":"4.44.27 candidate","runtimeSHA256":RUNTIME_HASH,
            "directImports":sorted(REQUIRED),"automaticIntegrationVerified":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--game",type=Path,required=True)
    p.add_argument("--runtime",type=Path,required=True)
    p.add_argument("--adapter",type=Path)
    p.add_argument("--adapter-sha256")
    p.add_argument("--feed",type=Path)
    p.add_argument("--authorized-offline",action="store_true")
    p.add_argument("game_args",nargs=argparse.REMAINDER)
    a=p.parse_args()
    try:
        game=a.game.absolute();runtime=a.runtime.absolute();print(inspect(game,runtime),flush=True)
        if not a.authorized_offline:return
        if not a.adapter or not a.feed or not a.adapter_sha256:raise ValueError("Explicit adapter, digest and private fresh feed required")
        adapter=a.adapter.absolute();feed=a.feed.absolute()
        if not adapter.is_file() or adapter.is_symlink() or digest(adapter)!=a.adapter_sha256.lower():raise ValueError("Adapter digest mismatch")
        if feed.exists() or feed.is_symlink() or not feed.parent.is_dir() or feed.parent.is_symlink() or feed.resolve().is_relative_to(game.parent.resolve()):
            raise ValueError("Feed must have a fresh target in a separate private directory")
        if any(k in os.environ for k in ("LD_PRELOAD","LD_AUDIT","LD_LIBRARY_PATH")):
            raise ValueError("Conflicting preexisting loader configuration; no launch")
        env=os.environ.copy();env.update(LD_PRELOAD=str(adapter),LD_LIBRARY_PATH=str(runtime.parent),HB_FMODEX_RUNTIME_FEED=str(feed))
        args=a.game_args[1:] if a.game_args and a.game_args[0]=="--" else a.game_args
        raise SystemExit(subprocess.run([str(game),*args],cwd=game.parent,env=env,check=False).returncode)
    except (ValueError,OSError,subprocess.SubprocessError) as e:p.error(str(e))
if __name__=="__main__":main()
