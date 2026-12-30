"""One bounded, local-only DnR train002919 nonmusic transform probe.

No download, listening audio, model, training or output audio files. Default
three nonmusic stems; explicit optional full-scene mode only for the one
independently verified CC0 music source and exact official sample. Numerical results.
Not the original DnR generator and not a replacement for its acceptance gate.
"""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import tarfile

import numpy as np

REVISION = "24b089134ed926a364e4d165c47938cc76afbbd1"
METADATA_BYTES = 15222452
METADATA_SHA = "777202b3c9d12e610c6f0c6567dbf1a0af5e81c7f02f7ccb4d6f8d390cd4fe05"
SCENE = "train/002919"
RATE = 48000
TOTAL = 60 * RATE
WINDOW = 5 * RATE
SEED = 17021
FULL_SCALE = 2**23
# Exact locally provided nonmusic stems independently acquired and checked in
# DNR_SOURCE_MANIFEST.partial-decode.json. Not a blanket source rights grant.
STEMS = {
    "speech": ("353b8e9ff59262eab9347167b167cad3156f1b912e53d3f9cb1c4499a4b96325",
               "b3d5759ee478c98f70b37305121037b3e6f7f569b9b08ff66358c70581e7ce42", 3700709),
    "sfx_fg": ("08a93a0fda974e394daf5d201c9dcac12139bdb849a0befb08e2923ddf1092d6",
               "3a53b5a690332204d3fc46e7a6378349d7dcc4a5f3a3502d3b5bb5687de1f920", 4298740),
    "sfx_bg": ("bd39522076b157f143cc05053219646ecfeb38f9fe859db1ae683a6b35379255",
               "97093d2eab2a164b3845654a35dfc9528a53b360d0b2ac1e4b91d3ccde965699", 3923939),
}


# Second, separately authorized numerical probe only. From independently
# verified one-scene CC0 receipt DNR_SOURCE_MANIFEST.train-002919-decode.json.
# The additional decoded hashes use packed signed 24-bit little-endian PCM.
FULL_ONLY = {
    "music": ("b057a03fb63dac9afdb6f9e63d994d490f12ca16cbbe7e6ceffeefe29c209ee7",
              "0614c96817adb30c3500b908413a4f782956bccc9f0f76369029cc6efd018ac1", 867333),
    "mixture": ("bf2f3796838c30677b73ffd8bec3c37a1b2ea6f1d02ee0392c968dbdd2dd9296",
                "1aaf04889b591bc8c282f2e5181d43a8e88302e74550d4fd3b2d4749afb33df3", 5349628),
    "sfx": ("94b18e1138cc3bbe59a4e5baaf8bdd05baa120d810fbac9000e219c38a62140d",
            "c8cc555713d6175ccef8c3145990cbd00d56f2ec9670797ba058207fa4f68cb2", 5008758),
}
FULL_ROLES = ("speech", "music", "sfx_fg", "sfx_bg")
MUSIC_EVENT = (16117, 511474)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_exact(path, length, digest):
    # A local regular file, bounded bytes, no symlink; decode from the *same*
    # verified bytes (no reopening race or external path/network access).
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        st = os.fstat(stream.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size != length:
            raise ValueError("Expected exact regular-file byte count")
        data = stream.read(length + 1)
    if len(data) != length or sha(data) != digest:
        raise ValueError("File bytes outside exact local allowlist")
    return data


def decode_stem(folder, stem, *, full_scene=False):
    if stem in STEMS:
        digest, decoded_digest, length = STEMS[stem]
        packed = False
    elif full_scene and stem in FULL_ONLY:
        digest, decoded_digest, length = FULL_ONLY[stem]
        packed = True
    else:
        raise ValueError("Unsupported stem; exact full-scene option required for additional files")
    data = read_exact(folder / f"train-002919-{stem}.flac", length, digest)
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-protocol_whitelist", "pipe", "-f", "flac",
         "-show_entries", "stream=codec_name,sample_rate,channels,bits_per_raw_sample",
         "-of", "json", "pipe:0"],
        input=data, capture_output=True, check=True, timeout=15,
    )
    streams = json.loads(probe.stdout)["streams"]
    if len(streams) != 1:
        raise ValueError("Unexpected stream count")
    stream = streams[0]
    if stream != {"codec_name": "flac", "sample_rate": str(RATE),
                  "channels": 1, "bits_per_raw_sample": "24"}:
        raise ValueError("Unexpected stream format")
    out = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "pipe",
         "-threads", "1", "-f", "flac", "-i", "pipe:0", "-map", "0:a:0",
         "-vn", "-sn", "-dn", "-c:a", "pcm_s24le" if packed else "pcm_s32le",
         "-f", "s24le" if packed else "s32le", "pipe:1"],
        input=data, capture_output=True, check=True, timeout=30,
    ).stdout
    if len(out) != TOTAL * (3 if packed else 4) or sha(out) != decoded_digest:
        raise ValueError("Decoded format/bytes differ from independent receipt")
    if packed:
        bytes24 = np.frombuffer(out,dtype=np.uint8).reshape(-1,3).astype(np.int64)
        unsigned = bytes24[:,0] | (bytes24[:,1]<<8) | (bytes24[:,2]<<16)
        return np.where(unsigned >= FULL_SCALE, unsigned - 2*FULL_SCALE, unsigned)
    values = np.frombuffer(out, dtype="<i4")
    if np.any(values & 255):
        raise ValueError("24-bit PCM invariant failed")
    return np.right_shift(values.astype(np.int64), 8)


