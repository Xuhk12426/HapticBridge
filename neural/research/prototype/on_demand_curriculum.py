"""Indexed, provenance-bound on-demand source mixtures for preliminary POC.

This is NOT the official DnR Phase-3 qualification loader. It provides
Phase-1 and Phase-2 development experiments, and explicit later-phase
engineering diagnostics. There is no network access or implicit split
selection. Curriculum acceptance, learning and renderer scores live outside
this generator. All sample timing is 48 kHz, role targets are aligned and
sum to the signal supplied to the unchanged causal stereo model.
"""
from __future__ import annotations

from collections import OrderedDict, Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import math
import os
import random
import re
import stat
import subprocess

import numpy as np

RATE = 48000
HOP = 240                         # renderer cadence; not STFT hop
ROLES = ("speech", "music", "effects")
ROLE_ALIASES = {"dx": "speech", "dialogue": "speech", "speech": "speech",
                "mx": "music", "music": "music",
                "fx": "effects", "sfx": "effects", "effect": "effects", "effects": "effects"}
SPLIT_ALIASES = {"train": "train", "dev": "dev", "validation": "dev",
                 "val": "dev", "test": "test", "reserve": "reserve"}
SCHEMA = "HB-ON-DEMAND-CURRICULUM-1"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(obj) -> bytes:
    return (json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
                       allow_nan=False) + "\n").encode()


def _role(value: str) -> str:
    try:
        return ROLE_ALIASES[value.lower()]
    except KeyError as e:
        raise ValueError(f"Unknown role: {value}") from e


def _split(value: str) -> str:
    try:
        return SPLIT_ALIASES[value.lower()]
    except KeyError as e:
        raise ValueError(f"Unknown split: {value}") from e


def canonical_family(value: str) -> str:
    # The prior authorized bank used corpus:speaker while new official DnR
    # manifests use corpus/speaker. These refer to the same public identities.
    m = re.fullmatch(r"(speech-[^/:]+)[:/]([^/:]+)", value)
    if m:
        corpus, speaker = m.groups()
        if "librispeech" in corpus:
            return "librispeech-speaker:" + speaker
        return corpus + ":" + speaker
    for prefix in ("fsd-uploader:", "freesound-uploader:"):
        if value.startswith(prefix):
            return "fsd-uploader:" + value[len(prefix):].lower()
    return value


def _rng(seed: int, *parts) -> random.Random:
    token = canonical([int(seed), *parts])
    return random.Random(int.from_bytes(hashlib.sha256(token).digest()[:8], "big"))


