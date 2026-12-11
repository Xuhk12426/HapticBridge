"""Verify the application and launcher identities resolved in packaged APKs."""
import argparse
from pathlib import Path
import re
import subprocess


def check_badging(badging, expected):
    app = re.findall(r"^application-label(?:-[^:]+)?:'(.*)'$", badging, re.MULTILINE)
    launcher = re.findall(r"^launchable-activity: .*?\blabel='([^']*)'", badging, re.MULTILINE)
    if not app or set(app) != {expected}:
        raise ValueError(f"Expected {expected!r} for all application labels, got {sorted(set(app))}")
    # aapt2 reports an empty launcher label when the activity inherits the application label.
    if not launcher or set(launcher) - {"", expected}:
        raise ValueError(f"Expected {expected!r} for launcher labels, got {launcher}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("aapt2", type=Path)
    parser.add_argument("apks", nargs="+", type=Path)
    args = parser.parse_args()
    for apk in args.apks:
        badging = subprocess.check_output([args.aapt2, "dump", "badging", apk], encoding="utf-8")
        try:
            check_badging(badging, "HapticBridge")
        except ValueError as error:
            parser.exit(1, f"{apk.name}: {error}\n")
        print(f"{apk.name}: HapticBridge application and launcher labels")


if __name__ == "__main__":
    main()
