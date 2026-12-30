#!/usr/bin/env bash
# Host C++ exporter interoperability without vendor SDKs or binaries.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
"${CXX:-c++}" -std=c++17 -O2 -pthread -Wall -Wextra -Werror tests/NativeEventFeed/main.cpp -o "$work/native-feed"
"$work/native-feed" "$work"
dotnet run --project tests/SpatialLab -c Release -- native-feed "$work"
dotnet run --project tests/SpatialLab -c Release -- rolling-native "$work/native-feed" "$work"

"${CXX:-c++}" -std=c++17 -O2 -pthread -Wall -Wextra -Werror tests/NativeEventFeed/wwise-effect-mailbox.cpp -o "$work/wwise-mailbox"
"$work/wwise-mailbox" "$work"
dotnet run --project tests/SpatialLab -c Release -- wwise-spectrum "$work"
