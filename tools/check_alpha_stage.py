"""Verify a complete locally signed 2.6.5 maintenance release or modern alpha stage. Never signs or publishes."""
from __future__ import annotations
import argparse
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent / "ArtemisLab"))
from stage_unsigned_android import (ABIS, SIGNER, run, tool, verify_badging,
                                   verify_existing_assets, verify_unsigned_archive)
from package_android_candidate import native, SIGNATURE

def digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def safe_entries(archive: ZipFile, *, case_sensitive: bool=False) -> None:
    names = set()
    for info in archive.infolist():
        name = info.orig_filename
        parts = name.rstrip("/").split("/")
        key=name if case_sensitive else name.casefold()
        if (not name or name.startswith("/") or "\\" in name or
                any(p in ("", ".", "..") or ":" in p for p in parts) or
                stat.S_ISLNK(info.external_attr >> 16) or key in names):
            raise ValueError("Unsafe or duplicate archive entry: " + name)
        names.add(key)

def content(archive: ZipFile) -> dict[str,str]:
    return {info.filename: hashlib.sha256(archive.read(info)).hexdigest()
            for info in archive.infolist() if not SIGNATURE.fullmatch(info.filename)}

def verify_signed_android_content(signed: Path, unsigned: Path, row: dict) -> None:
    if digest(unsigned) != row["sha256"]:
        raise ValueError("Unsigned candidate differs from independent receipt")
    verify_unsigned_archive(unsigned)
    with ZipFile(signed) as final, ZipFile(unsigned) as original:
        # APK entries stay in the case-sensitive Android ZIP and are
        # never extracted on Windows. AAPT legally emits case-distinct paths.
        safe_entries(final,case_sensitive=True);safe_entries(original,case_sensitive=True)
        verify_existing_assets(final);verify_existing_assets(original)
        if native(final) != row["native"] or content(final)!=content(original):
            raise ValueError("Signed Android content differs from verified unsigned candidate")

def verify_pe_version(path: Path, version: str, require_product: bool) -> None:
    env = dict(os.environ, HB_PE_TO_VERIFY=str(path))
    script = "$v=[Diagnostics.FileVersionInfo]::GetVersionInfo($env:HB_PE_TO_VERIFY); " \
             "[pscustomobject]@{file=$v.FileVersion;product=$v.ProductVersion}|ConvertTo-Json -Compress"
    metadata=json.loads(subprocess.check_output(["powershell.exe","-NoProfile","-NonInteractive",
                    "-Command",script], env=env, text=True))
    expected = "2.6.5.6" if version == "2.6.5" else "2.6.5.5" if version == "2.6.5-alpha.5" else "2.6.5.4" if version == "2.6.5-alpha.4" else "2.6.5.3" if version == "2.6.5-alpha.3" else "2.6.5.2" if version == "2.6.5-alpha.2" else version.split("-",1)[0]+".0"
    if (metadata["file"] or "").strip()!=expected or (require_product and (metadata["product"] or "").strip()!=version):
        raise ValueError("PE version metadata mismatch: "+path.name)

