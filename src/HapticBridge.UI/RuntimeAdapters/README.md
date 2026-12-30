# Private Alpha adapter packages
Only HapticBridge's own compiled observer archive is used, never Unity,
BepInEx, FMOD, proprietary game files, or signing keys. This source checkout
intentionally contains no binaries. A local private Alpha staging operation
may place the two Windows x64 prebuilt ZIPs here (exact archive and plugin
hashes in Core UnityObserverPackageCatalog); the project copies present ZIPs
to the app's RuntimeAdapters directory. Alternatively the app opens a file
picker to select the exact prebuilt ZIP, with its existing pinned SHA256.
The installer requires compatible, already authorized BepInEx and a matching
directly registered offline game. Candidate layout or a valid receipt does
not establish actual stock-game Windows support or complete effect coverage.
