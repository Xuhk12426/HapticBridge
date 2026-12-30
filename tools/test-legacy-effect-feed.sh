#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
dotnet build integrations/authorized-unity/LegacyEffectFeed.csproj -c Release
trap 'rm -rf "$work"' EXIT
dotnet run --project tests/LegacyEffects -c Release -- "$work/managed.jsonl"
dotnet run --project tests/LegacyEffects -c Release -- health "$work"
dotnet run --project tests/SpatialLab -c Release -- legacy-spectrum "$work/managed.jsonl"