def verify(args: argparse.Namespace) -> None:
    if os.name != "nt":
        raise SystemExit("Signed Windows package verification requires native Windows. No release manifest created.")
    root = args.assets.resolve()
    repo = Path(__file__).resolve().parents[1]
    head = run("git", "-C", repo, "rev-parse", "HEAD").strip()
    if head != args.commit or run("git", "-C", repo, "status", "--porcelain").strip():
        raise ValueError("Use a clean checkout of the exact final remote source revision")
    prefix = "HapticBridge-" + args.version
    apk_names = {abi:f"HapticBridge-Mobile-{args.version}-{abi}.apk" for abi in ABIS}
    required = set(apk_names.values()) | {prefix+"-Windows-x64.zip",prefix+"-Setup-x64.exe",
            prefix+"-Corresponding-Source.zip",prefix+"-Qualification.md","THIRD-PARTY-NOTICES.md"}
    if {p.name for p in root.iterdir()} != required:
        raise ValueError("Use a fresh, complete final asset directory (no prior manifests, standalone APKs or unsigned artifacts)")
    rows = json.loads(args.android_receipt.read_text())
    if len(rows)!=len(ABIS) or {row["abi"] for row in rows}!=set(ABIS):
        raise ValueError("Incomplete independently verified unsigned candidate receipt")
    bt=args.build_tools
    for row in rows:
        abi=row["abi"];signed=root/apk_names[abi];unsigned=args.unsigned_android/row["file"]
        if unsigned.name != f"HapticBridge-Mobile-{args.version}-{abi}-unsigned.apk":
            raise ValueError("Wrong unsigned receipt version")
        cert=run(args.java,"-jar",bt/"lib/apksigner.jar","verify","--verbose","--print-certs",signed)
        if [x.lower() for x in re.findall(r"certificate SHA-256 digest: ([0-9a-fA-F]+)",cert)] != [SIGNER]:
            raise ValueError("Android signer mismatch")
        verify_badging(run(tool(bt,"aapt2"),"dump","badging",signed),args.version,args.version_code,abi)
        run(tool(bt,"zipalign"),"-c","-P","16","4",signed)
        verify_signed_android_content(signed,unsigned,row)
    verifier=repo/"tools/VerifyWindowsPackage"
    with tempfile.TemporaryDirectory() as t, ZipFile(root/(prefix+"-Windows-x64.zip")) as archive:
        safe_entries(archive);archive.extractall(t)
        verify_pe_version(Path(t)/"HapticBridge.exe",args.version,True)
        subprocess.run([args.dotnet,"run","--project",str(verifier),"-c","Release","--",t],check=True)
    verify_pe_version(root/(prefix+"-Setup-x64.exe"),args.version,False)
    subprocess.run([args.dotnet,"run","--project",str(verifier),"-c","Release","--","--installer",str(root/(prefix+"-Setup-x64.exe"))],check=True)
    with ZipFile(root/(prefix+"-Corresponding-Source.zip")) as source:
        safe_entries(source)
        receipt=json.loads(source.read("receipts/stage.json"))
        if receipt["firstPartyRevision"]!=head or "prepared/app/build.gradle" not in source.namelist():
            raise ValueError("Corresponding source revision or prepared project mismatch")
        first_party_archive=subprocess.check_output(["git","-C",str(repo),"archive","--format=zip","--prefix=first-party/","HEAD"])
        with ZipFile(BytesIO(first_party_archive)) as tracked:
            first_party={i.filename:hashlib.sha256(tracked.read(i)).hexdigest()
                         for i in tracked.infolist() if not i.is_dir()}
        archived={i.filename:hashlib.sha256(source.read(i)).hexdigest() for i in source.infolist()
                  if i.filename.startswith("first-party/") and not i.is_dir()}
        if first_party!=archived:
            raise ValueError("Corresponding source first-party bytes differ from exact Git revision")
        for name,expected in receipt["sources"].items():
            with source.open(name) as f:
                if hashlib.file_digest(f,"sha256").hexdigest()!=expected:
                    raise ValueError("Source dependency digest mismatch: "+name)
    hashes={name:digest(root/name) for name in sorted(required)}
    manifest=root/"manifest.json"
    manifest.write_text(json.dumps(dict(version=args.version,commit=head,sha256=hashes),indent=2)+"\n",encoding="utf-8")
    hashes[manifest.name]=digest(manifest)
    (root/"SHA256SUMS.txt").write_text("".join(f"{value}  {name}\n" for name,value in hashes.items()),encoding="ascii")
    print("Signed local asset verification passed. The release manifest is not yet signed or published.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("assets","unsigned-android","android-receipt","java","build-tools"):
        p.add_argument("--"+name,required=True,type=Path)
    p.add_argument("--version",required=True)
    p.add_argument("--version-code",required=True,type=int)
    p.add_argument("--commit",required=True)
    p.add_argument("--dotnet",default="dotnet")
    args=p.parse_args()
    if args.version != "2.6.5" and not re.fullmatch(r"\d+\.\d+\.\d+-alpha\.\d+",args.version):
        p.error("Use stable 2.6.5 or an explicit alpha version")
    verify(args)

if __name__=="__main__":
    main()
