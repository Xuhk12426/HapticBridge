"""Verify the Alpha 6 release stage and write the unsigned release manifest."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import zipfile

VERSION = "2.6.2-alpha.6"
PREFIX = "HapticBridge-" + VERSION
SIGNER = "ffd1026ddaba1920d758e7aecb82f3e5061a8209df2b3d3825ab2cee11f4836c"
ROOT = Path(__file__).resolve().parents[1]
ASSETS = Path(sys.argv[1]).resolve()
APKS = {f"HapticBridge-Mobile-{VERSION}-{abi}.apk"
        for abi in ("arm64-v8a", "armeabi-v7a", "x86", "x86_64")}
FILES = APKS | {PREFIX + suffix for suffix in (
    "-Windows-x64.zip", "-Corresponding-Source.zip", "-Qualification.md", "-Screenshots.zip"
)} | {"THIRD-PARTY-NOTICES.md"}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    if {p.name for p in ASSETS.iterdir()} != FILES:
        sys.exit("Missing or unexpected release assets; use a fresh stage.")
    hashes = {name: digest(ASSETS / name) for name in sorted(FILES)}
    rows = json.loads((ASSETS.parent / "android-verified.json").read_text(encoding="utf-8-sig"))
    if len(rows) != 4 or {r["file"] for r in rows} != APKS:
        sys.exit("All four Android ABIs must be verified.")
    if any(r["signer"] != SIGNER or r["sha256"] != hashes[r["file"]] for r in rows):
        sys.exit("Android signer or digest mismatch.")
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(ASSETS / (PREFIX + "-Windows-x64.zip")) as archive:
        seen = set()
        for entry in archive.infolist():
            name = entry.filename.replace("\\", "/")
            parts = name.rstrip("/").split("/")
            if (not name or name.startswith("/") or any(p in ("", ".", "..") or ":" in p for p in parts)
                    or stat.S_ISLNK(entry.external_attr >> 16) or name.casefold() in seen):
                sys.exit("Unsafe or duplicate Windows archive entry.")
            seen.add(name.casefold())
        archive.extractall(tmp)
        subprocess.run([os.environ.get("HAPTICBRIDGE_DOTNET", "dotnet"), "run", "--project",
                        str(ROOT / "tools/VerifyWindowsPackage"), "-c", "Release", "--", tmp], check=True)
    head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    with zipfile.ZipFile(ASSETS / (PREFIX + "-Corresponding-Source.zip")) as source:
        receipt = json.loads(source.read("receipts/stage.json"))
        if receipt["firstPartyRevision"] != head or "prepared/app/build.gradle" not in source.namelist():
            sys.exit("Source archive does not match the release revision.")
        for name, expected in receipt["sources"].items():
            with source.open(name) as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    sys.exit("Source input digest mismatch: " + name)
    report = ROOT / "docs/verification/262-alpha6/REPORT.md"
    if hashes[PREFIX + "-Qualification.md"] != digest(report):
        sys.exit("Qualification report mismatch.")
    screenshots = report.parent / "screenshots"
    expected = {p.name: digest(p) for p in screenshots.glob("*.png")}
    with zipfile.ZipFile(ASSETS / (PREFIX + "-Screenshots.zip")) as archive:
        if not expected or set(archive.namelist()) != set(expected):
            sys.exit("Screenshot set mismatch.")
        if any(hashlib.sha256(archive.read(name)).hexdigest() != value for name, value in expected.items()):
            sys.exit("Screenshot digest mismatch.")
    (ASSETS / "manifest.json").write_text(json.dumps(dict(version=VERSION, commit=head, sha256=hashes), indent=2),
                                        encoding="utf-8")
    hashes["manifest.json"] = digest(ASSETS / "manifest.json")
    (ASSETS / "SHA256SUMS.txt").write_text("".join(f"{h}  {n}\n" for n, h in hashes.items()),
                                          encoding="ascii", newline="\n")
    print("Verified Alpha 6 assets and wrote the manifest.")


if __name__ == "__main__":
    main()
