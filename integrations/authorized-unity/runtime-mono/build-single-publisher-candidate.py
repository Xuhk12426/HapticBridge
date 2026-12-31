"""Compile two private matched-workload Unity observers; no package or activation.

Both builds use identical source/reference inputs and diagnostics. The second
only defines the experimental single-publisher switch. Use authorized exact
stock runtime references; never copy the research DLL into a production pin.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

here = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("player", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--compiler", type=Path, required=True)
parser.add_argument("--authorized-offline-copy", action="store_true", required=True)
args = parser.parse_args()
spec = importlib.util.spec_from_file_location("local_setup", here / "setup.py")
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)
version, refs, _ = setup.inspect(args.player.resolve(strict=True))
args.output.mkdir(parents=True, exist_ok=False)
receipt = {"unity": version, "researchOnly": True, "builds": {}}
sources = [here / "MonoObserver.cs", here / "SharedSourceTracker.cs",
           here.parent / "LegacyEffectFeed.cs", here.parent / "UnityAudioFeed.cs", here.parent / "UnityClipFeed.cs"]
def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()
receipt["sources"] = {str(path.relative_to(here.parent)): digest(path) for path in sources}
receipt["references"] = {path.name: digest(path) for path in refs}
for name, switches in [("ordinary", []), ("spsc", ["-define:HB_EXPERIMENTAL_SINGLE_PUBLISHER"])]:
    out = args.output.resolve() / name
    out.mkdir()
    plugin = out / "HapticBridge.Mono.dll"
    subprocess.run([str(args.compiler.resolve(strict=True)), "-target:library", "-nostdlib", "-deterministic+",
                    *switches, "-out:" + str(plugin), *("-r:" + str(r) for r in refs),
                    *map(str, sources)], check=True)
    receipt["builds"][name] = {"sha256": digest(plugin), "defines": switches}
(args.output / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
print("Private compile-only paired observer receipt; no installation or production package.")
