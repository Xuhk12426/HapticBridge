#!/usr/bin/env bash
# Actual public Audiokinetic header buffer ABI, not vendor runtime/game test.
# Supply the SDK/include path from an authorized matching SDK or WwiseIncludes.
set -euo pipefail
cd "$(dirname "$0")/.."
include=${1:?Supply Wwise SDK/include path}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
"${CXX:-c++}" -std=c++17 -O2 -pthread -I"$include" tests/NativeEventFeed/wwise-sdk-buffer.cpp -o "$work/wwise-sdk-buffer"
"$work/wwise-sdk-buffer" "$work"
"${CXX:-c++}" -std=c++17 -O2 -pthread -I"$include" tests/NativeEventFeed/wwise-source-effect.cpp -o "$work/wwise-source-effect"
"$work/wwise-source-effect"
dotnet run --project tests/SpatialLab -c Release -- wwise-spectrum "$work"
