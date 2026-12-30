# Reusable OpenAL Soft runtime acquisition (experimental)

This is not a Windows product installer. Do not enable this on protected or online games, or replace a system library. The qualification route is an explicitly approved offline process with a private library path, a private fresh event log, and the unmodified existing game executable. Reverting is simply launching without the private library/environment. No original files are modified.

The exact upstream revision is OpenAL Soft 1.25.2, [b2c48f7718ef3fcf67921a8b6534c4914e328970](https://github.com/kcat/openal-soft/tree/b2c48f7718ef3fcf67921a8b6534c4914e328970). The Python preparation step refuses changed/unqualified source and copies only tracked upstream files into a separate tree. Review the upstream LGPL terms when distributing any linked binary; no third-party binaries are distributed here.

```sh
python3 integrations/runtime-openal/prepare_openal_soft.py --source /path/to/clean/pinned-openal --output /path/to/fresh-private-source
cmake -S /path/to/fresh-private-source -B /path/to/private-build -DCMAKE_BUILD_TYPE=Release -DALSOFT_UTILS=OFF -DALSOFT_EXAMPLES=OFF
cmake --build /path/to/private-build --target OpenAL
```

The adapter observes already resampled isolated source PCM before the original mixer, measures source power and effective dry gain asynchronously, captures separate live voice instance IDs and available mono source positions relative to the listener, leaves all categories Unknown, and never modifies the listening signal. The bounded copied content fingerprint is not a game-authored identifier or collision-free identity; streaming playback identity remains uncertain. Unsupported paths, filters after the tap, master mix, non-OpenAL audio and multiple devices are not claimed covered. Never advertise exclusive engine ownership based on this partial path.

## Current evidence and blockers

* Public loopback fixture: upstream and adapter digital PCM byte identical SHA256 `7f058c6b0c8e660edf53f04e68319642ea930ebb460def4c167f01f64c673577`. Adapter revision v2: 80 mixer blocks, 92 measured publishes, zero reported losses/unsupported/overflow/contention; source separation and gain controls exercised.
* Stock Chromium B.S.U. 0.9.16.1-5 and Woof Doom 15.2.0+dfsg-1 with Freedoom2 0.13.0: same first adapter binary, no game source modifications, actual ordinary input/play. Direct OpenAL imports verified. Chromium 5900 nonzero spectra/17 instances, peak six; Woof 754 nonzero spectra/18 instances, peak three. Unknown categories, no exclusive-ownership marker, final source set retired. These are live acquisition observations, not proof of complete rendering coverage.
* Exact current v2 runtime binary SHA256 `900708f622ca677f637605449759ba846ee4af2026e43eb67258fddda5d63469`. Async close and unclosed-process public API fixture ten trials each exit zero.
* Critical negative result: existing Dust Racing 2D 2.1.1 cannot locate its standard installation assets in this extracted setup. Both the ordinary library and adapter disabled return the expected startup error. The enabled adapter additionally causes intermittent heap corruption during exit (5/8 initial v2 trials and 1/8 paired trials; disabled 0/8). The release abort trace ends at libc free during QtGui finalization. ASan-instrumented OpenAL v2 returned the expected missing-assets error in all five trials, without reporting an address violation, so the root cause is not yet established. Do **not** approve automatic installation or general runtime compatibility. Continue investigating the negative result rather than masking the error.
* A bounded offline RIFF PCM reference lookup matched seven actual Chromium content fingerprints to the original game-directory asset basenames. This supplementary metadata is not a label; corrupt WAV, unsupported encoding, ambiguous different names and malformed binary import cases are rejected in independent tests. No audio is stored or sent to the profiler by the reference lookup.

The preceding acquisition is not complete automatic integration: production Windows ABI/package selection, complete source coverage, real adaptive inference/held-out gameplay, native priority and physical hardware verification remain separate acceptance gates.
