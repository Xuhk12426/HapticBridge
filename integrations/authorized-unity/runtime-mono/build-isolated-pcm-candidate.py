"""Compile-only, opt-in isolated clip PCM research observer. No installation or production package."""
import argparse
import importlib.util
from pathlib import Path
import subprocess

here=Path(__file__).resolve().parent
p=argparse.ArgumentParser(description=__doc__)
p.add_argument("player",type=Path)
p.add_argument("output",type=Path)
p.add_argument("--compiler",type=Path,required=True)
p.add_argument("--authorized-offline-copy",action="store_true",required=True)
args=p.parse_args()
spec=importlib.util.spec_from_file_location("local_setup",here/"setup.py")
setup=importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)
_,refs,_=setup.inspect(args.player.resolve(strict=True))
args.output.mkdir(parents=True,exist_ok=False)
plugin=args.output.resolve()/"HapticBridge.Mono.dll"
subprocess.run([str(args.compiler.resolve(strict=True)),"-target:library","-nostdlib","-deterministic+",
                "-define:HB_EXPERIMENTAL_AUTHORED_METADATA;HB_EXPERIMENTAL_ISOLATED_PCM","-out:"+str(plugin),
                *("-r:"+str(r) for r in refs),
                *map(str,[here/"MonoObserver.cs",here/"AuthoredClipObserver.cs",here/"AuthoredClipRelation.cs",
                          here/"AuthoredClipClaims.cs",here/"AuthoredCallsiteSampling.cs",here/"SharedSourceTracker.cs",here/"IsolatedClipPcm.cs",
                          here.parent/"LegacyEffectFeed.cs",here.parent/"UnityAudioFeed.cs",here.parent/"UnityClipFeed.cs"])],check=True)
print("Research compile only; no installation or package registration.")
