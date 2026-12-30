"""Prepare unsigned upgrade-compatible ABI candidates from the established release identity.

Never reads a keystore, signs, or publishes. Requires a trusted corresponding-source
archive and prior official signed APKs to verify the approved native inputs.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile
from package_android_candidate import ABIS, GRAPHICS_PATH, SIGNATURE, native
from check_branding import check_badging

SIGNER = "ffd1026ddaba1920d758e7aecb82f3e5061a8209df2b3d3825ab2cee11f4836c"
PACKAGE = "dev.hapticbridge.artemislab.noirdebug"
# Existing pinned Artemis stereo-3D asset; omitted by corresponding-source
# archive rules, but required in the actual application package.
EXISTING_ASSETS = {"assets/midas-midas-v2-w8a8.tflite":
    "8ef53cc9b156b8553cadd62f83ac275b61982d6f858b7f6dd8d203f3a087e444"}

def verify_existing_assets(archive: ZipFile) -> None:
    for name, expected in EXISTING_ASSETS.items():
        if name not in archive.namelist() or hashlib.sha256(archive.read(name)).hexdigest() != expected:
            raise ValueError("Missing or changed pinned runtime asset: " + name)


def verify_unsigned_archive(path: Path) -> None:
    # A failed apksigner verify is not enough: a malformed or wrong-key
    # APK can still contain a signature. Check both v1 entries and the
    # v2/v3 APK Signing Block immediately before the central directory.
    with ZipFile(path) as archive:
        if any(SIGNATURE.fullmatch(name) for name in archive.namelist()):
            raise ValueError("APK contains v1 signature metadata")
        central = archive.start_dir
    if central >= 16:
        with path.open("rb") as stream:
            stream.seek(central - 16)
            if stream.read(16) == b"APK Sig Block 42":
                raise ValueError("APK contains an APK Signing Block")

def run(*cmd: str | Path) -> str:
    return subprocess.check_output([str(x) for x in cmd], text=True, stderr=subprocess.STDOUT)

def tool(directory: Path, name: str) -> Path:
    return directory / (name + ".exe" if (directory / (name + ".exe")).is_file() else name)

def verify_badging(text: str, version: str, code: int, abi: str) -> None:
    lines = text.splitlines()
    package = next((line for line in lines if line.startswith("package:")), "")
    if not all(f"{key}='{value}'" in package for key, value in
               (("name", PACKAGE), ("versionCode", code), ("versionName", version))):
        raise ValueError("Unexpected package identity: " + package)
    if not {"minSdkVersion:'29'", "targetSdkVersion:'34'", f"native-code: '{abi}'"}.issubset(lines):
        raise ValueError("Unexpected SDK or ABI")
    if "application-debuggable" in text:
        raise ValueError("Debuggable APK is not a distribution candidate")
    check_badging(text, "HapticBridge")

def stage(args: argparse.Namespace) -> list[dict]:
    aapt, align = (tool(args.build_tools, n) for n in ("aapt2", "zipalign"))
    signer = [args.java, "-jar", args.build_tools / "lib/apksigner.jar"]
    with ZipFile(args.prior_source) as source:
        approved = json.loads(source.read("receipts/native-baseline.json"))["abis"]
    if set(approved) != set(ABIS):
        raise ValueError("Incomplete prior native receipt")
    if args.output.exists():
        raise ValueError("Choose a new output directory")
    args.output.mkdir(parents=True)
    rows = []
    for abi in ABIS:
        baseline = args.prior_apks / f"HapticBridge-Mobile-{args.prior_version}-{abi}.apk"
        cert = run(*signer, "verify", "--print-certs", baseline)
        digests = re.findall(r"certificate SHA-256 digest: ([a-fA-F0-9]+)", cert)
        if [value.lower() for value in digests] != [SIGNER]:
            raise ValueError("Baseline signer mismatch")
        verify_badging(run(aapt, "dump", "badging", baseline), args.prior_version, args.prior_code, abi)
        expected = dict(approved[abi])
        expected[f"lib/{abi}/libandroidx.graphics.path.so"] = GRAPHICS_PATH[abi]
        candidate = args.build_dir / f"app-nonRoot_game-{abi}-debug-unsigned.apk"
        verify_badging(run(aapt, "dump", "badging", candidate), args.version, args.version_code, abi)
        verify_unsigned_archive(candidate)
        signature_check = subprocess.run([str(x) for x in (*signer, "verify", candidate)], capture_output=True)
        if signature_check.returncode == 0:
            raise ValueError("Input unexpectedly signed")
        final = args.output / f"HapticBridge-Mobile-{args.version}-{abi}-unsigned.apk"
        with ZipFile(baseline) as old, ZipFile(candidate) as current:
            verify_existing_assets(old)
            verify_existing_assets(current)
            if native(old) != expected:
                raise ValueError("Prior signed APK native content differs from trusted source receipt")
            built = native(current)
            if set(built) != set(expected):
                raise ValueError("Native layout differs from approved baseline")
            replacements = sorted(k for k in built if built[k] != expected[k])
            with tempfile.TemporaryDirectory(dir=args.output) as temp:
                presign = Path(temp) / "prealign.apk"
                with ZipFile(presign, "w") as result:
                    names = set()
                    for entry in current.infolist():
                        if entry.filename in names:
                            raise ValueError("Duplicate candidate archive entry")
                        names.add(entry.filename)
                        if SIGNATURE.fullmatch(entry.filename):
                            raise ValueError("Unexpected signature entry in unsigned input")
                        result.writestr(entry, old.read(entry.filename) if entry.filename in replacements
                                        else current.read(entry))
                run(align, "-P", "16", "-f", "4", presign, final)
        run(align, "-c", "-P", "16", "4", final)
        verify_unsigned_archive(final)
        verify_badging(run(aapt, "dump", "badging", final), args.version, args.version_code, abi)
        with ZipFile(final) as result, ZipFile(candidate) as original:
            if native(result) != expected or result.testzip() is not None:
                raise ValueError("Final archive/native verification failed")
            if set(result.namelist()) != set(original.namelist()):
                raise ValueError("Archive entries changed")
            for name in original.namelist():
                if name not in replacements and result.read(name) != original.read(name):
                    raise ValueError("Unapproved content changed: " + name)
        if subprocess.run([str(x) for x in (*signer, "verify", final)], capture_output=True).returncode == 0:
            raise ValueError("Output unexpectedly signed")
        with final.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        rows.append(dict(file=final.name, sha256=digest, bytes=final.stat().st_size, abi=abi,
                         package=PACKAGE, minSdk=29, targetSdk=34, unsigned=True,
                         signatureBlockAbsent=True, runtimeAssets=EXISTING_ASSETS,
                         replacedNative=replacements, native=expected))
        print(f"{final.name}: verified identity, unsigned, approved native inputs and 16KiB alignment")
    (args.output / "unsigned-verified.json").write_text(json.dumps(rows, indent=2) + "\n")
    return rows

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prior-source", "prior-apks", "build-dir", "build-tools", "java", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--prior-version", required=True)
    parser.add_argument("--prior-code", required=True, type=int)
    parser.add_argument("--version", required=True)
    parser.add_argument("--version-code", required=True, type=int)
    args = parser.parse_args()
    if args.version_code <= args.prior_code:
        parser.error("The candidate version code must be greater than the prior release")
    stage(args)

if __name__ == "__main__":
    main()
