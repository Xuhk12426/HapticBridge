#!/usr/bin/env python3
"""Compare pre-cleanup and post-cleanup *actual* deterministic renderer binaries.
No model, asset, music, or waveform listening output is downloaded. Requires two distinct, exact, clean source worktrees. Independently rebuilds
NeuralLab in both trees, then compares the actual adjacent Core assemblies.
"""
import argparse
import array
import hashlib
import math
import os
import re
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

def git(tree,*args):
    return subprocess.check_output(["git","-C",str(tree),*args],text=True).strip()

def verify_checkout(tree,commit):
    tree=tree.resolve(strict=True)
    if not re.fullmatch(r"[0-9a-f]{40}",commit):
        raise ValueError("Expected the full exact source commit SHA")
    if Path(git(tree,"rev-parse","--show-toplevel")).resolve()!=tree:
        raise ValueError("Expected exact source worktree root")
    if git(tree,"rev-parse","HEAD")!=commit:
        raise ValueError("Source commit mismatch: "+str(tree))
    if git(tree,"status","--porcelain","--untracked-files=all"):
        raise ValueError("Source worktree must be clean: "+str(tree))
    return tree,git(tree,"rev-parse","HEAD^{tree}")

def rebuild(tree,commit):
    tree,git_tree=verify_checkout(tree,commit)
    cmd=[os.environ.get("HB_DOTNET","dotnet"),"build","-c","Release","-m:1",
         "--no-incremental","-t:Rebuild",str(tree/"tests/NeuralLab/NeuralLab.csproj")]
    print("BUILD",commit,git_tree,repr(cmd),flush=True)
    subprocess.run(cmd,cwd=tree,check=True)
    if verify_checkout(tree,commit)!=(tree,git_tree):
        raise ValueError("Source changed while building")
    return tree/"tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll"

def validate_artifacts(before,after):
    before,after=before.resolve(strict=True),after.resolve(strict=True)
    # Both managed entrypoint and actual Core implementation must differ.
    # Different CLI bytes by themselves would permit replaying the same Core twice.
    old_core=before.with_name("HapticBridge.Core.dll").resolve(strict=True)
    new_core=after.with_name("HapticBridge.Core.dll").resolve(strict=True)
    if old_core.parent!=before.parent or new_core.parent!=after.parent:
        raise ValueError("Core assembly must be physically adjacent to its CLI")
    identities={"baseline":{"cli_sha256":sha(before),"core_sha256":sha(old_core)},
                "candidate":{"cli_sha256":sha(after),"core_sha256":sha(new_core)}}
    if before==after or identities["baseline"]["cli_sha256"]==identities["candidate"]["cli_sha256"]:
        raise ValueError("Expected distinct pre/post-build NeuralLab assemblies")
    if old_core==new_core or identities["baseline"]["core_sha256"]==identities["candidate"]["core_sha256"]:
        raise ValueError("Expected distinct adjacent pre/post-build HapticBridge.Core assemblies")
    for label,entry in identities.items():
        print("ASSEMBLIES",label,"NeuralLab SHA256",entry["cli_sha256"],"Core SHA256",entry["core_sha256"])
    return before,after

