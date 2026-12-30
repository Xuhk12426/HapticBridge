# Read-only loader manager lifetime advisory

This is an advisory for an exact existing authorized BepInEx 5.4.23.6 Mono
installation. It does not enable the loader, alter package verification, change
profile/build fingerprints or claim live integration. Disabled is not uniformly
incompatible. Missing, malformed, oversized, unrecognized version and linked
configuration are unavailable for inspection.

Evidence: an actual fresh stock Daggerfall Unity 1.1.1 Linux player using the
verified existing-game prebuilt observer and BepInEx 5.4.23.6 initialized
successfully, followed immediately by observer destruction with no shared
sources, skips, producer drops or queue entries. The generated loader config
had the documented manager lifetime option disabled. The same ordinary option
had previously been needed in the independently tested stock build. This is a
generic manager lifetime compatibility problem, not proof of a broken package.
No title name or game-specific logic is used by the helper.

Primary references:
* [Exact BepInEx v5.4.23.6 Chainloader source](https://github.com/BepInEx/BepInEx/blob/v5.4.23.6/BepInEx/Bootstrap/Chainloader.cs): option applies HideAndDontSave to the shared manager before plugin components attach.
* [Exact configuration parser](https://github.com/BepInEx/BepInEx/blob/v5.4.23.6/BepInEx/Configuration/ConfigFile.cs) and [case-sensitive definition](https://github.com/BepInEx/BepInEx/blob/v5.4.23.6/BepInEx/Configuration/ConfigDefinition.cs).
* [Official troubleshooting](https://docs.bepinex.dev/articles/user_guide/troubleshooting.html): addresses plugins loaded successfully but later unavailable if their shared manager is destroyed.

When an observer loads but is then destroyed, the owner can review the documented
option under `[Chainloader]`, `HideManagerGameObject`, in
`BepInEx/config/BepInEx.cfg`. Only change it with the game closed and explicitly
authorized offline extension use. Do not use it to circumvent protections or
anti-cheat. It affects the shared loader manager and may disrupt other plugins;
preserve original setting and confirm unrelated plugin compatibility. If the
user changes it, only the user restores it. HapticBridge never writes this file
or claims ownership of it and never rewrites unrelated settings. A future
automatic configuration feature would need separate authorization, durable
receipts and compare-before-restore behavior; no such mutation is implemented.

Command: `dotnet run --project tests/BepInExManagerLifetime -- [optional-actual-authorized-player-executable]`.
The fixtures test documented syntax, exact case, ambiguity, corrupt data,
bounded input and no writes, and optional actual metadata/config inspection
without executing any game code. Later runtime health and independently
observed measurements, rather than this advisory, are authoritative.

Post-reset actual targeted .NET fixture passed (exit 0, 1.68s), including
bounds, malformed, duplicate, linked, exact version/default and case
controls. The exact restored Daggerfall Unity 5.4.23.6 stock runtime was
independently identified as Disabled without altering the config hash.
The read-only advisory does not prohibit activation with that setting;
the known actual scene-lifetime failure and independently qualified
runtime health determine readiness. No loader configuration writes or
package changes were performed by the helper.
