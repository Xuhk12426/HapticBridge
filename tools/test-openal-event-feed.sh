#!/usr/bin/env bash
# OpenAL 1.1 public SDK + a controlled null driver. No real game or microphone.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
# Set OPENAL_INCLUDE and OPENAL_LIB for a non-system SDK/runtime.
if [[ -n "${OPENAL_INCLUDE:-}" && -n "${OPENAL_LIB:-}" ]]; then
  flags=(-I"$OPENAL_INCLUDE" "$OPENAL_LIB")
else
  read -r -a flags <<<"$(pkg-config --cflags --libs openal)"
fi
"${CXX:-c++}" -std=c++17 -O2 -pthread -Wall -Wextra -Werror tests/NativeEventFeed/openal.cpp "${flags[@]}" -o "$work/openal-feed"
ALSOFT_DRIVERS=null "$work/openal-feed" "$work"
dotnet run --project tests/SpatialLab -c Release -- openal-feed "$work"

"${CXX:-c++}" -std=c++17 -O2 -pthread -Wall -Wextra -Werror tests/NativeEventFeed/openal-snapshot.cpp "${flags[@]}" -o "$work/openal-snapshot"
ALSOFT_DRIVERS=null "$work/openal-snapshot" "$work"
dotnet run --project tests/SpatialLab -c Release -- openal-snapshot "$work"
"${CXX:-c++}" -std=c++17 -O2 -pthread -Wall -Wextra -Werror tests/NativeEventFeed/effect-pcm.cpp "${flags[@]}" -o "$work/effect-pcm"
ALSOFT_DRIVERS=null "$work/effect-pcm"
