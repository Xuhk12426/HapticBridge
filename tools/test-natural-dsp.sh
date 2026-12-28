#!/usr/bin/env bash
# Optional bounded audit; only ESC-10 CC BY 3.0 environmental recordings,
# no music or game assets. No audio committed.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp tests/SpatialLab/fixtures/esc10-natural.tsv "$work/clips.tsv"
ref=33c8ce9eb2cf0b1c2f8bcf322eb349b6be34dbb6
while IFS=$'\t' read -r category filename source fold digest; do
    [[ "$filename" =~ ^[A-Za-z0-9_-]+\.wav$ && "$digest" =~ ^[a-f0-9]{64}$ ]] || exit 1
    curl -fsSL --retry 2 --max-time 60 "https://raw.githubusercontent.com/karolpiczak/ESC-50/$ref/audio/$filename" -o "$work/$filename"
    printf '%s  %s\n' "$digest" "$work/$filename" | sha256sum -c -
done < "$work/clips.tsv"
dotnet run --project tests/SpatialLab -c Release -- natural-audit "$work"
