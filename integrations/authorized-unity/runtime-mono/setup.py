"""Check a private player copy, or build and add the opt-in Mono observer."""
import argparse
import hashlib
import json
import stat
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
PLUGIN = "BepInEx/plugins/HapticBridge.Mono.dll"
MANIFEST = "hapticbridge.effects.json"
RECEIPT = "hapticbridge.runtime-mono.install.json"


def plain(root, path, missing=False):
    """Reject symlinks and Windows reparse points in the installation scope."""
    path.relative_to(root)
    for item in [root, *reversed(path.parents[:len(path.relative_to(root).parts)-1]), path]:
        try:
            entry = item.lstat()
        except FileNotFoundError:
            if missing:
                continue
            raise
        if item.is_symlink() or getattr(entry, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024):
            raise ValueError("Linked/reparse path is not an approved installation target")
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("Path escapes game directory")


def digest(path):
    if path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError("Owned file exceeds bounded receipt size")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def remove(root):
    receipt=root / RECEIPT
    plain(root, receipt)
    if receipt.stat().st_size > 4096:
        raise ValueError("Invalid installation receipt")
    saved=json.loads(receipt.read_text(encoding="utf-8"))
    if not isinstance(saved,dict) or set(saved)!={PLUGIN,MANIFEST}:
        raise ValueError("Invalid installation receipt")
    existing=[]
    for name in (PLUGIN, MANIFEST):
        path=root / name
        plain(root,path,missing=True)
        if not path.exists():
            continue # interrupted earlier uninstall, safe to finish
        if not path.is_file() or digest(path)!=saved[name]:
            raise ValueError("Owned file changed; refusing to remove it")
        existing.append(path)
    for path in reversed(existing):
        path.unlink()
    receipt.unlink()



def inspect(player):
    root = player.parent
    plain(root,player)
    data = root / (player.stem + "_Data")
    if not player.is_file() or player.suffix.lower() not in (".exe", ".x86_64"):
        raise ValueError("Select the Unity executable")
    if any(p.exists() for p in (root / "GameAssembly.dll", root / "GameAssembly.so",
                                data / "il2cpp_data", data / "Native/GameAssembly.so")):
        raise ValueError("IL2CPP or mixed layout unsupported")
    plain(root,data / "globalgamemanagers")
    with (data / "globalgamemanagers").open("rb") as stream:
        header = stream.read(80)
    offset = {21: 20, 22: 48}.get(int.from_bytes(header[8:12], "big"))
    if not offset:
        raise ValueError("Unsupported serialized Unity player")
    version = header[offset:].split(b"\0", 1)[0].decode("ascii")
    if version not in ("2019.4.40f1", "2022.3.5f1"):
        raise ValueError(f"Unsupported Unity {version!r}")
    runtime = ("mono-2.0-bdwgc.dll" if player.suffix.lower() == ".exe"
               else "libmonobdwgc-2.0.so")
    managed = data / "Managed"
    refs = [managed / (name + ".dll") for name in
            ("mscorlib", "netstandard", "System", "System.Core", "UnityEngine",
             "UnityEngine.AudioModule", "UnityEngine.CoreModule")]
    refs.extend(root / "BepInEx/core" / name for name in ("BepInEx.dll", "0Harmony.dll"))
    loader_files = ["winhttp.dll", "doorstop_config.ini"] if player.suffix.lower()==".exe" else ["libdoorstop.so","run_bepinex.sh"]
    for path in [data / "MonoBleedingEdge/x86_64" / runtime, *refs, *(root / name for name in loader_files)]:
        plain(root,path)
        if not path.is_file():
            raise ValueError(f"Required Mono/BepInEx file missing: {path.name}")
    return version, refs, loader_files


def install(root, version, refs, compiler, loader_files):
    plugin = root / PLUGIN
    manifest = root / MANIFEST
    receipt = root / RECEIPT
    for target in (plugin,manifest,receipt):
        plain(root,target,missing=True)
    if plugin.exists() or manifest.exists() or receipt.exists():
        raise ValueError("Expected unused local plugin and descriptor paths")
    descriptor = dict(Version=1, Adapter="Generic", IntegrationKind="ReusableRuntime", CompleteEffects=False, Effects=[],
                      EngineVersion="Unity Mono " + version, MiddlewareVersion="Unity AudioSource",
                      AdapterAssets=[PLUGIN, "BepInEx/core/BepInEx.dll", "BepInEx/core/0Harmony.dll", *loader_files])
    with tempfile.TemporaryDirectory() as tmp:
        dll = Path(tmp) / plugin.name
        subprocess.run([compiler, "-target:library", "-nostdlib", "-out:" + str(dll),
                        *("-r:" + str(ref) for ref in refs),
                        HERE / "MonoObserver.cs", HERE / "SharedSourceTracker.cs", HERE / "RuntimeNextLaunchClient.cs", HERE.parent / "LegacyEffectFeed.cs",
                        HERE.parent / "UnityAudioFeed.cs", HERE.parent / "UnityClipFeed.cs"], check=True)
        plugin.parent.mkdir(exist_ok=True)
        created = []
        try:
            with plugin.open("xb") as dest:
                created.append(plugin)
                with dll.open("rb") as source:
                    shutil.copyfileobj(source, dest)
            with manifest.open("x", encoding="utf8") as dest:
                created.append(manifest)
                json.dump(descriptor, dest, indent=2)
            with receipt.open("x",encoding="utf8") as dest:
                created.append(receipt)
                json.dump({PLUGIN:digest(plugin),MANIFEST:digest(manifest)},dest,indent=2)
        except BaseException:
            for path in created:
                path.unlink()
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("player", type=Path)
    actions=parser.add_mutually_exclusive_group()
    actions.add_argument("--install-authorized-offline", action="store_true")
    actions.add_argument("--remove-authorized-offline", action="store_true")
    parser.add_argument("--compiler", default="mcs")
    args = parser.parse_args()
    exe = args.player.absolute()
    try:
        if args.remove_authorized_offline:
            remove(exe.parent)
            print("Removed only receipt-verified adapter files.")
            raise SystemExit(0)
        version, refs, loader_files = inspect(exe)
        print("Unity Mono", version, "candidate layout only. Gameplay unverified.")
        if args.install_authorized_offline:
            install(exe.parent, version, refs, args.compiler, loader_files)
            print("Installed. Activation requires a fresh HB_GENERIC_EVENT_FEED at launch.")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
