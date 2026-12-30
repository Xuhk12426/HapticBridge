Spectrum returns short stereo attacks as [RMS,pan,direct,positive flux] in Low 82, Body 310, Presence 1300 and Air 4800 Hz order. Each frame has 240 signed sample pairs at 48 kHz. Positive pan indicates right. Covariance confidence decreases for diffuse or opposite phase signals. Neither level nor correlation proves distance or elevation. Same-band overlaps, reverberation, dialogue and music may fool the detector. Avoid sustained high bands. Compare new observations with attack and leakage checks. No HRTF inversion, speech transcription, embeddings or proprietary bank decoding.

Timing is a whitened cross-correlation peak within ±32 samples at 48 kHz. Positive lag suggests right arrived earlier. Reject periodic rival peaks and weak correlations. Level steering dominates when strong. Diffuse suppression uses normalized covariance eigenvalue spread with negative correlation veto. Centered anti-phase audio can be a matrix surround cue and cannot uniquely identify a rear emitter. Do not assign elevation or infer a particular listener HRTF. Sustained mixed vocal-range energy is gated heuristically. Speech, voice chat, engines, weather and music may overlap and cannot always be separated. A sample signature quantizes strongest onset band, pan, direct fraction and energy. Do not treat repeated signatures as semantic labels.

Authorized per-source event spectrum is different from the four mixed-audio
bands above. Its normalized power distributions use approximate centers
32, 70, 145, 220, 340, 540, 820, 1300, 2100, 3400, 5500, 9000, 14500 and
19000 Hz. Values are fractions from zero to one, not Hz or amplitude. The
dominant-band summary labels both units explicitly. A source can be physical
even when centered or nonspatial. Use duration, measured level envelope,
frequency texture, repeated instances and contextual metadata together.
