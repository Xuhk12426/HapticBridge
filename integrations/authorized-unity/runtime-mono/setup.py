"""Check a private player copy, or build and add the opt-in Mono observer."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
PLUGIN = "BepInEx/plugins/HapticBridge.Mono.dll"


def inspect(player):
    root = player.parent
    data = root / (player.stem + "_Data")
    if not player.is_file() or player.suffix.lower() not in (".exe", ".x86_64"):
        raise ValueError("Select the Unity executable")
    if any(p.exists() for p in (root / "GameAssembly.dll", root / "GameAssembly.so",
                                data / "il2cpp_data", data / "Native/GameAssembly.so")):
        raise ValueError("IL2CPP or mixed layout unsupported")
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
    for path in [data / "MonoBleedingEdge/x86_64" / runtime, *refs]:
        if not path.is_file():
            raise ValueError(f"Required Mono/BepInEx file missing: {path.name}")
    return version, refs


def install(root, version, refs, compiler):
    plugin = root / PLUGIN
    manifest = root / "hapticbridge.effects.json"
    if plugin.exists() or manifest.exists() or not plugin.resolve().is_relative_to(root):
        raise ValueError("Expected unused local plugin and descriptor paths")
    descriptor = dict(Version=1, Adapter="Generic", IntegrationKind="ReusableRuntime", CompleteEffects=False, Effects=[],
                      EngineVersion="Unity Mono " + version, MiddlewareVersion="Unity AudioSource",
                      AdapterAssets=[PLUGIN, "BepInEx/core/BepInEx.dll", "BepInEx/core/0Harmony.dll"])
    with tempfile.TemporaryDirectory() as tmp:
        dll = Path(tmp) / plugin.name
        subprocess.run([compiler, "-target:library", "-nostdlib", "-out:" + str(dll),
                        *("-r:" + str(ref) for ref in refs),
                        HERE / "MonoObserver.cs", HERE.parent / "LegacyEffectFeed.cs",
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
        except BaseException:
            for path in created:
                path.unlink()
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("player", type=Path)
    parser.add_argument("--install-authorized-offline", action="store_true")
    parser.add_argument("--compiler", default="mcs")
    args = parser.parse_args()
    exe = args.player.resolve()
    try:
        version, refs = inspect(exe)
        print("Unity Mono", version, "candidate layout only. Gameplay unverified.")
        if args.install_authorized_offline:
            install(exe.parent, version, refs, args.compiler)
            print("Installed. Activation requires a fresh HB_GENERIC_EVENT_FEED at launch.")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
