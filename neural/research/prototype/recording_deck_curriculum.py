"""Supplementary Phase-1 training exposure only, preserving the original generator.

Alternates independent family and recording decks within each semantic role.
A recording is a reviewed original source, not an arbitrary interval/crop ID.
This module does not modify source rights, existing split/leakage closure, waveform
generation, curriculum gates, optimizer, or development/test scheduling.
"""
from __future__ import annotations

from collections import defaultdict
import re

from on_demand_curriculum import (
    SourceBank, OnDemandGenerator, GeneratorConfig, canonical_family,
    _rng, _role, _split, digest,
)

SCHEMA = "HB-PHASE1-ALTERNATING-RECORDING-DECK-1"


def recording_identity(row):
    """Use attributable original identity where producer supplies reviewed data.

    DnR exclusive speech intervals from different original files may share one
    published stem. Do not collapse them to one recording for exposure. Conversely,
    repeated intervals of one original speech file or FSD clip must not increase
    that recording's relative probability. Exact source identities are scoped to
    known corpus metadata. Asset/family split guards remain the SourceBank's job.
    """
    p = row.provenance if isinstance(row.provenance, dict) else {}
    detail = p.get("provenance", {})
    detail = detail if isinstance(detail, dict) else {}
    revision = detail.get("official_revision") or detail.get("official_dnr_revision")
    original = detail.get("source_path") or detail.get("upstream_source_path")
    corpus = detail.get("corpus") or detail.get("upstream_corpus")
    if (row.role == "speech" and isinstance(revision, str)
            and re.fullmatch("[0-9a-f]{40}", revision)
            and isinstance(corpus, str) and corpus.startswith("speech-")
            and isinstance(original, str) and original.strip()):
        # Avoid exposing an upstream filesystem path in the training receipt.
        return "dnr-original-speech:" + digest(original.encode())
    fsd = detail.get("original_freesound_id") or detail.get("fsd_clip_id")
    if (row.role == "effects" and isinstance(fsd, (str, int))
            and re.fullmatch("[0-9]+", str(fsd))):
        return "freesound:" + str(int(fsd))
    parent = p.get("parent_sha256") or detail.get("parent_sha256")
    if isinstance(parent, str) and re.fullmatch("[0-9a-f]{64}", parent):
        return "raw:" + parent
    return "raw:" + row.sha256


class RecordingDeckSourceBank:
    """Read-through sampling adapter; it never constructs or changes media rows.

    Each role's even draws retain the original family sampler. Its odd draws
    traverse a shuffled recording deck without replacement in an epoch when
    exclusions remain fixed (as in isolated Phase 1). Multiple eligible rows
    of the same recording rotate by epoch. Explicit family requests and
    non-training requests preserve exactly the original SourceBank behavior.

    Optional prior exposures are a frozen, immutable resume input. At epoch zero,
    stable-partition the seeded order so unseen recordings/components are visited
    first, while retaining every eligible recording/component in that pass.
    This does not modify dev scoring or guarantee successful geometry/updates.
    """
    def __init__(self, bank: SourceBank, *, prior_exposed_ids=(), prior_exposed_families=()):
        self.base = bank
        self.recording_by_id = {r.id: recording_identity(r) for r in bank.rows}
        self._recordings = {}
        owners = {}
        for key, groups in bank.groups.items():
            by_recording = defaultdict(list)
            for component, rows in groups:
                for row in rows:
                    rec = self.recording_by_id[row.id]
                    previous = owners.setdefault(rec, row.split)
                    if previous != row.split:
                        raise ValueError(f"Cross-split original-recording leakage: {rec}")
                    by_recording[rec].append((row, component))
            self._recordings[key] = tuple(
                (r, tuple(sorted(v, key=lambda pair: pair[0].id)))
                for r, v in sorted(by_recording.items())
            )
        old_ids = frozenset(prior_exposed_ids)
        old_families = frozenset(canonical_family(f) for f in prior_exposed_families)
        self.prior_recordings = frozenset(self.recording_by_id[i] for i in old_ids
                                           if i in self.recording_by_id)
        self.prior_components = frozenset(
            bank.component[row.id] for row in bank.rows
            if row.id in old_ids or bank.component[row.id] in old_families
            or old_families.intersection(row.families)
        )
        self._family_priority_cache = {}

    def __getattr__(self, name):
        return getattr(self.base, name)

    def _family_draw(self, split, role, draw, seed):
        """Map first-epoch draw to exact base draw, optionally prioritize unseen.

        Same original seeded family deck (without replacement), stably partitioned
        only when prior family exposure is known. Original recording selection
        inside a family remains delegated to the base implementation.
        """
        if not self.prior_components:
            return draw
        groups = self.base.groups.get((_split(split), _role(role)), ())
        if not groups or draw >= len(groups):
            return draw
        cache_key = (split, role, int(seed))
        if cache_key not in self._family_priority_cache:
            deck = list(range(len(groups)))
            _rng(seed, "family_deck", split, role, 0).shuffle(deck)
            order = sorted(range(len(deck)),
                           key=lambda i: groups[deck[i]][0] in self.prior_components)
            self._family_priority_cache[cache_key] = tuple(order)
        return self._family_priority_cache[cache_key][draw]

    def _eligible_recordings(self, split, role, excluded, excluded_leakage):
        # The adapter never weakens SourceBank's component or raw overlap guard.
        result = []
        for rec, pairs in self._recordings.get((_split(split), _role(role)), ()):
            eligible = tuple((r, c) for r, c in pairs if c not in excluded
                             and self.base.leakage_component[r.id] not in excluded_leakage)
            if eligible:
                result.append((rec, eligible))
        return result

    def _recording_choice(self, split, role, draw, seed, *, excluded, excluded_leakage):
        available = self._eligible_recordings(split, role, excluded, excluded_leakage)
        if not available:
            raise ValueError(f"No independent recording available for {split}/{role}")
        epoch, offset = divmod(draw, len(available))
        # Sorted original-identity deck; seed independent per role/epoch.
        order = list(range(len(available)))
        _rng(seed, "phase1_recording_deck", _split(split), _role(role), epoch).shuffle(order)
        if epoch == 0 and self.prior_recordings:
            order.sort(key=lambda i: available[i][0] in self.prior_recordings)
        rec, rows = available[order[offset]]
        # Repeated intervals, alternate representations of one original recording:
        # each recording contributes exactly one slot per recording-deck epoch.
        cycle, within = divmod(epoch, len(rows))
        variants = list(range(len(rows)))
        _rng(seed, "phase1_recording_variant", _split(split), _role(role), rec, cycle).shuffle(variants)
        row, component = rows[variants[within]]
        return row, component

    def sample_family(self, split, role, draw, seed, *, excluded=(), excluded_leakage=(), family=None):
        if _split(split) != "train" or family is not None:
            return self.base.sample_family(split, role, draw, seed, excluded=excluded,
                                           excluded_leakage=excluded_leakage, family=family)
        draw = int(draw)
        if draw < 0:
            raise ValueError("Nonnegative schedule index required")
        deck_draw, parity = divmod(draw, 2)
        if parity == 0:
            mapped = self._family_draw(split, role, deck_draw, seed)
            return self.base.sample_family(split, role, mapped, seed, excluded=excluded,
                                           excluded_leakage=excluded_leakage)
        return self._recording_choice(split, role, deck_draw, seed, excluded=frozenset(excluded),
                                      excluded_leakage=frozenset(excluded_leakage))

    def exposure_metadata(self, split, role, draw, seed, row_id):
        deck_draw, parity = divmod(int(draw), 2)
        if parity == 0:
            mapped = self._family_draw(split, role, deck_draw, seed)
            count = len(self.base.groups[(_split(split), _role(role))])
            epoch, offset = divmod(mapped, count)
        else:
            mapped = deck_draw
            count = len(self._recordings[(_split(split), _role(role))])
            epoch, offset = divmod(deck_draw, count)
        return {
            "schema": SCHEMA,
            "deck": "family" if parity == 0 else "recording",
            "role_draw": int(draw),
            "deck_draw": deck_draw,
            "mapped_base_draw": mapped if parity == 0 else None,
            "deck_epoch": epoch,
            "deck_offset": offset,
            "deck_size": count,
            "recording_identity": self.recording_by_id[row_id],
            "prior_recording_exposure": self.recording_by_id[row_id] in self.prior_recordings,
            "prior_component_exposure": self.base.component[row_id] in self.prior_components,
        }


