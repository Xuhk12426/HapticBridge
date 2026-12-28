#!/usr/bin/env bash
# Actual PC renderer output through production Java finite provider/encoding
# entry points; USB acknowledgements and physical effects are not simulated.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
dotnet run --project tests/SpatialLab -c Release -- full-spectrum-export "$work"
javac --release 8 -encoding UTF-8 -d "$work/classes" \
    $(find mobile/hypersense/src -name '*.java' ! -name SensaHdOutput.java ! -name HyperSenseOutput.java) \
    mobile/tests/SpatialProviderAudit.java
java -cp "$work/classes" dev.kishilab.diagnostics.SpatialProviderAudit "$work"
