#!/usr/bin/env python3
"""Compare pre-cleanup and post-cleanup *actual* deterministic renderer binaries.
No model, asset, music, or waveform listening output is downloaded. Requires two
independently built NeuralLab DLLs with the existing reference/observe/replay CLI.
"""
import argparse
import array
import hashlib
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

def fixture(path):
    values = array.array("h")
    # Four seconds of continuous/segmented diagnostic input, mixed tones are signal-test inputs only.
    for i in range(240*800):
        b = i//240
        t = i/48000
        l = 0 if b%13 in (0,1) else int(14000*math.sin(math.tau*(70 if b<100 else 340)*t))
        r = 0 if b%17 in (0,1) else int(9000*math.sin(math.tau*(9000 if b>=200 else 145)*t+.7))
        values.extend((l,r))
    if sys.byteorder != "little":
        values.byteswap()
    path.write_bytes(values.tobytes())

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def run(dll,*args):
    subprocess.run([os.environ.get("HB_DOTNET","dotnet"),str(dll),*map(str,args)],check=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("before",type=Path)
    p.add_argument("after",type=Path)
    a=p.parse_args()
    before,after=a.before.resolve(strict=True),a.after.resolve(strict=True)
    if before == after or sha(before)==sha(after):
        raise SystemExit("Expected distinct pre/post-build renderer assemblies")
    profile=Path(__file__).with_name("static.json")
    with tempfile.TemporaryDirectory(prefix="hb-neural-parity-") as td:
        root=Path(td)
        src=root/"private-generated.raw"
        fixture(src)
        source_hash=sha(src)
        for mode in ("reference","reference-clips","reference-profile-clips","semantic-reference"):
            old=root/(mode+"-old.raw");new=root/(mode+"-new.raw")
            run(before,mode,src,old,profile);run(after,mode,src,new,profile)
            if old.read_bytes()!=new.read_bytes():
                raise SystemExit("FAIL "+mode)
            if old.stat().st_size!=src.stat().st_size or not any(old.read_bytes()):
                raise SystemExit("Invalid nonzero control for "+mode)
            print("PASS byte-identical",mode,sha(old))
        for observe,render in (("tactile-observe","tactile-render"),("semantic-observe","semantic-render")):
            old_ev=root/(observe+"-old.raw");new_ev=root/(observe+"-new.raw")
            run(before,observe,src,old_ev,profile)
            run(after,observe,src,new_ev,profile)
            if old_ev.read_bytes()!=new_ev.read_bytes() or old_ev.stat().st_size!=800*128*8:
                raise SystemExit("FAIL "+observe+" parity")
            print("PASS byte-identical",observe,sha(old_ev))
            old=root/(render+"-old.raw");new=root/(render+"-new.raw")
            run(before,render,old_ev,"-",old,profile)
            run(after,render,new_ev,"-",new,profile)
            if old.read_bytes()!=new.read_bytes() or old.stat().st_size!=src.stat().st_size or not any(old.read_bytes()):
                raise SystemExit("FAIL "+render+" parity")
            print("PASS byte-identical",render,sha(old))
        if sha(src)!=source_hash:
            raise SystemExit("FAIL listening input mutation")
        run(after,"tactile-alias-check");run(after,"renderer-check")
        print("PASS untouched generated input",source_hash)

if __name__=="__main__":
    main()