def load_events(path, *, full_scene=False):
    data = read_exact(path, METADATA_BYTES, METADATA_SHA)
    roles = FULL_ROLES if full_scene else STEMS
    members = {f"multi/manifest/{SCENE}/{name}.csv": name for name in roles}
    found = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for member in archive:
            if member.name not in members:
                continue  # only exact allowlisted metadata members are read
            if not member.isfile() or member.size > 100000 or members[member.name] in found:
                raise ValueError("Unexpected stem manifest")
            with io.TextIOWrapper(archive.extractfile(member), encoding="utf8") as handle:
                rows = list(csv.DictReader(handle))
            events = []
            for row in rows:
                start, length, source_offset = [int(row[k]) for k in (
                    "start_sample", "length_sample", "segment_start_sample")]
                if not (0 <= start < TOTAL and 0 < length <= TOTAL-start and source_offset >= 0):
                    raise ValueError("Invalid published event range")
                if not row["file"]:
                    raise ValueError("Missing original source identity")
                events.append((start, length, source_offset, row["file"], float(row["lufs"])))
            found[members[member.name]] = events
    if set(found) != set(roles) or any(not events for events in found.values()):
        raise ValueError("Missing allowed stem event metadata")
    if full_scene:
        # Exactly the authorized CC0 track and published music event, not a
        # different scene, an inferred label or a broad license allowlist.
        music = found["music"]
        if (len(music) != 1 or music[0][:2] != MUSIC_EVENT
                or not music[0][3].rsplit("/",1)[-1].startswith("115127_")):
            raise ValueError("Music event is not exact authorized CC0 source")
    return found


def cropped_events(events, start, length):
    """Keep source ID, exact time/offset and published level for overlapping events."""
    result = []
    for pos, duration, source_offset, source, lufs in events:
        a, b = max(pos, start), min(pos + duration, start + length)
        if a < b:
            result.append((a-start, b-a, source_offset+a-pos, source, lufs))
    return result


