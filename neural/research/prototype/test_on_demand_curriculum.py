"""Synthetic non-musical engineering fixtures only; no learning evidence."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import wave

import numpy as np

from on_demand_curriculum import GeneratorConfig, OnDemandGenerator, SourceBank, HOP, ROLES


class GeneratorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.rows = []
        # Pure random broadband noise with deliberately independent waveforms
        # as geometry fixtures, not actual speech/music/effect recognition data.
        for split in ("train", "dev"):
            for role in ("speech", "effects"):
                for family in range(3):
                    for item in range(2):
                        key = f"{split}-{role}-{family}-{item}"
                        rng = np.random.default_rng(len(self.rows)+171)
                        rate = 16000 if item else 48000
                        n = rate * 2 + family * 223
                        pcm = rng.integers(-1800, 1800, (n, 1), dtype=np.int16)
                        channels = 2 if family == 2 else 1
                        if channels == 2:
                            pcm = np.column_stack([pcm[:,0],pcm[:,0]//2])
                        path = self.root / (key+".wav")
                        with wave.open(str(path), "wb") as f:
                            f.setnchannels(channels); f.setsampwidth(2)
                            f.setframerate(rate); f.writeframes(pcm.astype("<i2").tobytes())
                        self.rows.append({"id":key,"role":role,"family":f"{split}-{role}-{family}",
                            "split":split,"path":path.name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
                            "sample_rate":rate,"samples":n,"channels":channels,
                            "source_start_sample":123,"source_end_sample":n-123,
                            "provenance":{"scope":"non-musical deterministic synthetic test fixture"}})
        self.index = self.root/"index.json"
        self.write_index()
        self.bank = SourceBank.from_indexes([self.index],cache_bytes=4000000)
        self.cfg = GeneratorConfig(context_seconds=(.4,.5),score_seconds=(.5,.8),
                         source_gain_db=(-12.,0.))
        self.gen = OnDemandGenerator(self.bank,seed=72,config=self.cfg)
    def tearDown(self):
        self.temp.cleanup()
    def write_index(self):
        self.index.write_text(json.dumps({"records":self.rows}))
    def test_isolated_deterministic_variable_length(self):
        samples = [self.gen.sample(1,"train",i,roles=("speech",)) for i in range(6)]
        self.assertGreater(len({s.mixture.shape[-1] for s in samples}),1)
        self.assertEqual(len({s.metadata["sources"][0]["component"] for s in samples[:3]}),3)
        self.assertEqual(len({s.metadata["sources"][0]["id"] for s in samples}),6)
        for i,s in enumerate(samples):
            self.assertEqual(s.score_start % HOP, 0)
            self.assertEqual(s.score_stop % HOP, 0)
            self.assertGreaterEqual(s.mixture.shape[-1]-s.score_stop,511)
            self.assertTrue(np.array_equal(s.mixture, s.targets.sum(axis=0)))
            self.assertFalse(s.targets[1:].any())
            self.assertEqual(s.metadata,self.gen.sample(1,"train",i,roles=("speech",)).metadata)
    def test_pair_actual_common_support_and_gain(self):
        for i in range(4):
            s = self.gen.sample(2,"train",i,roles=("speech","effects"))
            self.assertTrue(np.array_equal(s.mixture,s.targets.sum(axis=0)))
            self.assertFalse(s.targets[1].any())
            self.assertGreater(s.metadata["overlapping_active_blocks"],0)
            actual = s.metadata["comparison"]["achieved_overlap_rms"]
            self.assertGreater(actual[0],0)
            self.assertLess(abs(20*np.log10(actual[0]/actual[1])),3.00001)
            self.assertLessEqual(s.metadata["common_mastering_gain"],1.)
            self.assertTrue(all(a["source_gain"]<=1 for a in s.metadata["sources"]))
            self.assertLessEqual(abs(s.mixture).max(),.980001)
    def test_split_and_phase_guards(self):
        with self.assertRaises(ValueError):
            self.gen.sample(3,"train",0)
        with self.assertRaises(ValueError):
            self.gen.sample(4,"train",0,static_stereo=True)
        with self.assertRaises(ValueError):
            self.gen.sample(1,"reserve",0,role="speech")
        with self.assertRaises(ValueError):
            self.gen.sample(2,"train",0,roles=("speech","effects"),quiet_effect_db=-12.)
        s=self.gen.sample(5,"train",1,roles=("speech","effects"),quiet_effect_db=-12.,static_stereo=True,diagnostic=True)
        self.assertAlmostEqual(s.metadata["comparison"]["achieved_first_over_second_db"],12.)
        self.assertTrue(np.array_equal(s.mixture,s.targets.sum(axis=0)))
    def test_explicit_dev_family(self):
        fam="dev-speech-2"
        a=self.gen.sample(1,"dev",0,roles=("speech",),family=fam)
        b=self.gen.sample(1,"dev",1,roles=("speech",),family=fam)
        self.assertEqual(a.metadata["sources"][0]["families"],(fam,))
        self.assertNotEqual(a.metadata["sources"][0]["id"],b.metadata["sources"][0]["id"])

    def test_native_geometry_interval_and_leakage(self):
        first=self.bank.rows[0]
        a=self.bank.decode(first)
        expected=int(np.ceil((first.end-first.start)*48000/first.sample_rate))
        self.assertEqual(a.shape,(2,expected))
        self.assertFalse(a.flags.writeable)
        dup=dict(self.rows[0],id="foreign-copy",split="dev",family="unknown-family")
        self.rows.append(dup); self.write_index()
        with self.assertRaisesRegex(ValueError,"Cross-split"):
            SourceBank.from_indexes([self.index])
    def test_alias_and_census(self):
        census=self.bank.census()
        self.assertEqual(census["train/speech"]["declared_families"],3)
        self.assertEqual(census["train/speech"]["records"],6)
        self.assertEqual(census["train/speech"]["independent_connected_components"],3)
        # Same source bytes in the same split may appear as two declared
        # intervals, but union-duration and independence must not double count.
        self.rows.append(dict(self.rows[0],id="overlap",source_start_sample=150))
        self.write_index()
        bank=SourceBank.from_indexes([self.index])
        self.assertAlmostEqual(bank.census()["train/speech"]["original_nonduplicated_seconds"],
                               census["train/speech"]["original_nonduplicated_seconds"])
    def test_same_parent_distinct_speaker_sampling_and_leakage(self):
        row=self.rows[0]
        self.rows.append(dict(row,id="different-exclusive-speaker",
                              family="train-speech-new-speaker",
                              source_start_sample=200))
        self.write_index()
        bank=SourceBank.from_indexes([self.index])
        self.assertNotEqual(bank.component[row["id"]],bank.component["different-exclusive-speaker"])
        self.assertEqual(bank.leakage_component[row["id"]],bank.leakage_component["different-exclusive-speaker"])
        census=bank.census()["train/speech"]
        self.assertEqual(census["sampling_family_components"],4)
        self.assertEqual(census["independent_connected_components"],3)
        self.assertEqual(len({bank.sample_family("train","speech",i,7)[1] for i in range(4)}),4)

    def test_canonical_speech_alias_split_rejection(self):
        self.rows[0]["family"]="speech-english-slr83-google-british-isles:sof_04415"
        self.rows[-1]["family"]="speech-english-slr83-google-british-isles/sof_04415"
        self.write_index()
        with self.assertRaisesRegex(ValueError,"Cross-split"):
            SourceBank.from_indexes([self.index])

    def test_hash_mismatch(self):
        self.rows[0]["sha256"]="0"*64; self.write_index()
        bank=SourceBank.from_indexes([self.index])
        with self.assertRaisesRegex(ValueError,"hash mismatch"):
            bank.decode(bank.by_id[self.rows[0]["id"]])

if __name__=="__main__":
    unittest.main()
