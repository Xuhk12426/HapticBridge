"""Model-free synthetic nonmusical geometry/receipt test; no learning evidence."""
import hashlib,json,tempfile,unittest,wave
from pathlib import Path
import numpy as np
from unittest.mock import patch
from on_demand_curriculum import SourceBank,GeneratorConfig,canonical
from recording_deck_curriculum import RecordingDeckOnDemandGenerator
from paired_dx_replacement import freeze_pairs,PairedDXGenerator,PairedIntegrityError

class PairTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        rows=[]
        def make(key,role,family,value,seconds=2):
            n=int(48000*seconds)
            # Deterministic nonmusical constant-amplitude sign pattern.
            rng=np.random.default_rng(len(rows)+17)
            pcm=(rng.choice([-1,1],size=n)*value).astype("<i2")
            p=self.root/(key+".wav")
            with wave.open(str(p),"wb") as f:
                f.setnchannels(1);f.setsampwidth(2);f.setframerate(48000);f.writeframes(pcm.tobytes())
            rows.append(dict(id=key,path=p.name,role=role,split="train",family=family,
                sha256=hashlib.sha256(p.read_bytes()).hexdigest(),sample_rate=48000,samples=n,channels=1,provenance={"scope":"nonmusical synthetic engineering fixture"}))
        for family in range(3):
            for i in range(2):
                make(f"old-{family}-{i}","speech",f"old-{family}",2000)
                make(f"candidate-{family}-{i}","speech",f"new-{family}",2000)
        make("quiet","speech","quiet-unique",1,.25)
        make("fx","effects","fx",1900)
        make("mx","music","mx",1600)
        self.candidate=[r["id"] for r in rows if r["id"].startswith("candidate")]
        self.oldpath=self.root/"old.json"; self.newpath=self.root/"new.json"
        self.oldpath.write_text(json.dumps({"records":[r for r in rows if r["id"] not in self.candidate+["quiet"]]}))
        self.newpath.write_text(json.dumps({"records":[r for r in rows if r["id"] in self.candidate]}))
        self.quietpath=self.root/"quiet.json"
        self.quietpath.write_text(json.dumps({"records":[r for r in rows if r["id"]=="quiet"]}))
        self.old=SourceBank.from_indexes([self.oldpath])
        self.both=SourceBank.from_indexes([self.oldpath,self.newpath])
        self.quietbank=SourceBank.from_indexes([self.oldpath,self.quietpath])
        self.g=RecordingDeckOnDemandGenerator(self.old,seed=101,
             config=GeneratorConfig(context_seconds=(.4,.5),score_seconds=(.5,.7),source_gain_db=(-6.,0.)))
        self.tol=dict(seed=77,max_db=1.,max_occ=.2,max_history=.25,max_peak_db=1.,max_quiet_occ=.2,windows=8)
    def tearDown(self):
        self.tmp.cleanup()
    def test_pair_identity_and_frozen_receipt(self):
        plan=freeze_pairs(self.g,self.both,self.candidate,list(range(6)),**self.tol)
        again=freeze_pairs(self.g,self.both,self.candidate,list(range(6)),**self.tol)
        self.assertEqual(canonical(plan),canonical(again))
        self.assertTrue(any(s["replacement"] for s in plan["slots"]))
        repl=[s for s in plan["slots"] if s["replacement"]]
        self.assertEqual(len({s["control_recording"] for s in repl}),len(repl))
        self.assertEqual(len({s["replacement"]["recording_identity"] for s in repl}),len(repl))
        self.assertEqual(len(set(plan["group_pairs"].values())),len(plan["group_pairs"]))
        c=PairedDXGenerator(self.g,self.both,plan,"control")
        t=PairedDXGenerator(self.g,self.both,plan,"candidate")
        for idx in range(6):
            a=self.g.sample(1,"train",idx,roles=("speech",))
            b=c.sample(1,"train",idx,roles=("speech",))
            d=t.sample(1,"train",idx,roles=("speech",))
            self.assertTrue(np.array_equal(a.mixture,b.mixture))
            self.assertEqual(a.metadata,b.metadata)
            self.assertEqual((a.score_start,a.score_stop),(d.score_start,d.score_stop))
            self.assertEqual(a.metadata["common_mastering_gain"],d.metadata["common_mastering_gain"])
            self.assertEqual(a.metadata["sources"][0]["scene_interval_48k"],d.metadata["sources"][0]["scene_interval_48k"])
            self.assertEqual(a.metadata["sources"][0]["source_gain"],d.metadata["sources"][0]["source_gain"])
            self.assertTrue(np.array_equal(d.mixture,d.targets.sum(axis=0)))
        for role in ("effects","music"):
            for idx in range(3):
                b=c.sample(1,"train",idx,roles=(role,))
                d=t.sample(1,"train",idx,roles=(role,))
                self.assertTrue(np.array_equal(b.mixture,d.mixture))
                self.assertEqual(b.metadata,d.metadata)
        with self.assertRaises(PairedIntegrityError):
            t.sample(1,"train",99,roles=("speech",))
        with patch.object(self.g,"sample",side_effect=ValueError("original failure")):
            with self.assertRaises(PairedIntegrityError):
                t.sample(1,"train",0,roles=("speech",))
            with self.assertRaises(PairedIntegrityError):
                c.sample(1,"train",0,roles=("speech",))
            with self.assertRaises(ValueError):
                t.sample(1,"train",99,roles=("speech",))
            with self.assertRaises(ValueError):
                t.sample(1,"train",0,roles=("effects",))
    def test_impossible_candidate_falls_back_both(self):
        plan=freeze_pairs(self.g,self.quietbank,["quiet"],list(range(2)),**self.tol)
        self.assertTrue(all(s["replacement"] is None for s in plan["slots"]))
        t=PairedDXGenerator(self.g,self.quietbank,plan,"candidate")
        for i in range(2):
            a=self.g.sample(1,"train",i,roles=("speech",))
            b=t.sample(1,"train",i,roles=("speech",))
            self.assertTrue(np.array_equal(a.mixture,b.mixture))
            self.assertEqual(a.metadata,b.metadata)
        with self.assertRaises(ValueError):
            freeze_pairs(self.g,self.both,["old-0-0"],list(range(2)),**self.tol)
        with self.assertRaisesRegex(ValueError,"unreviewed"):
            freeze_pairs(self.g,self.both,self.candidate[:-1],list(range(2)),**self.tol)

if __name__=="__main__": unittest.main()