def transform(stems, events, seed=SEED, *, full_scene=False, peak_limit=1.0,
              official_mixture=None, official_effects=None):
    roles = FULL_ROLES if full_scene else tuple(STEMS)
    if tuple(stems) != roles or set(events) != set(roles):
        raise ValueError("Exact authorized stems required; no extra stems")
    if peak_limit not in (1.0, 0.25):
        raise ValueError("Unsupported smoke-test headroom")
    if full_scene and any(x is None or x.shape != (TOTAL,) or x.dtype != np.int64
                          for x in (official_mixture,official_effects)):
        raise ValueError("Exact aligned official references required")
    if not full_scene and (official_mixture is not None or official_effects is not None):
        raise ValueError("Official reference outside explicit full-scene probe")
    if any(v.shape != (TOTAL,) or v.dtype != np.int64 for v in stems.values()):
        raise ValueError("Unexpected aligned PCM shape or precision")
    rng = np.random.default_rng(seed)
    # Full-scene probe intentionally targets the published music-event interval
    # (known concurrent-source diagnostic, not a representative random sample).
    low, high = (MUSIC_EVENT[0], MUSIC_EVENT[0]+MUSIC_EVENT[1]-WINDOW+1) if full_scene else (0,TOTAL-WINDOW+1)
    start = int(rng.integers(low, high))
    crops = {name: stems[name][start:start+WINDOW] for name in roles}
    selected_events = {name: cropped_events(events[name], start, WINDOW) for name in roles}
    # Signed PCM24 in int64: sample-domain additivity is exact. Keep already
    # mastered stems at original scale unless the sum would exceed headroom.
    sum_i = sum(crops.values())
    fx_i = crops["sfx_fg"] + crops["sfx_bg"]
    peak = max(int(np.max(np.abs(x))) for x in (*crops.values(), sum_i, fx_i))
    gain = min(1.0, min(FULL_SCALE-1,int(FULL_SCALE*peak_limit))/max(peak, 1))
    targets = {name: v.astype(np.float64) * (gain / FULL_SCALE) for name, v in crops.items()}
    partial = sum(targets.values())
    effects = targets["sfx_fg"] + targets["sfx_bg"]
    grouping = targets["speech"] + effects
    if full_scene:
        grouping = grouping + targets["music"]
    grouping_error = float(np.max(np.abs(partial-grouping)))
    linear_reference = sum_i.astype(np.float64) * (gain/FULL_SCALE)
    linear_error = float(np.max(np.abs(partial-linear_reference)))
    if not (np.all(np.isfinite(partial)) and max(float(np.max(np.abs(v))) for v in (*targets.values(), partial, effects)) <= peak_limit + 8*np.finfo(np.float64).eps
            and gain <= 1 and max(grouping_error, linear_error) <= 8*np.finfo(np.float64).eps):
        raise AssertionError("Bounded additive transform invariant failed")
    if gain == 1 and not np.array_equal(partial, linear_reference):
        raise AssertionError("Unity PCM24 sample sum not exactly preserved")

    def digest_array(v):
        return sha(v.astype("<f8").tobytes())

    def rms(v):
        return float(np.sqrt(np.mean(v*v)))

    comparison = {}
    if full_scene:
        ref = official_mixture[start:start+WINDOW]
        fx = official_effects[start:start+WINDOW]
        direct_error = int(np.max(np.abs(ref-sum_i)))
        composite_error = int(np.max(np.abs(fx-(crops["sfx_fg"]+crops["sfx_bg"]))))
        grouped_error = int(np.max(np.abs(ref-(crops["speech"]+crops["music"]+fx))))
        if direct_error > 3 or composite_error > 1 or grouped_error > 2:
            raise AssertionError("Independent official PCM24 LSB comparison failed")
        if any(not selected_events[k] or rms(v) <= 0 for k,v in targets.items()):
            raise AssertionError("Intended concurrent diagnostic has absent source")
        comparison = {"official_mixture_four_stem_error_max_lsb": direct_error,
                      "official_effects_fg_bg_error_max_lsb": composite_error,
                      "official_mixture_dx_mx_fx_error_max_lsb": grouped_error,
                      "scaled_official_mixture_max_abs_error": float(np.max(np.abs(
                          partial-ref.astype(np.float64)*(gain/FULL_SCALE))))}
    return {
        "seed": seed, "peak_limit": peak_limit, "crop_start_sample": start, "crop_frames": WINDOW,
        "sample_rate": RATE, "channels": 1, "common_gain": gain,
        "pre_gain_peak_pcm24": peak, "sum_peak": float(np.max(np.abs(partial))),
        "grouping_max_abs_error": grouping_error, "linear_reference_max_abs_error": linear_error,
        "unity_exact_additivity": bool(gain == 1 and np.array_equal(partial, linear_reference)),
        "target_sha256": {k: digest_array(v) for k, v in targets.items()},
        "partial_sum_sha256": digest_array(partial),
        "effects_target_sha256": digest_array(effects),
        "target_rms": {k: rms(v) for k, v in targets.items()},
        "event_counts": {k: len(v) for k, v in selected_events.items()},
        "original_source_counts": {k: len({e[3] for e in v}) for k, v in selected_events.items()},
        **comparison,
        "event_identity_timing_sha256": {
            k: sha(json.dumps(v, ensure_ascii=False, separators=(",", ":")).encode())
            for k,v in selected_events.items()
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("local_stem_folder", type=Path)
    parser.add_argument("official_metadata_archive", type=Path)
    parser.add_argument("--full-scene-002919", action="store_true",
                        help="Explicit exact CC0 source/official scene numeric verification (no outputs)")
    args = parser.parse_args()
    full = args.full_scene_002919
    roles = FULL_ROLES if full else tuple(STEMS)
    events = load_events(args.official_metadata_archive, full_scene=full)
    stems = {name:decode_stem(args.local_stem_folder, name, full_scene=full) for name in roles}
    mix = decode_stem(args.local_stem_folder,"mixture",full_scene=True) if full else None
    fx = decode_stem(args.local_stem_folder,"sfx",full_scene=True) if full else None
    kwargs = {"full_scene": full, "official_mixture": mix, "official_effects": fx}
    original = transform(stems, events, **kwargs)
    repeat = transform(stems, events, **kwargs)
    if original != repeat:
        raise AssertionError("Repeat transform differed")
    other = transform(stems, events, SEED+1, **kwargs)
    if other["crop_start_sample"] == original["crop_start_sample"]:
        raise AssertionError("Distinct seed selected identical crop")
    reserved = transform(stems,events,peak_limit=0.25,**kwargs)
    if reserved != transform(stems,events,peak_limit=0.25,**kwargs):
        raise AssertionError("Reserved-headroom repeat differed")
    original.update({"scene": SCENE, "official_revision": REVISION,
                     "input_sha256": {k:v[0] for k,v in (STEMS|FULL_ONLY if full else STEMS).items()},
                     "metadata_sha256": METADATA_SHA, "repeat_identical": True,
                     "other_seed_crop_start_sample": other["crop_start_sample"],
                     "other_seed_common_gain": other["common_gain"],
                     "reserved_headroom": reserved, "reserved_repeat_identical": True,
                     "scope": ("one exact previously authorized CC0 music scene; numeric comparison only"
                               if full else "three exact authorized nonmusic FLACs only; quantitative output")
                              + "; no audio output, reconstruction, dataset replacement or training"})
    print(json.dumps(original, indent=2))


if __name__ == "__main__":
    main()
