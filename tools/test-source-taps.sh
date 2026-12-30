#!/usr/bin/env bash
# SDK-neutral source contracts; exact Windows XAudio2/Unreal runtime separate.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d);trap 'rm -rf "$work"' EXIT
"${CXX:-c++}" -std=c++17 -O2 -Wall -Wextra -Werror tests/NativeEventFeed/xaudio-cursor.cpp -o "$work/xaudio"
"$work/xaudio"
"${CXX:-c++}" -std=c++17 -O2 -Wall -Wextra -Werror tests/NativeEventFeed/unreal-source-tap.cpp -o "$work/unreal"
"$work/unreal" "$work"
dotnet run --project tests/SpatialLab -c Release -- unreal-spectrum "$work"
