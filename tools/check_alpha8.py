"""Verify a fresh local release stage. Does not publish."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

VERSION = "2.6.0-alpha.8"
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
    if {p.name for p in ASSETS.iterdir()} - {"SHA256SUMS.txt", "manifest.json"} != FILES:
        sys.exit("Missing or unexpected release assets")
    hashes = {name: digest(ASSETS / name) for name in sorted(FILES)}
    rows = json.loads((ASSETS.parent / "android-verified.json").read_text())
    if len(rows) != 4 or {r["file"] for r in rows} != APKS:
        sys.exit("Rebuild all four Android ABIs")
    for row in rows:
        if row["signer"] != SIGNER or row["sha256"] != hashes[row["file"]]:
            sys.exit("Android signer or digest mismatch")
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(ASSETS / WINDOWS) as archive:
        for name in ("HapticBridge.exe", "HapticBridge.dll", "HapticBridge.Audio.dll",
                     "HapticBridge.Core.dll", "HapticBridge.Integrations.dll"):
            if archive.namelist().count(name) != 1:
                sys.exit("Missing or duplicate Windows binary " + name)
            archive.extract(name, tmp)
            subprocess.run(["pwsh", "-NoProfile", "-Command",
                            "$s=Get-AuthenticodeSignature ./" + name +
                            "; if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Thumbprint -ne "
                            "'CED531310B694CF7EA64FDFBEC8A562B2F010C92') {exit 1}"],
                           cwd=tmp, check=True)
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    (ASSETS / "manifest.json").write_text(json.dumps(dict(version=VERSION, commit=head,
        sha256=hashes), indent=2), encoding="utf8")
    hashes["manifest.json"] = digest(ASSETS / "manifest.json")
    (ASSETS / "SHA256SUMS.txt").write_text("".join(f"{h}  {n}\n" for n,h in hashes.items()),
                                          encoding="ascii", newline="\n")


if __name__ == "__main__":
    verify()
