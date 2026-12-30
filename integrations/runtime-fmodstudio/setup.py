"""Install/remove the source-only FMOD Studio observation plugin in an authorized offline Unity Mono game."""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("hb_mono_setup", HERE.parent/"authorized-unity/runtime-mono/setup.py")
mono=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mono)
PLUGIN="BepInEx/plugins/HapticBridge.FmodStudio.dll"
DESCRIPTOR="hapticbridge.effects.json"
RECEIPT="hapticbridge.runtime-fmodstudio.install.json"


def targets(root):
    return {name:root/name for name in (PLUGIN,DESCRIPTOR,RECEIPT)}


def remove(root):
    files=targets(root)
    receipt=files[RECEIPT]
    mono.plain(root,receipt)
    if receipt.stat().st_size>4096:
        raise ValueError("Oversized receipt")
    saved=json.loads(receipt.read_text())
    if not isinstance(saved,dict) or set(saved)!={PLUGIN,DESCRIPTOR}:
        raise ValueError("Invalid receipt")
    existing=[]
    for name in (PLUGIN,DESCRIPTOR):
        path=files[name]
        mono.plain(root,path,missing=True)
        if path.exists():
            if mono.digest(path)!=saved[name]:
                raise ValueError("Owned file changed; refusing removal")
            existing.append(path)
    for path in reversed(existing):
        path.unlink()
    receipt.unlink()


def install(player,bindings,compiler,fft_203):
    root=player.parent
    version, refs, loader=mono.inspect(player)
    managed=root/(player.stem+"_Data")/"Managed"
    bound=[]
    for name in bindings:
        path=managed/name
        if Path(name).name!=name or not name.lower().endswith(".dll"):
            raise ValueError("Specify only filenames of the game's own managed FMOD assembly/assemblies")
        mono.plain(root,path)
        if not path.is_file() or path.stat().st_size>16*1024*1024:
            raise ValueError("Invalid binding assembly")
        bound.append(path)
    files=targets(root)
    for path in files.values():
        mono.plain(root,path,missing=True)
        if path.exists():
            raise ValueError("Conflicting adapter or descriptor; no files changed")
    assets=[PLUGIN,"BepInEx/core/BepInEx.dll","BepInEx/core/0Harmony.dll",*loader,
            *(p.relative_to(root).as_posix() for p in bound)]
    descriptor=dict(Version=1,Adapter="FmodStudio",IntegrationKind="ReusableRuntime",
                    CompleteEffects=False,Effects=[],EngineVersion="Unity Mono "+version,
                    MiddlewareVersion="FMOD Studio exact runtime pending",AdapterAssets=assets)
    with tempfile.TemporaryDirectory() as temp:
        out=Path(temp)/Path(PLUGIN).name
        args=[compiler,"-target:library","-nostdlib","-unsafe","-out:"+str(out)]
        if fft_203:
            args.append("-define:HB_FMOD_203_PLUS")
        args.extend("-r:"+str(ref) for ref in refs+bound)
        args.extend(str(p) for p in [HERE/"RuntimeObserver.cs",HERE/"MonoPlugin.cs",
                   HERE.parent/"authorized-unity/LegacyEffectFeed.cs"])
        subprocess.run(args,check=True)
        files[PLUGIN].parent.mkdir(exist_ok=True)
        created=[]
        try:
            with files[PLUGIN].open("xb") as dest:
                created.append(files[PLUGIN])
                with out.open("rb") as source:
                    shutil.copyfileobj(source,dest)
            with files[DESCRIPTOR].open("x",encoding="utf8") as dest:
                created.append(files[DESCRIPTOR])
                json.dump(descriptor,dest,indent=2)
            with files[RECEIPT].open("x",encoding="utf8") as dest:
                created.append(files[RECEIPT])
                json.dump({name:mono.digest(files[name]) for name in (PLUGIN,DESCRIPTOR)},dest,indent=2)
        except BaseException:
            for path in reversed(created):
                path.unlink()
            raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("player",type=Path)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--install-authorized-offline",action="store_true")
    mode.add_argument("--remove-authorized-offline",action="store_true")
    parser.add_argument("--binding",action="append",default=[])
    parser.add_argument("--compiler",default="mcs")
    parser.add_argument("--fft-203",action="store_true",help="Only with matching 2.03 FFT binding ABI")
    args=parser.parse_args()
    try:
        player=args.player.absolute()
        if args.remove_authorized_offline:
            remove(player.parent)
            print("Removed only adapter files verified by the installation receipt.")
        else:
            if not args.binding or len(args.binding)>4 or len(set(args.binding))!=len(args.binding):
                parser.error("Supply 1-4 distinct matching game-managed FMOD binding filenames.")
            install(player,args.binding,args.compiler,args.fft_203)
            print("Installed candidate; runtime and actual gameplay remain unverified. Activate with a fresh HB_EVENT_FEED path.")
    except (OSError,ValueError,subprocess.CalledProcessError) as error:
        parser.error(str(error))