def check_guard_redistribution(before,after,root):
    """Adversarial donors and recipients: adjacent and whole-bank must diverge."""
    observed=array.array("d",[0.0]*(2*128))
    predicted=array.array("d",observed)
    # Broad-band, left-only measured energy. Frame 0 has an adjacent donor;
    # frame 1 has only a far donor. Right side stays exactly zero.
    for frame,(levels,wants) in enumerate((((.1,.9,.2,.1),(.4,.1,.4,.1)),
                                           ((.9,.1,.1,.1),(.1,.1,.1,.6)))):
        for band,(level,want) in enumerate(zip(levels,wants)):
            offset=frame*128+band*7
            observed[offset]=level;predicted[offset]=want
            observed[offset+4]=predicted[offset+4]=-1
    src=root/"distribution-observed.raw";pred=root/"distribution-predicted.raw"
    for path,values in ((src,observed),(pred,predicted)):
        if sys.byteorder!="little": values.byteswap()
        path.write_bytes(values.tobytes())
    results={}
    for bound in ("per-band","bank","adjacent"):
        old=root/("distribution-"+bound+"-old.raw")
        new=root/("distribution-"+bound+"-new.raw")
        run(before,"tactile-bound",pred,src,old,bound);run(after,"tactile-bound",pred,src,new,bound)
        if old.read_bytes()!=new.read_bytes() or old.stat().st_size!=2*128*8:
            raise SystemExit("FAIL adversarial guard "+bound)
        result=array.array("d")
        result.frombytes(new.read_bytes())
        if sys.byteorder!="little": result.byteswap()
        results[bound]=result
        print("PASS byte-identical adversarial guard",bound,sha(old))
    # Ensure this test actually distinguishes the guards rather than executing
    # three names with equivalent all-deficit evidence.
    def expect(mode,frame,band,level):
        actual=results[mode][frame*128+band*7]
        if not math.isclose(actual,level,abs_tol=1e-10):
            raise SystemExit(f"FAIL {mode} frame {frame} band {band}: {actual} != {level}")
    expect("per-band",0,0,.1);expect("adjacent",0,0,.4)
    expect("per-band",1,3,.1);expect("adjacent",1,3,.1);expect("bank",1,3,.6)
    if any(results[mode][frame*128+7*band+1]!=0 for mode in results for frame in range(2) for band in range(18)):
        raise SystemExit("FAIL guard invented right-hand evidence")
    print("PASS adversarial guard discriminates per-band/adjacent/nonlocal whole-bank and no cross-grip")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--before-tree",type=Path,required=True)
    p.add_argument("--before-commit",required=True)
    p.add_argument("--after-tree",type=Path,required=True)
    p.add_argument("--after-commit",required=True)
    a=p.parse_args()
    old_tree,old_git_tree=verify_checkout(a.before_tree,a.before_commit)
    new_tree,new_git_tree=verify_checkout(a.after_tree,a.after_commit)
    if old_tree==new_tree or a.before_commit==a.after_commit or old_git_tree==new_git_tree:
        raise SystemExit("Expected distinct clean source worktrees, commits and trees")
    before,after=validate_artifacts(rebuild(old_tree,a.before_commit),rebuild(new_tree,a.after_commit))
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
            # Disturb the evidence with over-budget, but finite, predictions.
            # The clamp remains the actual implementation, never the oracle.
            pred=root/"bounded-prediction.raw"
            values=array.array("d")
            values.frombytes(old_ev.read_bytes())
            if sys.byteorder!="little":
                values.byteswap()
            for frame in range(800):
                for band in range(18):
                    index=frame*128+band*7
                    for field in range(4): values[index+field]=min(1.9,values[index+field]*1.5+.002)
                    values[index+6]=min(2.9,values[index+6]*1.5+.002)
            if sys.byteorder!="little":
                values.byteswap()
            pred.write_bytes(values.tobytes())
            for bound in ("per-band","bank","adjacent"):
                old_bound=root/(observe+"-"+bound+"-old.raw")
                new_bound=root/(observe+"-"+bound+"-new.raw")
                run(before,"tactile-bound",pred,old_ev,old_bound,bound)
                run(after,"tactile-bound",pred,new_ev,new_bound,bound)
                if old_bound.read_bytes()!=new_bound.read_bytes() or old_bound.stat().st_size!=old_ev.stat().st_size:
                    raise SystemExit("FAIL "+observe+" "+bound+" guard parity")
                print("PASS byte-identical",observe,bound,"guard",sha(old_bound))
            old=root/(render+"-old.raw");new=root/(render+"-new.raw")
            run(before,render,old_ev,"-",old,profile)
            run(after,render,new_ev,"-",new,profile)
            if old.read_bytes()!=new.read_bytes() or old.stat().st_size!=src.stat().st_size or not any(old.read_bytes()):
                raise SystemExit("FAIL "+render+" parity")
            print("PASS byte-identical",render,sha(old))
        if sha(src)!=source_hash:
            raise SystemExit("FAIL listening input mutation")
        check_guard_redistribution(before,after,root)
        run(after,"tactile-alias-check");run(after,"renderer-check")
        print("PASS untouched generated input",source_hash)

if __name__=="__main__":
    main()
