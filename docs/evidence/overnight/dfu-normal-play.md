# Independent stock Daggerfall normal gameplay acquisition

Original released Daggerfall Unity 1.1.1 x64 Linux (Unity 2019.4.40f1 native player, Mono), previously pinned BepInEx and HapticBridge observer. Source-level game or asset changes: none. Startup used fresh absolute event feed, random session nonce, private authenticated Xvfb and null audio sink. Acquisition-only checker compiled against current production Core, no activated profile or model. Game exit 0 through ordinary pause menu Exit Game + confirm; checker exit 0. Original executable and Assembly-CSharp SHA matched before and after. No original binaries, game assets, screenshots, raw audio or personal character data in repository.

## Corrected qualification error: actual input focus

Previous stock replay displayed a wall/corner, failed to verify movement and had no saves. This replay independently reproduced F9 doing nothing after entering the dungeon. The private X display reported that keyboard focus was unavailable. Ordinary window focus on the one visible Daggerfall Unity window immediately resolved this: same F9 now generated an actual SAVE0 folder with game-generated SaveData.txt and screenshot. No game console or code modification.

Timestamped input receipts, screenshots and save snapshots establish:
- Initial pose x12.75, y0.96, z41.8, yaw0. Two actual arrow turns revealed the exit hallway opposite the campfire; the UI showed compass south.
- Focused normal W input moved to x12.15248, y0.96, z33.25505, yaw184 (8.56 world units), independently established by game-generated quicksave. Hallway start/end screenshots show translation toward entrance.
- Normal further walking/turning reached a brick-wall-like door at x19.82787, y0.96, z19.12796, yaw88. Normal center left click visibly opened the physical door. Attempted repeated center clicks did not close again because the swung door was no longer in the center; no repeat-door claim.
- The player passed through the open door into the torch-lit treasure room, moved and jumped, then saved at x26.7544, y0.96, z19.10523, yaw94, with visible “Game saved” confirmation. No kill/combat or actual treasure pickup claim.
- Normal Escape → Exit Game → Yes completed with game exit 0.

## Runtime acquisition

Production checker drained 5,460 of 5,472 accepted events (12 coalesced); 4,086 positive spectral and 1,774 positioned drains, 1,362/1,362 closed lifecycles. Zero reader rejects/drops/sequence gaps/stale. 36,599 qualified health polls. Raw positive records 4,098, 1,826 contiguous nonce-bound health records, no complete-ownership markers, every category Unknown. Producer final counters shared=8 skipped=0 drops=162; incomplete capture and timing remain real limitations.

Raw focused-gameplay observations (approximate phase association through most recent preceding health UTC, not exact per-effect media time):

| Engine-supplied object context (NOT ground truth) | Positive spectral records | Fingerprint-format IDs | Distinct instances | IDs repeated across instances |
|---|---:|---:|---:|---:|
| Billboard | 693 | 1 | 1 | 0 |
| AmbientEffects | 280 | 8 | 13 | 4 |
| PlayerAdvanced | 52 | 4 | 19 | 3 |
| DaggerfallEnemy GiantBat | 138 | 2 | 8 | 1 |
| DaggerfallEnemy Rat | 156 | 2 | 15 | 2 |
| DaggerfallMesh ID 55012 | 24 | 1 | 1 | 0 |
| DaggerfallEnemy Imp | 5 | 1 | 1 | 0 |
| **Total** | **1,348** | **19** | — | — |

No session-only identifiers among these. Fingerprint-format identity and repeated instances inside a single recording do not prove cross-session/build stability. Before the dungeon HUD, 1,294 distinct VIDAudioPlayer fingerprint IDs reflected cinematic fragmentation, not useful independent physical source identities. These are metadata and changed gameplay evidence only, not exact semantic labels or physical-effect retention. No semantic labels were supplied to the observer/LLM.

## Evidence and remaining work

See accompanying [compact evidence JSON](dfu-normal-play.json) for individual gameplay fingerprint IDs, counts, actual action stage times, hashes and positions. The private qualification working directory retained full raw IDs, source logs, UI input timestamps/screenshots and genuine save snapshots; these are not redistributed. Raw event file SHA256 92a05ffaf32fd6d3dc709ea599875e17f58024ae6b84fa690f147add7c41f9b8. The checker used the existing production partial feed decoder. The qualification method below reproduces the user-driven path without requiring the previous private workspace or credentials. Normal run used 660-second maximum but exited ordinarily before timeout. A held-out second launch from a normal generated save is now feasible and does not need repeat introduction. This pass establishes actual unchanged-game movement/interactions and source acquisition; semantic inference, profile validation, retained independent gameplay, source coverage completeness, provider output and physical hardware remain separate.


## Reproduction

Use the exact stock release and compatible pinned observer package, in an authorized offline private copy. Verify the production package binding with the existing SpatialLab CLI (see [prior installation/replay evidence](dfu-pinned-prebuilt-replay.md)); compare original executable and game assembly SHA256 before and after. Run with a new event path and 32-hex nonce; launch the existing loader through its documented command (Linux example; set actual paths, not a shared logfile):

```sh
export HB_GENERIC_EVENT_FEED="<fresh absolute event log path>"
export HB_RUNTIME_FEED_SESSION="$(openssl rand -hex 16)"
# Prepare the production AuthorizedEventFeed(Generic, PartialIsolated, nonce)
# FollowNew before launching this original game executable.
./run_bepinex.sh ./DaggerfallUnity.x86_64 \
  -screen-width 960 -screen-height 540 -screen-fullscreen 0 \
  -force-glcore -logFile "<fresh private game log>"
```

In an isolated headless test display, resolve the exact visible game window and explicitly focus it before sending normal key events; verify actual focused window name, not merely successful input-tool return. Do not direct synthetic input to any other application. The official [DFU manual](https://www.dfworkshop.net/static_files/daggerfallunity/Daggerfall%20Unity%20Manual.pdf) and the stock release's own PortableAppdata/KeyBinds.txt document the controls. Use ordinary UI only:

1. Character creation via visible New Game menu (or Load from an authorized save), then allow the opening movie/story and optionally decline the tutorial. Ensure the normal dungeon HUD is visible.
2. Focus the game window and use the configured F9 quicksave; verify the game generated a save and preserve the initial SaveData.txt pose privately. Earlier focus failure is a negative control: identical F9 did not work until focus was established.
3. Turn using actual Left/Right arrow bindings, initially two 3-second Right holds then a short Left correction to face hallway opposite campfire. Confirm screenshot and compass. Walk W roughly two seconds, stop, verify changed scene and game-generated saved pose. Adapt steps visually instead of assuming timing/distance on different machines.
4. Follow hallway, aim at brick-like first door, approach to ordinary interaction range, click center using normal left-click activate. Confirm the door is visibly open; do not count click delivery alone. Walk inside, move/jump, save again. Original measured run reached treasure room but did not verify combat/loot.
5. Pause with Escape, choose Exit Game, confirm Yes; verify actual game exit status, observer teardown and completed lifecycles. A timeout is reported as such.
6. For separate held-out replay, use a fresh process/nonce and existing genuine save through normal Load Game. Acquire new interactions and path variations after the configuring LLM is fully stopped. Hold out those measurements from initial profiling. Never supply manually assigned categories to the profiling agent; later independent evaluation can use externally reviewed context separately.

Capture bounded timestamped UI input and screenshots privately. Join event records to the nearest preceding nonce-health timestamp only as approximate phase evidence. Count positive spectra, positioned measurements, repeated fingerprint IDs, lifecycle closure, reader/producer errors separately. Raw metadata is not exact semantic or hardware ground truth.
