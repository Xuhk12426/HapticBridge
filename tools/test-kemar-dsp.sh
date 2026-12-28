#!/usr/bin/env bash
# Optional measured acoustic audit. Original test noise, MIT KEMAR HRIRs (1994).
# No model, game assets or audio committed. Requires Python numpy/scipy.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
if [[ $# -gt 0 ]]; then cp "$1" "$work/compact.zip"; else
    curl -fsSL --retry 2 --max-time 60 https://sound.media.mit.edu/resources/KEMAR/compact.zip -o "$work/compact.zip"
fi
printf '%s  %s\n' 0bcd69f8e8760cf8eacff4a89594ceca7d44fb94f28ecf0bf19970003bbfb3e0 "$work/compact.zip" | sha256sum -c -
python3 tools/prepare-kemar-dsp.py "$work/compact.zip" "$work"
dotnet run --project tests/SpatialLab -c Release -- kemar-audit "$work"
