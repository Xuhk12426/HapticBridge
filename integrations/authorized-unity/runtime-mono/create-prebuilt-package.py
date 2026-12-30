"""Pack a locally authorized HapticBridge.Mono.dll, not the game's/vendor's binaries."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

p=argparse.ArgumentParser(description=__doc__)
p.add_argument("plugin",type=Path)
p.add_argument("output",type=Path)
p.add_argument("--unity",required=True,choices=["2019.4.40f1","2022.3.5f1"])
p.add_argument("--architecture",required=True,choices=["ELF x64","Windows x64"])
args=p.parse_args()
if args.plugin.name!="HapticBridge.Mono.dll" or args.plugin.is_symlink() or not args.plugin.is_file() or not 0<args.plugin.stat().st_size<=2*1024*1024:
    p.error("Use the correct prebuilt observer assembly, compiled with the exact HapticBridge.Mono.dll basename.")
if args.output.exists() or args.output.is_symlink():
    p.error("Select a fresh artifact path.")
plugin=args.plugin.read_bytes()
digest=hashlib.sha256(plugin).hexdigest().upper()
manifest={"Version":1,"Adapter":"Generic","EngineVersion":"Unity Mono "+args.unity,
          "Architecture":args.architecture,"PluginSha256":digest}
with zipfile.ZipFile(args.output,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
    for name,data in [("manifest.json",json.dumps(manifest,separators=(",",":")).encode()),("HapticBridge.Mono.dll",plugin)]:
        entry=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
        entry.compress_type=zipfile.ZIP_DEFLATED
        entry.external_attr=0o100644<<16
        archive.writestr(entry,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
print("Archive SHA256:",hashlib.sha256(args.output.read_bytes()).hexdigest().upper())
print("Plugin SHA256:",digest)
print("Integrity only; package still requires explicit authorized installation and runtime qualification.")
