# FMOD Ex 4.44.27 reusable runtime investigation

This experimental Linux x64 adapter observes the public FMOD Ex C functions invoked through the dynamic linker in an explicitly authorized offline child process. It does not patch game binaries, native instructions, SDK binaries, or protected processes, and it never writes to the game installation. No FMOD SDK or runtime is redistributed. The developer-supplied source exporter remains a separate supported method.

Only an exact runtime version reported by `FMOD_System_GetVersion` (4.44.27), the matching headers, and all required documented measurement symbols can enable a feed. The adapter forwards every original call and result, tracks separate successful `PlaySound` instances, polls actual software-mixer waveform/audibility/pan after the game's normal `System_Update`, and passes the observations to the shared bounded worker. It does not use a game-specific allowlist. The metadata fingerprint of name, duration in PCM frames and format is advisory, can collide, and cannot establish authoritative event identity. Unknown/unsupported sources stay unknown. An unreadable voice, missing symbol, mismatched ABI, failed feed initialization or contention does not enable exclusive ownership. It cannot observe games that resolve FMOD calls directly through a private dynamic-library handle, statically link the runtime, use a different backend/ABI, or bypass the observed public functions. Do not apply it to unapproved titles.

Build with the authorized matching SDK headers already available on your system:

```sh
g++ -std=c++20 -O2 -fPIC -shared -I /path/to/fmod-ex-4.44.27-headers \
 integrations/runtime-fmodex/RuntimeFmodEx.cpp -ldl -pthread -o libhb-fmodex-runtime.so
```

Use only in the explicit isolated offline qualification workflow; omit both `LD_PRELOAD` and `HB_FMODEX_RUNTIME_FEED` to revert. Do not change the global loader configuration or overwrite original libraries. Verify the exact game actually imports the public C functions and loads the expected legitimately available runtime before attempting it.

**Important negative result:** the original distributed Galaxy Forces V2 1.85 archive contains a native x64 playable executable whose actual ELF imports include `libportaudio.so.2`, not FMOD Ex; no direct FMOD C symbols are imported. SHA256 `39652ea3cb98963965900fb56f30c69e823470f5ba7ec66f2a5ec974363b6673`. The earlier separately rebuilt FMOD Ex variant is genuine gameplay evidence for the developer-export route, but **cannot** establish automatic FMOD integration of the stock release. A different existing game with the exact FMOD runtime, or independently qualified version-specific adapter, is required.

No automatic existing-game qualification or physical device compatibility is asserted. The new independent public-ABI fixture is `tests/NativeEventFeed/fmodex-runtime-transparent.cpp`; it tests the same unchanged consumer with baseline and observer, genuine vendor PCM output, concurrent separate sources and ordinary teardown, not a real game.

The optional qualification launcher `launch.py` first requires the direct
ELF64 C imports and the exact previously acquired 4.44.27 library digest,
rejects an incompatible FMOD dependency or overriding loader configuration,
and uses a fresh out-of-game log. This preflight is essential: different
generations use incompatible public function signatures. Never directly
preload the adapter into a game whose runtime ABI has not passed preflight.
The launcher defaults to read-only inspection and requires an explicit
offline activation flag plus the verified locally built adapter SHA256.

Independent controlled exact-vendor test: both the ordinary and authorized
observed consumers exited successfully and produced byte-identical rendered
WAV files (SHA256
`89aa61f565005b782a810490adbb36894a167b4adc779a7378419fc5036b375f`).
The observed runtime published 29 non-Stop measurement packets, 32 total
records including Stops, three distinct playback instances, no false
ownership markers, zero dropped/missed/lost/contended observations. The
same asset was restarted as a separate instance. Actual low-source level
0.130171917 and high-source level 0.0517948485, independently opposite pan
and later pan change, are digital source measurements. This is not an
existing-game qualification.
