# Private runtime activation check (3.0.0)

**Automatic activation remains blocked.** This is a read-only structural preflight and is deliberately disconnected from game launch. It cannot turn detection or successful byte inspection into compatible gameplay. It does not modify the existing adapter or game. Dust's intermittent enabled-path exit corruption is unresolved even though the v3 controlled and stress fixtures passed.

## Existing production path assessment

- `RuntimeSourceIdentity.OpenALQualification` binds an already selected Linux game/build to a library hash for qualification only. It is explicitly Linux ELF x64 and not a package installer; the caller is expected to have exercised the runtime. File import and path/hash alone do not prove a loaded module. The end-user `MainWindow.Games.cs` resolves an automatic reusable runtime through `TryDeclaredUnity`, not OpenAL.
- The pinned runtime preparation script produces a distinct source tree. The tested Linux path uses an explicit private library directory and launch environment; the player's original game files are not changed. This would not control an already running process, a launcher that sanitizes environment, absolute library dependencies, or ELF search paths that take priority. Do not apply the environment globally or reuse a stale event log.
- Microsoft's [unpackaged DLL search order](https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-search-order) depends on already loaded modules, manifest/redirection, KnownDLLs, the executable's directory and process-specific loading API options. Merely adding a private directory to a child process PATH is not an exact module selection guarantee. OpenAL Soft's [upstream maintainer explanation](https://github.com/kcat/openal-soft/discussions/1277) distinguishes direct implementation `soft_oal.dll` from an optional router `OpenAL32.dll`. Do not replace a game/system DLL or perturb search order to defeat a security mechanism. The Linux `.so` cannot qualify any Windows ABI. Actual packaged x86/x64 DLL build, full import/export compatibility, approved title-specific extension/private-loading behavior, Windows gameplay and reversible installation must pass before enabling a Windows application action.
- An approved Windows installer would need to recognize exact middleware version, architecture, API and module identity; refuse conflicts including an existing nonmatching local DLL; preserve original files; scope any permitted activation to one registered offline game; verify the exact loaded module and fresh session-specific log after launch; verify teardown and fallback. Never claim support for protected processes, launchers or unrelated audio systems. No production installer/artifact or new game was created for this check.

## Linux evidence preflight

Stage only the already measured v3 `libopenal.so.1.25.2` in a separate current-user-only mode-0700 directory and use a local relative `libopenal.so.1` symlink. The tool refuses unexpected package entries, unmeasured hashes, inherited loader variables, unsafe file permissions/privileged files, noncanonical paths and RPATH/RUNPATH or nonmatching ELF/SONAME/direct-import metadata. It uses `readelf` (not `ldd`) to inspect data; it never invokes the game executable or library.

```sh
python3 integrations/runtime-openal/preflight_linux.py --game /absolute/existing/game --private /absolute/private/adapter-dir
```

A structural result of true still always reports `activationAllowed: false`, even for the previously observed Chromium B.S.U. binary. This is not a signed package trust system, inspection is not an atomic open-and-execute protocol, and the hash pins only one recorded local build, not every recompilation. It deliberately does not infer protection or offline status. `LD_LIBRARY_PATH` search ordering and secure-mode restrictions are described in the [Linux dynamic linker manual](https://man7.org/linux/man-pages/man8/ld.so.8.html).

Regression uses previously acquired local executable and exact v3 library, without game launch or downloads:

```sh
python3 tests/NativeEventFeed/openal-private-preflight.py /absolute/existing/game /absolute/previous-v3/libopenal.so.1.25.2
```

The actual measured executable and library pass structural inspection. Independently verified extra-library, escaping alias, changed hash, writable mode, inherited environment and RPATH rejections. This test is not a substitute for producing successful real gameplay, verifying module path/lifecycle/semantics, or resolving the Dust gate.
