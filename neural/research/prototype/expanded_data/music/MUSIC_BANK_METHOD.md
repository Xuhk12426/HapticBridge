# Supplemental music acquisition: exact creator dedications and historical works
This independent supplementary bank is **not** the official representative DnR panel.
No protected external music was acquired. The Library of Congress Citizen DJ FMA collection
(https://citizen-dj.labs.loc.gov/loc-fma/use/) explicitly restricts this curated subset
to music recordings released under public-domain dedication licenses by their creators.
Each selected item has its own explicit creator dedication, exact official URL, attribution,
and metadata from the publisher's Git commit 216bda2dc80b4ec53b3d279d67923eea020dcce7.
Classical adaptations of Rimsky-Korsakov and Mussorgsky, and Kimiko Ishizaka's Bach
recording, identify historical public-domain underlying compositions separately.
No protected licensed-but-copyrighted works were substituted. Unknown collage/sample
rights were excluded (Lucas Gonze, In Glove With Bach).
FMA historical metadata hash matches the previously pinned DnR reference; this is metadata
only. The known alias family Monplaisir/Komiku/Alpha Hydrae/Loyalty Freak Music/
Frederic Lardon/Cuicuitte/Soft & Furious/Comme Jospin/Rrrrrose Azerty was excluded
as a group because an alias appears in official DnR validation/test. TRG Banks and Mons J
were also excluded by known artist overlap. See
https://freemusicarchive.org/blog/meet-rrrrrose-azerty/ and
https://freemusicarchive.org/music/Monplaisir/bio .
Historical audio came exclusively from https://data.labs.loc.gov/jukebox/ ,
whose official dataset explicitly marks its included pre-1923 recordings as public domain.
The acquisition plan retains identifiable classical instrumental works of established
historical composers, not broad title/date-only guesses. Named arrangements/lyricists
were excluded where indicated. Pre-1923 original work and recording dates both matter.
Historical mono transfers do not establish native stereo merely because MP3 encoders
output 2 channels. Preserve the original encoded channel data and disclose the limitation.
Frozen plan (before audio acquisition): 81 items, 67 train and 14 dev.
FMA artist/contest album groups and all named Jukebox contributors plus matrix IDs
are disjoint between partitions. This is metadata-known independence, not a guarantee
against undisclosed aliases or historical orchestral personnel. Historical train records
are one connected contributor cluster: count distinct primary composers and the much
smaller connected-cluster count separately. Do not count recordings/crops as independent
families. Prior official DnR heldout exact artist names are excluded; historical Victor
ensembles and prior Mendelssohn exposure are explicitly excluded. Supplementary data
must not replace the frozen DnR panel or support representative qualification claims.
Each selected MP3 file is fetched directly from its exact official item URL, verified
against publisher MD5/byte count (Jukebox manifest or FMA single-part ETag/Content-Length),
and then hashed SHA-256. Native stream geometry is ffprobe; exact sample count is determined
through the seekless ffmpeg path used by the actual training loader. A second ffmpeg
-xerror decode of the same bytes must have no reported error and matching sample geometry.
Files with MP3 reservoir warnings are quarantined without replacing them after seeing
waveforms. No acoustic model or tactile outcomes are consulted in source selection.
Scripts: assess_jukebox.py, make_plan.py, download_bank.py, audit_bank.py .
Plan hash: 16e43b0e46a49de50f80a3c18738cbbad28f914f82c6af29362c38372398ad8d.
Rights/provenance records are per source in the resulting index. Raw audio is private,
not committed to the application repository.
