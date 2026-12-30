# Stock Daggerfall Unity pinned prebuilt replay

This fresh replay used an already acquired, unmodified Daggerfall Unity
1.1.1 x64 Linux player (Unity Mono 2019.4.40f1). It did not compile or
modify game code. Previous source-installed observer files and their
receipt were backed up privately before removing them using the original
receipt verifier. The exact pinned prebuilt package was installed with
the production `UnityObserverPackageCatalog` / `UnityObserverPackage` API:

```sh
python integrations/authorized-unity/runtime-mono/setup.py \
  /private/dfu/DaggerfallUnity.x86_64 --remove-authorized-offline
dotnet tests/SpatialLab/bin/Debug/net10.0/SpatialLab.dll \
  runtime-unity-install-candidate /private/dfu/DaggerfallUnity.x86_64 \
  /private/HapticBridge.Mono-2019.4.40f1-linux-x64.zip
dotnet tests/SpatialLab/bin/Debug/net10.0/SpatialLab.dll \
  runtime-unity-binding /private/dfu/DaggerfallUnity.x86_64
```

Installed archive pin `28E9341B38527AF5582977C590A0DA3E3718E006424104E95BF3709FB4D4BFFC`,
plugin pin `B7A79722B1F826D47F89AB71F431DB28DD6A4AB7B9C45FA5A602A0CC47F4B59B`.
Original executable and Assembly-CSharp full SHA256 matched before install,
after install and after gameplay. The stock player used existing authorized
classic game data in its configured data path.

Private fresh Xvfb display, authenticated X session, loopback PulseAudio
null sink, fresh absolute `HB_GENERIC_EVENT_FEED` and 32-hex
`HB_RUNTIME_FEED_SESSION`. The existing permitted BepInEx loader launched
the original player, with screen settings 960×540, windowed, GLCore and a
fresh log. A live reader was initialized first using the production
`AuthorizedEventFeed(EventAdapter.Generic, EngineFeedPolicy.PartialIsolated,
nonce).FollowNew`, draining real decoded packets and checking
`PartialAlive`. Actual UI interaction (not calls to game sound methods)
selected Start New Game, province, gender, class from list, fast-start
background, random name, attributes, skills, reflexes, and entered the
initial dungeon after the intro/tutorial dialog. Movement and camera input
were sent through the actual private display. A first initialization-only
attempt was interrupted because the next executor call could not access
that X namespace; the successful fresh replay used an in-session command
queue for actual UI input.

Evidence: [summary JSON](dfu-pinned-prebuilt-replay-summary.json). The
production partial decoder accepted 872 records, drained 871 (one
coalesced), including 755 positive spectral and 537 positioned measurements;
zero decoder reject/drop/sequence-gap/stale counts. All 115 published
instances closed; writer reported 32 producer drops. There were 704 raw
nonce-bound health markers and no complete ownership marker; the live
decoder observed 9,119 healthy polls. Actual raw feed had 112 unique
measured source IDs, 7 recovered clip names and context for all 112.
105 source IDs were cinematic VIDAudioPlayer, 4 UI, 2 AmbientEffects and
1 Billboard. The recovered Daggerfall clip indices and IDs are opaque
authored metadata, not physical-effect categories; all sources remained
Unknown (no classification supplied).

The run reached its bounded 260-second timeout (exit 124). Unity processed
teardown and logged observer destruction; all published lifecycle instances
closed. This is **not** an ordinary successful menu quit. Source acquisition
and health are demonstrated for the pinned stock package, not complete
physical-effect retention or runtime compatibility for arbitrary games.
No semantic qualification, native priority, Windows or physical-output
claim follows. Build CPU contention and producer drops preclude any
timing qualification. No raw listening audio or proprietary package or
game binaries are included in this evidence.
