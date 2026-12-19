"""Verify a fresh local release stage. Does not publish."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import zipfile

VERSION = "2.6.1"
PREFIX = "HapticBridge-" + VERSION
SIGNER = "ffd1026ddaba1920d758e7aecb82f3e5061a8209df2b3d3825ab2cee11f4836c"
ASSETS = Path(sys.argv[1]).resolve()
WINDOWS = PREFIX + "-Windows-x64.zip"
APKS = {f"HapticBridge-Mobile-{VERSION}-{abi}.apk"
        for abi in ("arm64-v8a", "armeabi-v7a", "x86", "x86_64")}
FILES = APKS | {WINDOWS, PREFIX + "-Corresponding-Source.zip", "THIRD-PARTY-NOTICES.md"}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify():
    if {p.name for p in ASSETS.iterdir()} - {"SHA256SUMS.txt", "manifest.json", "manifest.sig"} != FILES:
        sys.exit("Missing or unexpected release assets")
    hashes = {name: digest(ASSETS / name) for name in sorted(FILES)}
    rows = json.loads((ASSETS.parent / "android-verified.json").read_text())
    if len(rows) != 4 or {r["file"] for r in rows} != APKS:
        sys.exit("Rebuild all four Android ABIs")
    for row in rows:
        if row["signer"] != SIGNER or row["sha256"] != hashes[row["file"]]:
            sys.exit("Android signer or digest mismatch")
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(ASSETS / WINDOWS) as archive:
        seen = set()
        for entry in archive.infolist():
            name = entry.filename.replace('\\', '/')
            parts = name.rstrip('/').split('/')
            if (not name or name.startswith('/') or any(p in ('', '.', '..') or ':' in p for p in parts)
                    or stat.S_ISLNK(entry.external_attr >> 16) or name.casefold() in seen):
                sys.exit('Unsafe or duplicate Windows archive entry')
            seen.add(name.casefold())
        archive.extractall(tmp)
        project = Path(__file__).resolve().parent / 'VerifyWindowsPackage'
        subprocess.run([os.environ.get('HAPTICBRIDGE_DOTNET', 'dotnet'), 'run', '--project',
                        str(project), '-c', 'Release', '--', tmp], check=True)
    head = subprocess.check_output(["git", "-C", str(Path(__file__).resolve().parents[1]), "rev-parse", "HEAD"], text=True).strip()
    with zipfile.ZipFile(ASSETS / (PREFIX + '-Corresponding-Source.zip')) as source:
        receipt = json.loads(source.read('receipts/stage.json'))
        if receipt['firstPartyRevision'] != head or 'prepared/app/build.gradle' not in source.namelist():
            sys.exit('Source archive does not match the current revision')
        for name, expected in receipt['sources'].items():
            with source.open(name) as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() != expected:
                    sys.exit('Source input digest mismatch: ' + name)
    (ASSETS / "manifest.json").write_text(json.dumps(dict(version=VERSION, commit=head,
        sha256=hashes), indent=2), encoding="utf8")
    hashes["manifest.json"] = digest(ASSETS / "manifest.json")
    (ASSETS / "SHA256SUMS.txt").write_text("".join(f"{h}  {n}\n" for n,h in hashes.items()),
                                          encoding="ascii", newline="\n")


if __name__ == "__main__":
    verify()
