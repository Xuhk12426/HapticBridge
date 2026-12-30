"""Build private HapticBridge-owned candidate against exact authorized local Unity/BepInEx references.

Linux managed references are useful for source/installer tests only; native Windows
runtime qualification still requires the actual installed Windows references/layout.
No proprietary assemblies are copied into the output package.
"""
import argparse
import importlib.util
from pathlib import Path
import subprocess
import sys

here=Path(__file__).resolve().parent
p=argparse.ArgumentParser(description=__doc__)
p.add_argument("player",type=Path)
p.add_argument("output",type=Path)
p.add_argument("--compiler",type=Path,required=True)
p.add_argument("--portable-fixture-archive",action="store_true")
args=p.parse_args()
spec=importlib.util.spec_from_file_location("local_setup",here/"setup.py")
setup=importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)
version, refs, _=setup.inspect(args.player.resolve(strict=True))
args.output.mkdir(parents=True,exist_ok=False)
plugin=args.output.resolve()/"HapticBridge.Mono.dll"
subprocess.run([str(args.compiler.resolve(strict=True)),"-target:library","-nostdlib","-deterministic+",
                "-define:HB_EXPERIMENTAL_NEXT_LAUNCH","-out:"+str(plugin),
                *("-r:"+str(r) for r in refs),
                *map(str,[here/"MonoObserver.cs",here/"SharedSourceTracker.cs",here/"RuntimeNextLaunchClient.cs",
                          here.parent/"LegacyEffectFeed.cs",here.parent/"UnityAudioFeed.cs",here.parent/"UnityClipFeed.cs"])],check=True)
def pack(label, architecture):
    archive=args.output.resolve()/f"HapticBridge.Mono-{version}-{label}-x64-next-launch-candidate.zip"
    subprocess.run([sys.executable,str(here/"create-prebuilt-package.py"),str(plugin),str(archive),
                    "--unity",version,"--architecture",architecture],check=True)
pack("windows","Windows x64")
if args.portable_fixture_archive: pack("linux-installer-fixture","ELF x64")