def _records(path: Path):
    raw = path.read_bytes()
    def uniq(items):
        result = {}
        for k, v in items:
            if k in result:
                raise ValueError("Duplicate JSON key")
            result[k] = v
        return result
    def parse(s):
        return json.loads(s, object_pairs_hook=uniq,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Nonfinite JSON")))
    try:
        d = parse(raw)
    except json.JSONDecodeError:
        d = [parse(line) for line in raw.splitlines() if line.strip()]
    if isinstance(d, dict):
        if "records" in d:
            d = d["records"]
        elif "rows" in d:
            d = d["rows"]
        else:
            raise ValueError("Index object requires records or rows")
    if not isinstance(d, list) or not d:
        raise ValueError("Index must contain nonempty source records")
    return raw, d


@dataclass(frozen=True)
class Source:
    id: str
    path: Path
    role: str
    split: str
    families: tuple[str, ...]
    sha256: str
    sample_rate: int
    samples: int
    channels: int
    start: int
    end: int
    native_stereo: bool
    provenance: object

    @property
    def seconds(self):
        return (self.end - self.start) / self.sample_rate


class SourceBank:
    """Verified lazily-decoded local source bank with strict global split checks."""

    @classmethod
    def from_indexes(cls, index_paths, *, cache_bytes=256 * 1024 * 1024,
                     max_file_bytes=128 * 1024 * 1024):
        rows = []
        indexes = []
        for raw_path in index_paths:
            p = Path(raw_path).absolute()
            raw, records = _records(p)
            indexes.append({"path": str(p), "sha256": digest(raw), "rows": len(records)})
            for r in records:
                # Producers must explicitly assign split/role/family, exact raw
                # file digest and native geometry. No label inferred from path.
                rel = Path(r["path"])
                if not rel.is_absolute() and ".." in rel.parts:
                    raise ValueError("Relative source path must not escape index directory")
                path = rel if rel.is_absolute() else p.parent / rel
                fam = r.get("families", r.get("family"))
                if isinstance(fam, str):
                    fam = [fam]
                if not fam or not isinstance(fam, (tuple, list)) or any(
                        not isinstance(x, str) or not x.strip() for x in fam):
                    raise ValueError("Explicit recording/speaker family required")
                aliases = r.get("source_family_alias", r.get("family_aliases", ()))
                if isinstance(aliases,str): aliases=[aliases]
                if not isinstance(aliases,(tuple,list)) or any(not isinstance(a,str) for a in aliases):
                    raise ValueError("Invalid explicit family aliases")
                fam=tuple(canonical_family(f) for f in (*fam,*aliases))
                fmt = r.get("format", {})
                sr = r.get("sample_rate", r.get("rate", fmt.get("sample_rate")))
                samples = r.get("samples", r.get("frames", r.get("sample_count", fmt.get("samples"))))
                channels = r.get("channels", fmt.get("channels"))
                # Formats may report integral numbers as strings, but reject
                # truncation of real-valued frame/rate fields.
                def integer(x):
                    if isinstance(x, bool) or not isinstance(x, (int, str)) or not str(x).isdigit():
                        raise ValueError(f"Expected integral native geometry, got {x}")
                    return int(x)
                sr, samples, channels = map(integer, (sr, samples, channels))
                start = integer(r.get("source_start_sample", 0))
                end = integer(r.get("source_end_sample", samples))
                if not (8000 <= sr <= 192000 and channels in (1, 2)
                        and 0 <= start < end <= samples):
                    raise ValueError("Invalid native audio geometry")
                raw_hash = r["sha256"]
                if not isinstance(raw_hash, str) or len(raw_hash) != 64 or any(
                        c not in "0123456789abcdef" for c in raw_hash):
                    raise ValueError("Exact lowercase SHA-256 required")
                ident = r["id"]
                if not isinstance(ident, str) or not ident.strip():
                    raise ValueError("Explicit source ID required")
                # Rights are reviewed upstream by acquisition/index producer;
                # this loader never grants clearance based on a generic label.
                provenance = {k: r[k] for k in (
                    "provenance", "rights", "license", "license_url", "source_url",
                    "publisher", "original_id", "parent_sha256") if k in r}
                if not provenance or not any(provenance.values()):
                    raise ValueError(f"Missing source provenance: {ident}")
                rows.append(Source(ident, path, _role(r["role"]), _split(r["split"]),
                    tuple(sorted(set(fam))), raw_hash, sr, samples, channels,
                    start, end, channels == 2, provenance))
        return cls(rows, indexes, cache_bytes=cache_bytes, max_file_bytes=max_file_bytes)

    def __init__(self, rows, indexes, cache_bytes, max_file_bytes):
        self.rows = tuple(sorted(rows, key=lambda r: r.id))
        self.indexes = indexes
        self.cache_bytes = int(cache_bytes)
        self.max_file_bytes = int(max_file_bytes)
        if not self.rows or self.cache_bytes < 0 or self.max_file_bytes < 1:
            raise ValueError("Invalid source bank/cache budget")
        self._cache: OrderedDict[str, np.ndarray] = OrderedDict()
        self._cache_size = 0
        self.decode_count = 0
        self.verified_raw = set()
        self.decoded_hashes = {}
        self.by_id = {}
        self.groups = defaultdict(list)
        owners = {}
        # Distinct closures: alias identity for fair source-family sampling;
        # conservative family+asset closure for split independence accounting.
        # A single official speech stem may contain multiple exclusive speaker
        # intervals; all are correlated through the parent asset and must stay
        # in one partition, but do not starve those speakers of training draws.
        parents = list(range(len(self.rows)))
        family_parents = parents.copy()
        def find(a, tree):
            while tree[a] != a:
                tree[a] = tree[tree[a]]
                a = tree[a]
            return a
        def union(a, b, tree):
            a, b = find(a,tree), find(b,tree)
            if a != b:
                tree[max(a, b)] = min(a, b)
        for i, row in enumerate(self.rows):
            if row.id in self.by_id:
                raise ValueError(f"Repeated source ID: {row.id}")
            self.by_id[row.id] = row
            # Parent asset digest and every family alias connect components.
            # Cross-category aliases are permitted within one split but still
            # merge component identity. Exact source duplication across splits
            # is forbidden even if different crops are declared.
            keys = [("family", f) for f in row.families] + [("raw", row.sha256)]
            if isinstance(row.provenance, dict) and row.provenance.get("parent_sha256"):
                keys.append(("raw", row.provenance["parent_sha256"]))
            for key in keys:
                if key in owners:
                    j = owners[key]
                    if self.rows[j].split != row.split:
                        raise ValueError(f"Cross-split source/family leakage: {row.id} and {self.rows[j].id}")
                    union(i,j,parents)
                    if key[0] == "family":
                        union(i,j,family_parents)
                owners[key] = i
        self.component = {r.id: self.rows[find(i,family_parents)].id for i,r in enumerate(self.rows)}
        self.leakage_component = {r.id: self.rows[find(i,parents)].id for i,r in enumerate(self.rows)}
        slots = defaultdict(lambda: defaultdict(list))
        for r in self.rows:
            slots[(r.split, r.role)][self.component[r.id]].append(r)
        for key, by_group in slots.items():
            self.groups[key] = [(g, tuple(v)) for g, v in sorted(by_group.items())]

    def census(self):
        """Original recordings and interval-union duration, not mixture count."""
        out = {}
        for (split, role), groups in sorted(self.groups.items()):
            rows = [r for _, g in groups for r in g]
            intervals = defaultdict(list)
            for r in rows:
                intervals[(r.sha256, r.sample_rate)].append((r.start, r.end))
            seconds = 0.
            for (_, sr), rr in intervals.items():
                merged = []
                for a, b in sorted(rr):
                    if merged and a <= merged[-1][1]:
                        merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
                    else:
                        merged.append((a, b))
                seconds += sum(b - a for a, b in merged) / sr
            out[f"{split}/{role}"] = {
                "records": len(rows), "unique_compressed_assets": len(intervals),
                "declared_families": len({f for r in rows for f in r.families}),
                "sampling_family_components": len(groups),
                "independent_connected_components": len({self.leakage_component[r.id] for r in rows}),
                "original_nonduplicated_seconds": seconds,
                "native_stereo_records": sum(r.native_stereo for r in rows)}
        return out

    def sample_family(self, split, role, draw, seed, *, excluded=(), excluded_leakage=(), family=None):
        groups = self.groups.get((_split(split), _role(role)))
        if not groups:
            raise ValueError(f"No eligible source for {split}/{role}")
        if family is not None:
            family = canonical_family(family)
            matching = [(component, rows) for component, rows in groups if
                        component == family or any(family in r.families for r in rows)]
            if len(matching) != 1 or matching[0][0] in excluded:
                raise ValueError(f"Explicit family not uniquely eligible: {family}")
            component, rows = matching[0]
            rows = tuple(r for r in rows if self.leakage_component[r.id] not in excluded_leakage)
            if not rows:
                raise ValueError("Explicit family only contains excluded asset clusters")
            epoch, offset = divmod(int(draw), len(rows))
            order = list(range(len(rows)))
            _rng(seed, "explicit_family_record_deck", split, role, component, epoch).shuffle(order)
            return rows[order[offset]], component
        epoch, offset = divmod(int(draw), len(groups))
        deck = list(range(len(groups)))
        _rng(seed, "family_deck", split, role, epoch).shuffle(deck)
        for j in range(len(deck)):
            component, rows = groups[deck[(offset + j) % len(deck)]]
            rows = tuple(r for r in rows if self.leakage_component[r.id] not in excluded_leakage)
            if component not in excluded and rows:
                # Multiple utterances in each family are exposed by a rotating
                # deterministic recording deck rather than one fixed per speaker.
                order = list(range(len(rows)))
                visit, i = divmod(epoch, len(order))
                _rng(seed, "record_deck", split, role, component, visit).shuffle(order)
                return rows[order[i]], component
        raise ValueError(f"No independent component available for {split}/{role}")

    def decode(self, row: Source) -> np.ndarray:
        """Decode exact local native bytes, crop exclusive interval, resample.

        LRU holds only budgeted decoded interval arrays. Decode on each miss,
        so a bank potentially larger than RAM is supported. ffmpeg receives
        only verified bytes over stdin, with pipe-only protocol whitelist.
        """
        if row.id in self._cache:
            q = self._cache.pop(row.id)
            self._cache[row.id] = q
            return q
        p = row.path
        st = p.lstat()
        if p.is_symlink() or not stat.S_ISREG(st.st_mode) or not 0 < st.st_size <= self.max_file_bytes:
            raise ValueError(f"Invalid source file: {row.id}")
        with p.open("rb") as f:
            opened = os.fstat(f.fileno())
            if (opened.st_dev, opened.st_ino, opened.st_size) != (st.st_dev, st.st_ino, st.st_size):
                raise ValueError("Source changed during open")
            raw = f.read(self.max_file_bytes + 1)
        if len(raw) != st.st_size or digest(raw) != row.sha256:
            raise ValueError(f"Raw source hash mismatch: {row.id}")
        probe = subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "pipe",
            "-select_streams", "a:0", "-show_entries", "stream=sample_rate,channels",
            "-of", "json", "pipe:0"], input=raw, capture_output=True, check=True, timeout=120).stdout
        stream = json.loads(probe)["streams"]
        if len(stream) != 1 or (int(stream[0]["sample_rate"]), int(stream[0]["channels"])) != (row.sample_rate, row.channels):
            raise ValueError(f"Publisher-verified native geometry disagrees with decode: {row.id}")
        # Decode native channel count/rate. No -ar/-ac here: expected byte
        # geometry must agree with upstream index, not forced format.
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "pipe",
               "-threads", "1", "-i", "pipe:0", "-map", "0:a:0", "-vn", "-sn", "-dn",
               "-f", "f32le", "-c:a", "pcm_f32le", "pipe:1"]
        b = subprocess.run(cmd, input=raw, capture_output=True, check=True, timeout=120).stdout
        if len(b) != row.samples * row.channels * 4:
            raise ValueError(f"Native decoded sample/channel count differs from index: {row.id}")
        a = np.frombuffer(b, "<f4").reshape(-1, row.channels).T[:, row.start:row.end].copy()
        if not np.isfinite(a).all():
            raise ValueError(f"Nonfinite native source: {row.id}")
        if row.sample_rate != RATE:
            # Crop before resampling, so no nonexclusive adjacent source
            # content seeps across official annotation boundaries.
            from scipy.signal import resample_poly
            g = math.gcd(row.sample_rate, RATE)
            a = np.asarray(resample_poly(a, RATE // g, row.sample_rate // g, axis=-1), dtype=np.float32)
        if row.channels == 1:
            a = np.repeat(a, 2, axis=0)
        a = np.ascontiguousarray(a, dtype=np.float32)
        if not len(a[0]) or not np.isfinite(a).all():
            raise ValueError("Invalid decoded source")
        a.flags.writeable = False
        self.verified_raw.add(row.sha256)
        self.decoded_hashes[row.id] = digest(a.tobytes())
        self.decode_count += 1
        if a.nbytes <= self.cache_bytes:
            while self._cache and self._cache_size + a.nbytes > self.cache_bytes:
                _, removed = self._cache.popitem(last=False)
                self._cache_size -= removed.nbytes
            self._cache[row.id] = a
            self._cache_size += a.nbytes
        return a


@dataclass(frozen=True)
class GeneratorConfig:
    # 400 ms lower warm-up bound covers existing 357 ms per-head historical
    # context; integrated two-head variants can request >= 704 ms.
    context_seconds: tuple[float, float] = (.4, .64)
    score_seconds: tuple[float, float] = (.5, 1.5)
    tail_samples: int = 720  # real scene samples after score; covers WOLA worst 511
    min_source_seconds: float = .25
    source_gain_db: tuple[float, float] = (-24., 0.)
    comparable_ratio_db: float = 3.
    common_peak_limit: float = .98
    min_active_rms: float = 1e-6
    taper_ms: float = 5.
    max_attempts: int = 16

    def __post_init__(self):
        ranges = (self.context_seconds, self.score_seconds, self.source_gain_db)
        if any(len(r) != 2 or not all(math.isfinite(x) for x in r) or r[0] > r[1] for r in ranges):
            raise ValueError("Invalid generator ranges")
        if (self.context_seconds[0] < 0 or self.score_seconds[0] <= 0
                or not isinstance(self.tail_samples,int) or self.tail_samples < 511 or self.tail_samples % HOP
                or self.source_gain_db[1] > 0 or not 0 < self.common_peak_limit <= 1
                or self.min_source_seconds <= 0 or not 0 < self.min_active_rms < 1
                or self.comparable_ratio_db < 0 or not 0 <= self.taper_ms <= 10
                or self.max_attempts < 1):
            raise ValueError("Invalid physical generator parameters")


@dataclass
class Sample:
    mixture: np.ndarray             # float32 [2, T]
    targets: np.ndarray             # float32 [speech/music/effects, 2, T]
    score_start: int                # sample index (context excluded from loss)
    score_stop: int
    metadata: dict

    @property
    def non_dialogue(self):
        return self.targets[1] + self.targets[2]


def _aligned_duration(rng, seconds):
    lo = math.ceil(seconds[0] * RATE / HOP)
    hi = math.floor(seconds[1] * RATE / HOP)
    if lo > hi:
        raise ValueError("Duration range contains no aligned block")
    return rng.randint(lo, hi) * HOP


def _block_rms(a):
    if a.shape[-1] % HOP:
        raise ValueError("Block geometry")
    return np.sqrt(np.mean(a.astype(np.float64).reshape(2, -1, HOP)**2, axis=(0, 2)))


def _activity(a, config):
    rms = _block_rms(a)
    return rms >= max(config.min_active_rms, .01 * rms.max(initial=0.)), rms


class OnDemandGenerator:
    """Deterministic random schedule, bounded cache, explicit evaluation seed.

    Phase 1 = isolated. Phase 2 = speech+effects or music+effects,
    comparable volume during measured overlapping activity. Phase 3 is
    never generated here: use original complete official DnR source stems.
    Phase 4/5 controls are available only with 'diagnostic' flag, not as
    implicit curriculum progression or authorization.
    """
    def __init__(self, bank: SourceBank, seed=17021, config=GeneratorConfig()):
        self.bank = bank
        self.seed = int(seed)
        self.config = config

    def sample(self, phase: int, split: str, index: int, *, roles=None, role=None, family=None,
               static_stereo=False, quiet_effect_db=None, diagnostic=False,
               allow_test=False):
        split = _split(split)
        if split not in ("train", "dev") and not allow_test:
            raise ValueError("Sealed test/reserve source access requires explicit authorized evaluation")
        if phase not in (1, 2, 4, 5) or phase in (4, 5) and not diagnostic:
            raise ValueError("Phase not available here; representative Phase 3 is separate")
        if (static_stereo or quiet_effect_db is not None) and not diagnostic and phase < 4:
            raise ValueError("Advanced spatial/quiet controls require explicit diagnostic scope")
        if quiet_effect_db is not None and (phase != 5 and not diagnostic or quiet_effect_db > 0):
            raise ValueError("Quiet physical-effect ratios must be negative dB and explicitly scoped")
        if role is not None and roles is not None:
            raise ValueError("Use role OR roles")
        if index < 0:
            raise ValueError("Nonnegative schedule index required")
        available = [r for r in ROLES if self.bank.groups.get((split, r))]
        if not available:
            raise ValueError("Empty assigned split")
        if role is not None:
            roles = (role,)
        implicit = roles is None
        if implicit:
            if phase == 1:
                roles = (available[index % len(available)],)
                draw = index // len(available)
            else:
                nuisances = [r for r in ("speech", "music") if r in available]
                if "effects" not in available or not nuisances:
                    raise ValueError("Two-source phase requires effects and nuisance")
                roles = (nuisances[index % len(nuisances)], "effects")
                draw = index // len(nuisances)
        else:
            roles = tuple(roles)
            draw = index
        roles = tuple(_role(r) for r in roles)
        if phase == 1 and len(roles) != 1 or phase == 2 and (len(roles) != 2 or
                set(roles) not in ({"speech", "effects"}, {"music", "effects"})):
            raise ValueError("Invalid source roles for curriculum phase")
        if phase == 4 and not 1 <= len(roles) <= 3 or phase == 5 and not 2 <= len(roles) <= 8:
            raise ValueError("Invalid diagnostic source count")
        if quiet_effect_db is not None and (len(roles) != 2 or "effects" not in roles
                or roles.count("effects") != 1):
            raise ValueError("Controlled quiet ratio currently requires one FX and one nuisance")
        if family is not None and len(roles) != 1:
            raise ValueError("Explicit family override currently requires one isolated role")
        selected = []
        used = set()
        used_leakage = set()
        for slot, r in enumerate(roles):
            source, component = self.bank.sample_family(split, r,
                draw + sum(x == r for x in roles[:slot]), self.seed, excluded=used, excluded_leakage=used_leakage, family=family)
            selected.append((source, component))
            used.add(component)
            used_leakage.add(self.bank.leakage_component[source.id])

        cfg = self.config
        last_error = None
        # Source identity is fixed independently from retry outcomes. Retry
        # location/length only, not substitute the failed recording/family.
        for attempt in range(cfg.max_attempts):
            rng = _rng(self.seed, "mixture", phase, split, int(index), roles, attempt)
            context = _aligned_duration(rng, cfg.context_seconds)
            score = _aligned_duration(rng, cfg.score_seconds)
            score_stop = context + score
            total = score_stop + cfg.tail_samples
            anchor = rng.randint(context, score_stop - 1)
            waves, records = [], []
            for source_slot, (source, component) in enumerate(selected):
                original = self.bank.decode(source)
                n = original.shape[-1]
                min_len = min(n, max(1, int(cfg.min_source_seconds * RATE)))
                length = rng.randint(min_len, min(n, total)) if min_len <= min(n,total) else min(n,total)
                start = rng.randint(0, n - length)
                # Independent placements share an arbitrary scored anchor in
                # two-source stages, but otherwise onset/end are unconstrained.
                if phase == 1:
                    required = min(length, max(1, min(score, HOP * 4)))
                    lo = max(0, context - length + required)
                    hi = min(score_stop - required, total - length)
                else:
                    # Late stationary diagnostic: two inputs share an anchor;
                    # further independent source starts can be disjoint or
                    # overlap partially. Do not force all eight sources active
                    # together. The Phase-2 pair remains comparable.
                    placement_anchor = (rng.randint(context, score_stop-1)
                                        if phase == 5 and source_slot >= 2 else anchor)
                    lo = max(0, placement_anchor - length + 1)
                    hi = min(placement_anchor, total - length)
                if lo > hi:
                    last_error = "No source placement supporting scored context"
                    break
                scene_start = rng.randint(lo, hi)
                crop = original[:, start:start+length].copy()
                # Common short edge taper for any artificially cut source,
                # regardless of semantic role. Preserve natural transients.
                fade = min(length // 2, round(cfg.taper_ms * RATE / 1000))
                if fade and start:
                    crop[:, :fade] *= np.linspace(0., 1., fade, dtype=np.float32)
                if fade and start + length < n:
                    crop[:, -fade:] *= np.linspace(1., 0., fade, dtype=np.float32)
                spatial = None
                if static_stereo:
                    # Keep native stereo intact except a common gain. For mono
                    # apply independent equal-power-ish attenuation, no boost.
                    if not source.native_stereo:
                        pan = rng.uniform(-1., 1.)
                        l, r = math.sqrt((1-pan)/2), math.sqrt((1+pan)/2)
                        norm = max(l, r)
                        crop *= np.asarray([l/norm, r/norm], np.float32)[:,None]
                        spatial = {"pan": pan, "left_gain": l/norm, "right_gain": r/norm}
                wave = np.zeros((2,total), np.float32)
                wave[:, scene_start:scene_start+length] = crop
                active, rms = _activity(wave[:, context:score_stop], cfg)
                if not active.any():
                    last_error = "No measurable scored signal in selected source"
                    break
                waves.append(wave)
                records.append({
                    "id": source.id, "component": component, "families": source.families,
                    "leakage_component": self.bank.leakage_component[source.id],
                    "role": source.role, "source_sha256": source.sha256,
                    "decoded_sha256": self.bank.decoded_hashes[source.id],
                    "native_rate": source.sample_rate, "native_interval": [source.start,source.end],
                    "source_crop_48k": [start,start+length],
                    "scene_interval_48k":[scene_start,scene_start+length],
                    "spatial": spatial, "native_stereo": source.native_stereo,
                    "native_scored_rms": float(np.sqrt(np.mean(wave[:,context:score_stop].astype(np.float64)**2))),
                    "active_scored_blocks": int(active.sum()), "edge_fade_samples": fade,
                    "active": active, "rms": rms})
            if len(waves) != len(selected):
                continue

            overlap = np.logical_and.reduce([r["active"] for r in records]) if len(waves) > 1 else records[0]["active"]
            pairwise = [{"source_indexes":[i,j],
                         "active_blocks":int((records[i]["active"]&records[j]["active"]).sum())}
                        for i in range(len(records)) for j in range(i+1,len(records))]
            concurrent = np.stack([r["active"] for r in records]).sum(0)
            # A 5 ms common active block suffices for very short transients;
            # a longer pair target requests up to 40 ms genuine overlap.
            overlap_min = min(16, *(r["active_scored_blocks"] for r in records))
            required = max(1, overlap_min // 2)
            if len(waves) > 1:
                measure = (max(q["active_blocks"] for q in pairwise)
                           if phase == 5 and len(waves)>2 else int(overlap.sum()))
                if measure < required:
                    last_error = "Insufficient measured simultaneous activity"
                    continue
            gains = np.ones(len(waves), np.float64)
            comparison = []
            if len(waves) == 2 and (phase == 2 or quiet_effect_db is not None):
                # Match over measured shared support only, attenuation only,
                # target symmetric random ratio unless explicit quiet test.
                levels = np.asarray([np.sqrt(np.mean(r["rms"][overlap]**2)) for r in records])
                if not np.isfinite(levels).all() or np.min(levels) <= 0:
                    last_error = "Unmeasurable common support"
                    continue
                ratio = rng.uniform(-cfg.comparable_ratio_db, cfg.comparable_ratio_db)
                if quiet_effect_db is not None:
                    ratio = quiet_effect_db if roles[0] == "effects" else -quiet_effect_db
                desired = np.asarray([10**(ratio/20),1.])
                gains = desired / levels
                gains /= max(gains)
                common_level_gain = 10**(rng.uniform(*cfg.source_gain_db)/20)
                gains *= common_level_gain
                comparison = {"desired_first_over_second_db": ratio,
                              "natural_overlap_rms": levels.tolist(),
                              "common_drawn_gain": common_level_gain}
            else:
                gains = np.asarray([10**(rng.uniform(*cfg.source_gain_db)/20) for _ in waves])
            target = np.zeros((3,2,total), np.float32)
            for j, (w, r, g) in enumerate(zip(waves, records, gains)):
                w *= np.float32(g)
                target[ROLES.index(r["role"])] += w
                r["source_gain"] = float(g)
            mixture = target.sum(axis=0)
            peak = max(float(np.abs(mixture).max()), float(np.abs(target).max()),
                    *(float(np.abs(w).max()) for w in waves))
            master = min(1., cfg.common_peak_limit / peak) if peak else 1.
            target *= np.float32(master)
            mixture = target.sum(axis=0)
            # A common final scale applies to every constituent and role.
            # Compute actual float mixture identity, not independently clipped
            # estimate. No amplitude restored using clean references.
            if not np.isfinite(mixture).all() or np.max(np.abs(mixture)) > cfg.common_peak_limit + 1e-6:
                raise ValueError("Common mastering failed range")
            if len(waves) > 1 and comparison:
                achieved = [float(np.sqrt(np.mean((r["rms"][overlap] * g * master)**2)))
                            for r, g in zip(records, gains)]
                comparison["achieved_overlap_rms"] = achieved
                comparison["achieved_first_over_second_db"] = 20*math.log10(achieved[0]/achieved[1])
            for r in records:
                del r["active"]
                del r["rms"]
            meta = {
                "schema": SCHEMA, "phase": phase, "split": split, "index": int(index),
                "seed": self.seed, "attempt":attempt, "roles":list(roles),
                "context_samples":context, "score_samples":score, "tail_samples":cfg.tail_samples,
                "overlapping_active_blocks":int(overlap.sum()),
                "pairwise_overlapping_active_blocks":pairwise,
                "max_concurrent_active_sources":int(concurrent.max(initial=0)),
                "sources":records, "common_mastering_gain":master,
                "mixture_peak":float(np.max(np.abs(mixture))), "comparison":comparison,
                "mixture_sha256":digest(mixture.tobytes()), "target_sha256":digest(target.tobytes()),
                "bank_index_sha256":[i["sha256"] for i in self.bank.indexes],
                "static_stereo":bool(static_stereo), "diagnostic":bool(diagnostic)}
            return Sample(mixture, target, context, score_stop, meta)
        raise ValueError(f"Frozen source selection failed after {cfg.max_attempts} geometry attempts: "
                         f"{[s.id for s,_ in selected]}: {last_error}")