class RecordingDeckOnDemandGenerator(OnDemandGenerator):
    """Attach the recording deck only for train Phase 1 without family override."""
    def __init__(self, bank: SourceBank, seed=17021, config=GeneratorConfig(), *,
                 prior_exposed_ids=(), prior_exposed_families=()):
        # Keep original public attributes intact for existing research callers.
        super().__init__(bank, seed=seed, config=config)
        self.deck_bank = RecordingDeckSourceBank(
            bank, prior_exposed_ids=prior_exposed_ids,
            prior_exposed_families=prior_exposed_families)
        self.phase1 = OnDemandGenerator(self.deck_bank, seed=seed, config=config)

    def sample(self, phase, split, index, *, roles=None, role=None, family=None, **kwargs):
        if phase != 1 or _split(split) != "train" or family is not None:
            return super().sample(phase, split, index, roles=roles, role=role,
                                  family=family, **kwargs)
        sample = self.phase1.sample(phase, split, index, roles=roles, role=role,
                                    family=family, **kwargs)
        # Base generator uses per-role draw for implicit role rotation and index
        # itself for explicit role scheduling. No global mutable exposure cursor.
        if roles is None and role is None:
            available = sum(bool(self.bank.groups.get(("train", r)))
                            for r in ("speech", "music", "effects"))
            draw = int(index) // available
        else:
            draw = int(index)
        source = sample.metadata["sources"][0]
        sample.metadata["selection_deck"] = self.deck_bank.exposure_metadata(
            _split(split), source["role"], draw, self.seed, source["id"])
        return sample


def exposure_summary(history):
    """Summarize successful exposures only from existing trainer history.

    Distinguish nominal draw count from genuine optimizer-update exposure. Failed
    draws have no exposure record; don't count them or infer independent families
    from the number of crops. Old, non-deck samples still count as legacy.
    """
    counters = defaultdict(lambda: {
        "draws": 0, "recording_ids": set(), "source_ids": set(),
        "components": set(), "seconds": 0.0})
    for step in history:
        if "step" not in step or "failed" in step:
            continue
        for sample in step.get("exposure", ()):
            meta = sample["metadata"]
            deck = meta.get("selection_deck", {})
            for source in meta["sources"]:
                key = (source["role"], deck.get("deck", "legacy"))
                a = counters[key]
                a["draws"] += 1
                a["recording_ids"].add(deck.get("recording_identity", source["source_sha256"]))
                a["source_ids"].add(source["id"])
                a["components"].add(source["component"])
                a["seconds"] += float(sample["score_seconds"])
    return {f"{role}/{deck}": {
        "successful_draws": a["draws"],
        "unique_recording_keys": len(a["recording_ids"]),
        "unique_source_ids": len(a["source_ids"]),
        "sampling_family_components": len(a["components"]),
        "scored_seconds": a["seconds"],
    } for (role, deck), a in sorted(counters.items())}
