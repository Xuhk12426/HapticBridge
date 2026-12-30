#!/usr/bin/env bash
# Uses matching SDK/runtime from a developer-authorized local game checkout.
# Does not fetch, ship, modify or redistribute vendor SDKs or game audio.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${FMOD_BINDINGS:?Provide matching authorized FMOD 2.02.18 C# bindings directory}"
: "${FMOD_RUNTIME:?Provide matching local FMOD 2.02.18 native runtime directory}"
root=$PWD
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export LD_LIBRARY_PATH="$FMOD_RUNTIME${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
dotnet build tests/FmodSdk -c Release -p:FmodBindings="$FMOD_BINDINGS"
for mode in baseline fft; do
  mkdir "$work/$mode"
  (cd "$work/$mode" && dotnet "$root/tests/FmodSdk/bin/Release/net10.0/TransparentAnalysis.dll" "$mode")
done
python - "$work" <<'PY'
import hashlib, pathlib,struct,sys
root=pathlib.Path(sys.argv[1]); a=(root/'baseline/fmodoutput.wav').read_bytes(); b=(root/'fft/fmodoutput.wav').read_bytes()
assert a==b, 'FMOD analyzer changed captured output'
# Private NRT writer fixture: known FMOD 2.02.18 header discrepancy is
# tolerated only here. The production WAV parser remains unchanged.
assert a[:4]==b'RIFF' and a[8:12]==b'WAVE'
p=a.find(b'data');assert p>0
size=struct.unpack_from('<I',a,p+4)[0]; pcm=a[p+8:];assert size==len(pcm) and size%2==0
assert max(abs(v[0]) for v in struct.iter_unpack('<h',pcm))>1000
print('PASS actual FMOD NRT pass-through: identical full WAV, nonzero PCM',len(pcm),'bytes',hashlib.sha256(pcm).hexdigest())
PY
