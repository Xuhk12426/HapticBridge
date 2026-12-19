"""Fail closed unless the configured Artemis APK key matches the established signer."""
import argparse
import os
import re
import subprocess
from pathlib import Path

EXPECTED_SHA256 = "ffd1026ddaba1920d758e7aecb82f3e5061a8209df2b3d3825ab2cee11f4836c"


def normalize_fingerprint(value: str) -> str:
    return re.sub(r"[^0-9a-f]", "", value.lower())


def verify_keystore(keytool: Path, keystore: Path, alias: str = "androiddebugkey") -> None:
    if not os.environ.get("HAPTICBRIDGE_ANDROID_KEYSTORE_PASSWORD"):
        raise RuntimeError("Set HAPTICBRIDGE_ANDROID_KEYSTORE_PASSWORD in the current process before signing.")
    result = subprocess.run(
        [str(keytool), "-list", "-v", "-keystore", str(keystore), "-alias", alias,
         "-storepass:env", "HAPTICBRIDGE_ANDROID_KEYSTORE_PASSWORD"],
        check=True, capture_output=True, text=True)
    match = re.search(r"SHA256:\s*([0-9A-F:]+)", result.stdout, re.IGNORECASE)
    if not match or normalize_fingerprint(match.group(1)) != EXPECTED_SHA256:
        raise RuntimeError("Android keystore certificate does not match the established HapticBridge signer.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("keytool", type=Path)
    parser.add_argument("keystore", type=Path)
    parser.add_argument("--alias", default="androiddebugkey")
    args = parser.parse_args()
    verify_keystore(args.keytool, args.keystore, args.alias)
    print("Android signing identity verified.")


if __name__ == "__main__":
    main()
