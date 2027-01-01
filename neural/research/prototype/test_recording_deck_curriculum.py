"""Model-free exposure scheduling tests, no audio/network/model training."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import numpy as np

from on_demand_curriculum import Source, SourceBank, OnDemandGenerator, GeneratorConfig, digest
from recording_deck_curriculum import (
    RecordingDeckSourceBank, RecordingDeckOnDemandGenerator, recording_identity,
    exposure_summary,
)


def row(i, family, *, role="speech", split="train", raw=None, original=None, fsd=None):
    base = digest(str(i).encode()) if raw is None else raw
    detail = {"scope": "synthetic metadata-only geometry fixture"}
    if original:
        detail.update({"official_revision": "a"*40, "corpus": "speech-test", "source_path": original})
    if fsd:
        detail.update({"original_freesound_id": fsd})
    return Source(i, Path("/not-used/"+i), role, split, (family,), base, 48000,
                  48000, 1, 0, 48000, False, {"provenance": detail})


class RecordingDeckTests(unittest.TestCase):
    def setUp(self):
        stem = digest(b"same publisher stem")
        self.rows = [
            row("a1", "family-a", raw=stem, original="upstream-a"),
            row("a2", "family-a", raw=stem, original="upstream-a"),
            row("b1", "family-b", raw=stem, original="upstream-b"),
            row("c1", "family-c"),
            row("c2", "family-c"),
            row("c3", "family-c"),
            row("fx1", "family-fx1", role="effects", fsd="42"),
            row("fx2", "family-fx1", role="effects", fsd="42"),
            row("fx3", "family-fx2", role="effects"),
            row("dev1", "dev-family1", split="dev"),
            row("dev2", "dev-family1", split="dev"),
            row("dev3", "dev-fx1", role="effects", split="dev"),
            row("test1", "test-family", split="test"),
        ]
        self.bank = SourceBank(self.rows, [{"sha256": "fixture"}], cache_bytes=0, max_file_bytes=1)
        self.deck = RecordingDeckSourceBank(self.bank)

    def test_even_exact_original_family_deck(self):
        for role in ("speech", "effects"):
            for n in range(10):
                actual = self.deck.sample_family("train", role, 2*n, 17)
                expected = self.bank.sample_family("train", role, n, 17)
                self.assertEqual(actual, expected)

    def test_recordings_without_replacement_original_intervals(self):
        self.assertEqual(recording_identity(self.bank.by_id["a1"]),
                         recording_identity(self.bank.by_id["a2"]))
        self.assertNotEqual(recording_identity(self.bank.by_id["a1"]),
                            recording_identity(self.bank.by_id["b1"]))
        self.assertEqual(self.bank.leakage_component["a1"], self.bank.leakage_component["b1"])
        for role, n in (("speech", 5), ("effects", 2)):
            epoch = []
            for i in range(n):
                r, c = self.deck.sample_family("train", role, 2*i+1, 19)
                self.assertEqual(c, self.bank.component[r.id])
                epoch.append(recording_identity(r))
            self.assertEqual(len(set(epoch)), n)
            self.assertEqual(set(epoch), {recording_identity(r) for r in self.rows
                                        if r.role == role and r.split == "train"})
        samples = [self.deck.sample_family("train", "speech", 2*i+1, 19)[0] for i in range(10)]
        self.assertEqual({r.id for r in samples if r.id.startswith("a")}, {"a1", "a2"})

    def test_recording_deck_seed_and_role_independence(self):
        get = lambda seed: [self.deck.sample_family("train", "speech", 2*i+1, seed)[0].id
                            for i in range(20)]
        self.assertEqual(get(17), get(17))
        self.assertNotEqual(get(17), get(31))
        baseline = self.deck.sample_family("train", "speech", 3, 17)
        self.deck.sample_family("train", "effects", 13, 17)
        self.assertEqual(self.deck.sample_family("train", "speech", 3, 17), baseline)

    def test_exclusions_preserve_component_and_leakage(self):
        for i in range(8):
            # Same raw parent identifies a1/a2/b1 even though b1 is a separate
            # family. All remaining eligible sources belong to family c.
            s, c = self.deck.sample_family("train", "speech", i, 7,
                                         excluded_leakage=(self.bank.leakage_component["a1"],))
            self.assertEqual(c, self.bank.component["c1"])
        with self.assertRaises(ValueError):
            self.deck.sample_family("train", "speech", 1, 7,
                                  excluded=(self.bank.component["c1"],),
                                  excluded_leakage=(self.bank.leakage_component["a1"],))

    def test_prior_priority_exact_no_loss(self):
        priority = RecordingDeckSourceBank(self.bank, prior_exposed_ids=("a2", "b1"),
                                            prior_exposed_families=("family-a",))
        # First family draw prioritizes unseen c; later draws still traverse all.
        families = [priority.sample_family("train", "speech", 2*i, 21)[1] for i in range(3)]
        self.assertEqual(families[0], self.bank.component["c1"])
        self.assertEqual(set(families), {g for g,_ in self.bank.groups[("train","speech")]})
        recs = [recording_identity(priority.sample_family("train","speech",2*i+1,21)[0])
                for i in range(5)]
        self.assertTrue(all(x not in priority.prior_recordings for x in recs[:3]))
        self.assertEqual(len(set(recs)),5)
        no_old = RecordingDeckSourceBank(self.bank)
        for i in range(10):
            self.assertEqual(no_old.sample_family("train","speech",i,21),
                             self.deck.sample_family("train","speech",i,21))

    def test_cross_split_original_identity_rejected(self):
        rows = self.rows + [row("foreign", "foreign-family", split="dev", original="upstream-a")]
        separate = SourceBank(rows, [], cache_bytes=0, max_file_bytes=1)
        with self.assertRaisesRegex(ValueError, "original-recording leakage"):
            RecordingDeckSourceBank(separate)

    def test_development_explicit_family_and_other_phase_exact(self):
        cfg = GeneratorConfig(context_seconds=(.4,.4),score_seconds=(.5,.5),
                              source_gain_db=(-8.,-8.))
        def synthetic_decode(source):
            rng = np.random.default_rng(int(digest(source.id.encode())[:8],16))
            a = rng.uniform(-.08,.08,(2,48000)).astype(np.float32)
            self.bank.decoded_hashes[source.id] = digest(a.tobytes())
            return a
        with patch.object(self.bank,"decode",side_effect=synthetic_decode):
            original=OnDemandGenerator(self.bank,seed=11,config=cfg)
            alt=RecordingDeckOnDemandGenerator(self.bank,seed=11,config=cfg)
            for phase,split,i,kwargs in (
                (1,"dev",1,{"roles":("speech",)}),
                (1,"train",1,{"roles":("speech",),"family":"family-a"}),
                (2,"train",1,{"roles":("speech","effects")}),
            ):
                a,b=original.sample(phase,split,i,**kwargs),alt.sample(phase,split,i,**kwargs)
                self.assertEqual(a.metadata,b.metadata)
                self.assertTrue(np.array_equal(a.mixture,b.mixture))
                self.assertTrue(np.array_equal(a.targets,b.targets))
            for i in (0,1,2,3,9):
                a=alt.sample(1,"train",i,roles=("speech",))
                r=a.metadata["sources"][0]
                self.assertEqual(r["id"],self.deck.sample_family("train","speech",i,11)[0].id)
                self.assertEqual(a.metadata["selection_deck"]["deck"],"recording" if i%2 else "family")
                self.assertTrue(np.array_equal(a.mixture,a.targets.sum(0)))
            # Implicit roles rotate, maintaining their independent deck draws.
            a=alt.sample(1,"train",2)
            self.assertEqual(a.metadata["selection_deck"]["role_draw"],1)
            self.assertEqual(a.metadata["selection_deck"]["deck"],"recording")
            priority=RecordingDeckOnDemandGenerator(self.bank,seed=11,config=cfg,
                prior_exposed_ids=("a1","b1"))
            self.assertEqual(priority.sample(1,"TRAIN",0,role="DX").metadata,
                             priority.sample(1,"train",0,role="speech").metadata)

    def test_exposure_summary_skips_failed_steps(self):
        item={"score_seconds":.5,"metadata":{"sources":[{"role":"speech","id":"a1",
                "source_sha256":"hash","component":"a1"}],
                "selection_deck":{"deck":"recording","recording_identity":"original-a"}}}
        out=exposure_summary([{"step":1,"exposure":[item]},
                              {"attempt":2,"failed":[{"role":"effects"}],"exposure":[item]},
                              {"step":2,"exposure":[item]}])
        self.assertEqual(out["speech/recording"]["successful_draws"],2)
        self.assertEqual(out["speech/recording"]["unique_recording_keys"],1)
        self.assertEqual(out["speech/recording"]["scored_seconds"],1.)

if __name__=="__main__":
    unittest.main()
