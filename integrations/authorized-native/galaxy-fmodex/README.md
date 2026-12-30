# Galaxy Forces V2 1.85 — authorized FMOD Ex boundary

This is a developer-source adapter for the actual 2017 game, not a replacement game, arbitrary process hook, or proof that unmodified FMOD Ex games support HapticBridge.

- Official project and public-domain source statement: https://galaxyv2.sourceforge.io/
- Official exact source archive: https://sourceforge.net/projects/galaxyv2/files/galaxyv2/galaxyv2_1.85/galaxyv2_1.85_src.zip/download
- Source SHA256: 11637edac2524a4dc157b32670dcad6232d577582d2150695ccc79336c5874cb
- Native x64 FMOD Ex runtime in this developer archive SHA256: b8154736a0c2420f5d7555276e2e1882c6e67364bf5c203df8910192aef81aa1
- Vendor forum specifically identifies 4.44.27 and directs use of this game's bundled runtime: https://qa.fmod.com/t/fmod-ex-4-44-27/17545 . Vendor runtime remains proprietary; do not redistribute it with HapticBridge.
- Actual runtime version returned by FMOD_System_GetVersion: 0x00044427. The modern FMOD Studio API is different.

## Reproduction

Acquire the exact authorized archive and verify hashes. Extract only the game-owned sources, required local SDK/runtime and original game data to a private build directory. No SDK or game assets are shipped by this project. Normalize the three original patch-target CRLF files to LF, then apply galaxy-v185.patch from the game source root. Include HapticBridge's authorized-native source headers when compiling. The game's original Linux Makefile supports either PortAudio or FMOD; switch to its actual FMOD Ex backend:

    make -C build/linux -j2 galaxyv2 server SOUND_SUPPORT_FMOD=1 SOUND_SUPPORT_PORTA=0       COMPILERFLAGS="-O1 -g0 -std=gnu++17 -I/absolute/path/to/HapticBridge/integrations/authorized-native"       LDFLAGS_GFX="-lX11 -lGL -lGLU"

Install the original X11/OpenGL/GLU development libraries through your ordinary package manager. Copy the built game/server and original developer runtime alongside the game in exe/linux_x64; the unmodified developer data lives in exe/data. The upstream Makefile's x64 FMOD install-copy path references the x86 directory, so use the actual verified lib/linux_x64/libfmodex64.so, not any substituted version. The patch only observes the per-channel voice after the ordinary game PlaySound succeeds, and invokes the read-only pump after the game's System_Update.

Set HB_FMODEX_EVENT_FEED to a new authorized JSONL path. For an ordinary game use the normal audio device. The explicit private cloud qualification environment HB_FMODEX_TEST_NOSOUND=1 sets the documented paced no-sound FMOD output, skips the optional internet version/login check and game music load, and restricts the game's original server to loopback only. Do not use this flag as normal game configuration. The listening path is unchanged in ordinary use. Music is not observed. The test used the original native graphical game (Xvfb display with authentication), real menu, local server, actual player keyboard input and native AI player. No synthetic events or game-generated targets substituted for gameplay.

Start the production SpatialLab authorized-game-primary command with FmodEx before creating the game; separately test late attachment via authorized-game-observe. Cancel optional member login, connect 127.0.0.1, create the actual dogfight0 or race00_3pl game with an AI participant; exercise ordinary game controls (Up thrust, Left/Right steer, space fire) and then exit. Keep the game offline. A late consumer and a fresh separate launch produced actual measured source histories and haptics. Inspect the evidence and explicit limitations in the engine compatibility document.

## Acquisition details and scope

FMOD_Channel_GetWaveData provides actual isolated channel PCM, not authored gain. Controlled native 4.44.27 tests verified the waveform is pre-fader and mixer-rate (including 44.1 kHz source resampled to 48 kHz); FMOD_Channel_GetAudibility supplies the measured effective gain, applied exactly once. FMOD_Channel_GetPan provides actual lateral panning only. The shared worker produces full-spectrum band powers and lifecycle packets, with exact native playback identity and no fabricated source coordinates. An unreadable active voice does not fabricate intensity, and complete loss of acquisition lets the primary heartbeat expire. The 10 ms poll with 1024 mixer samples has limited temporal resolution; sub-poll effects are not proven complete. No middleware SDK modifications or game injection are necessary in this authorized source build. Actual general retail hooking, modern FMOD Ex variants, native Windows output, and physical actuator fidelity are not claimed.
