#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
git archive "${1:-9cf1959}" mobile/hypersense/src | tar -x -C "$tmp"
for src in "$tmp/mobile/hypersense/src" mobile/hypersense/src; do
  javac --release 8 -d "$tmp/out" $(find "$src" -name '*.java' ! -name HyperSenseOutput.java ! -name SensaHdOutput.java) mobile/sensa-experimental/test/Reconstruction.java
  java -cp "$tmp/out" dev.kishilab.diagnostics.Reconstruction ${2-}
done
