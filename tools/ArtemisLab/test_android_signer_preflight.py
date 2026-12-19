"""Exercise signer preflight with real matching and non-matching keystores."""
import argparse
from pathlib import Path
from android_signer_preflight import verify_keystore


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("keytool", type=Path)
    parser.add_argument("release_keystore", type=Path)
    parser.add_argument("wrong_signer_keystore", type=Path)
    parser.add_argument("--wrong-alias", default="hapticbridge")
    args = parser.parse_args()
    verify_keystore(args.keytool, args.release_keystore)
    try:
        verify_keystore(args.keytool, args.wrong_signer_keystore, args.wrong_alias)
    except RuntimeError as error:
        if "does not match" not in str(error):
            raise
    else:
        raise AssertionError("Preflight accepted a valid keystore with the wrong signing certificate")
    print("Signer preflight accepted the established signer and rejected a real wrong-signer keystore.")


if __name__ == "__main__":
    main()
