#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
lib=$(realpath "${1:?path to Android ARM64 libHAR.so}")
echo "30da9c5aa873353afdc8a8d31e8bb69691dc218955a8bfb06732748736d4c9c6  $lib" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
if [[ -z "${HAR_CP:-}" ]]; then
  mvn -q org.apache.maven.plugins:maven-dependency-plugin:3.8.1:build-classpath -Dmdep.outputFile="$work/cp"
  HAR_CP=$(cat "$work/cp")
fi
zig cc -target aarch64-linux-android -shared -nostdlib -fPIC -O2 har_game.c "$lib" -o "$work/game.so"
javac -cp "$HAR_CP" -d "$work" ../hypersense/src/dev/kishilab/diagnostics/{SensaSpectralRenderer,SensaExtendedReport,SensaHdRenderer,SensaHdProtocol}.java UniversalEffects.java HarProbe.java
java -cp "$work:$HAR_CP" dev.kishilab.diagnostics.HarProbe "$lib" "$work/game.so"
