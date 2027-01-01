"""Metadata-only continuation contracts. No audio decoding, model inference or training."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from dataclasses import replace
from unittest.mock import patch, MagicMock

import train_expanded_curriculum as old
from on_demand_curriculum import SourceBank
from test_recording_deck_curriculum import row
from recording_deck_curriculum import recording_identity
from continue_expanded_curriculum import (
    PARENT_FILES, PARENT_LOSS, PARENT_SCOPE, contract_parent, validate_expansions,
    exposure_receipt, exposure_keys, contract_resume, model_and_optimizer, interval_stats,
    atomic_checkpoint, atomic_bytes, publish_evaluated_checkpoint, evaluated_due,
)


class ContinuationTests(unittest.TestCase):
    def setUp(self):
        self.panel=old.canonical([{"role":"speech","family":"f","index":0}])
        self.hashes={f:f+"_hash" for f in PARENT_FILES}
        self.pin={"dll":"X","profile":"Y","core":"Z"}
        self.indices=["a","b"]
        self.cfg={"scope":PARENT_SCOPE,"phase":1,"stage":"n1","loss":PARENT_LOSS,
                  "quiet_rms":old.QUIET_RMS,"seed":old.SEED,"dev_seed":old.SEED+79,
                  "music_replay_every":4,"parent_checkpoint_sha256":old.PARENT_N1,
                  "parent_step":720,"index_sha256":self.indices,"source_files":self.hashes,
                  "renderer":self.pin,"lr":.001}
        required=("independent_support","physical_retention","quiet_retention","nuisance_attenuation",
                  "no_invented_output","onsets","direction_if_supported","no_invalid_or_missing")
        self.evaluation={"summary":{"speech":1},"rows":[{"role":"speech","family":"f","index":0}],"unavailable":[],
                         "phase1_component_checks":{k:False for k in required},"phase1_component_pass":False}
        h=[{"attempt":1,"step":1,"exposure":[{"test":True}]}]
        self.state={"config":self.cfg,"step":1,"attempts":1,"history":h,
                    "panel_sha256":old.digest(self.panel),"evaluations":[{"step":1,"evaluation":self.evaluation}],
                    "torch_rng":"state","python_rng":"state"}
    def validate(self,state=None,panel=None,indices=None,hashes=None,pin=None,stage="n1"):
        return contract_parent(self.state if state is None else state,stage,self.panel if panel is None else panel,
                               self.indices if indices is None else indices,
                               self.hashes if hashes is None else hashes,
                               self.pin if pin is None else pin)
    def test_evaluated_parent_exact_bytes_and_stage(self):
        cfg,panel,ev=self.validate()
        self.assertEqual(cfg,self.cfg);self.assertEqual(ev,self.evaluation)
        with self.assertRaisesRegex(ValueError,"development plan bytes"):
            self.validate(panel=self.panel+b" ")
        with self.assertRaisesRegex(ValueError,"ordered parent base index"):
            self.validate(indices=["b","a"])
        with self.assertRaisesRegex(ValueError,"renderer"):
            self.validate(pin={**self.pin,"core":"different"})
        with self.assertRaisesRegex(ValueError,"code drift"):
            self.validate(hashes={**self.hashes,PARENT_FILES[0]:"different"})
        with self.assertRaisesRegex(ValueError,"original Phase-1"):
            self.validate(stage="n2")
        n2=copy.deepcopy(self.state)
        n2["config"].update(stage="n2",parent_checkpoint_sha256=old.PARENT_N2,parent_step=200,music_replay_every=1)
        self.assertEqual(self.validate(state=n2,stage="n2")[0]["stage"],"n2")
    def test_reject_unevaluated_or_invalid_history(self):
        s=copy.deepcopy(self.state);s["evaluations"][0]["step"]=0
        with self.assertRaisesRegex(ValueError,"evaluated parent"):
            self.validate(state=s)
        s=copy.deepcopy(self.state);s["history"][0]["attempt"]=2
        with self.assertRaisesRegex(ValueError,"chronology"):
            self.validate(state=s)
        s=copy.deepcopy(self.state);s["history"][0]["failed"]=[]
        with self.assertRaisesRegex(ValueError,"ambiguity"):
            self.validate(state=s)
    def test_additional_index_train_only(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"bank.json"
            p.write_text(json.dumps({"records":[{"split":"train"}]}))
            validate_expansions([p])
            for s in ("dev","validation","test","reserve"):
                p.write_text(json.dumps({"records":[{"split":"train"},{"split":s}]}))
                with self.assertRaisesRegex(ValueError,"training-only"):
                    validate_expansions([p])
    def test_resume_immutable_contract(self):
        cfg={"budget":800};prior=old.canonical({"ids":["a"]})
        s={**self.state,"config":cfg}
        self.assertEqual(contract_resume(s,cfg,self.panel,self.panel,prior,prior,800),(1,1))
        with self.assertRaisesRegex(ValueError,"changed data"):
            contract_resume(s,{"budget":801},self.panel,self.panel,prior,prior,801)
        with self.assertRaisesRegex(ValueError,"dev plan bytes drift"):
            contract_resume(s,cfg,b"bad",self.panel,prior,prior,800)
        with self.assertRaisesRegex(ValueError,"prior exposure"):
            contract_resume(s,cfg,self.panel,self.panel,b"bad",prior,800)
        with self.assertRaisesRegex(ValueError,"outside budget"):
            contract_resume(s,cfg,self.panel,self.panel,prior,prior,0)
    def test_actual_identity_receipt_dedup(self):
        aa=row("a1","fam1",original="original-a")
        # Prepared variants can have different family metadata and raw SHA;
        # their reviewed original identity must still join independent closure.
        ab=row("a2","different-fam",original="original-a")
        bb=row("b1","fam2",original="original-b")
        bank=SourceBank([aa,ab,bb],[],cache_bytes=0,max_file_bytes=1)
        def h(i,r,deck=None):
            m={"phase":1,"split":"train","context_samples":19200,"score_samples":24000,"tail_samples":720,
               "sources":[{"id":r.id,"role":r.role,"source_sha256":r.sha256,
                           "source_crop_48k":[0,24000],"scene_interval_48k":[12000,36000]}]}
            if deck:m["selection_deck"]={"deck":deck,"recording_identity":recording_identity(r)}
            return {"attempt":i,"step":i,"exposure":[{"role":r.role,"score_seconds":.5,"metadata":m}]}
        before=[h(1,aa)]
        after=[h(1,ab,"family"),h(2,ab,"recording"),h(3,bb,"recording"),
               {"attempt":4,"failed":[{"role":"speech"}]}]
        r=exposure_receipt(before,after,bank)
        self.assertEqual(r["combined"]["speech"]["recording_keys"],2)
        self.assertEqual(r["combined"]["speech"]["source_ids"],3)
        self.assertEqual(r["combined"]["speech"]["raw_assets"],3)
        self.assertEqual(r["combined"]["speech"]["independent_components"],2)
        self.assertEqual(r["combined"]["speech"]["successful_draws"],4)
        self.assertEqual(r["new_recording_keys_vs_parent"],{"speech":1})
        self.assertEqual(r["combined"]["speech/corpus:speech-test"]["recording_keys"],2)
        self.assertEqual(exposure_keys(before,bank),{"ids":["a1"],"families":["fam1"]})
        self.assertEqual(len(r["by_original_recording"]),2)
        self.assertEqual(len(r["by_source"]),3)
        changed=copy.deepcopy(after);changed[0]["exposure"][0]["metadata"]["sources"][0]["source_sha256"]="bad"
        with self.assertRaisesRegex(ValueError,"raw bytes changed"):
            exposure_receipt(before,changed,bank)
    def test_crop_and_original_interval_union(self):
        a=row("a","f",role="effects",fsd="41")
        pd=a.provenance["provenance"].copy();pd.update(publisher_sha256=a.sha256)
        a=replace(a,provenance={"provenance":pd})
        # Same native bytes, two declared exclusive/index intervals; overlap must
        # deduplicate in raw union, while index-level union remains separately visible.
        b=replace(a,id="b",start=12000,end=36000)
        rec=recording_identity(a)
        items=[(a,rec,"family",.5,(0,24000),24000),
               (a,rec,"recording",.5,(12000,36000),24000),
               (b,rec,"recording",.5,(0,24000),24000)]
        r=interval_stats(items)
        self.assertEqual(r["actual_source_crop_seconds_total"],1.5)
        self.assertEqual(r["unique_index_interval_seconds"],1.25)
        self.assertEqual(r["unique_raw_asset_interval_seconds"],.75)
        self.assertEqual(r["publisher_original_unique_seconds_verified_subset"],.75)
        self.assertEqual(r["publisher_original_fully_mapped_recordings"],1)
        # An unverified representation of the same recording means the original
        # union cannot be claimed for that identity; raw/index timing still valid.
        c=replace(b,id="c",sha256="9"*64,provenance={"provenance":{"original_freesound_id":"41"}})
        r=interval_stats(items+[(c,rec,"recording",.5,(0,24000),24000)])
        self.assertEqual(r["publisher_original_unique_seconds_verified_subset"],0)
        self.assertEqual(r["unresolved_or_mixed_coordinate_recordings"],1)
        # Two DnR annotations of the same source with known upstream offset:
        # upstream union is distinct from raw publisher coordinates.
        d=row("d","fd",original="upstream")
        pd=d.provenance["provenance"].copy();pd.update(annotation_start=0,annotation_end=48000,source_segment_start=12000)
        d=replace(d,provenance={"provenance":pd})
        e=replace(d,id="e",sha256="8"*64,provenance={"provenance":{**pd,"source_segment_start":24000}})
        q=recording_identity(d)
        r=interval_stats([(d,q,"family",.5,(0,24000),24000),(e,q,"recording",.5,(0,24000),24000)])
        self.assertEqual(r["dnr_upstream_annotated_unique_seconds_verified_subset"],.75)
        self.assertEqual(r["publisher_original_unique_seconds_verified_subset"],0)

    def test_model_optimizer_exact_parent_global_step(self):
        parent={"model":{"weights":"exact"},"optimizer":{"param_groups":[{"lr":.001}]},"step":7}
        head,opt=MagicMock(),MagicMock()
        with patch("continue_expanded_curriculum.Head",return_value=head) as head_cls, \
             patch("continue_expanded_curriculum.torch.optim.Adam",return_value=opt) as adam, \
             patch("continue_expanded_curriculum.old.verify_opt") as verify:
            returned=model_and_optimizer(parent,self.cfg)
            self.assertEqual(returned,(head,opt))
            head_cls.assert_called_once_with(48,1,phase=True,signed=True,frequency_layout="ordered")
            head.load_state_dict.assert_called_once_with(parent["model"],strict=True)
            opt.load_state_dict.assert_called_once_with(parent["optimizer"])
            verify.assert_called_once_with(head,opt,727)
            with self.assertRaisesRegex(ValueError,"LR drift"):
                model_and_optimizer(parent,{**self.cfg,"lr":.002})


class PublicationRecoveryTests(unittest.TestCase):
    def state(self,step=4,budget=5,cadence=2,*,evaluated=True):
        ev={"summary":{"speech":{"strict":[1,2]}},"unavailable":[],
            "phase1_component_checks":{"physical_retention":False},"phase1_component_pass":False}
        evs=[{"step":0,"global_step":100,"evaluation":ev}]
        if evaluated:
            evs.append({"step":step,"global_step":100+step,"evaluation":ev})
        return {"config":{"parent_global_step":100,"additional_update_budget":budget,"check_every":cadence},
                "step":step,"attempts":step,"evaluations":evs,
                "history":[{"attempt":i,"step":i,"exposure":[{"fixture":True}]} for i in range(1,step+1)]}

    def verify_publication(self,root,sha,step):
        m=json.loads((root/"metrics.json").read_text())
        self.assertEqual(m["checkpoint_sha256"],sha)
        self.assertEqual(m["verified_updates"],step)
        self.assertEqual(m["global_step"],100+step)
        self.assertEqual(old.sha(root/"current.pt"),sha)
        self.assertEqual(old.sha(root/f"evaluated-{step:06d}.pt"),sha)
        self.assertEqual((root/"metrics.json").read_bytes(),old.canonical(m))
        return m

    def test_crash_before_snapshot_then_idempotent_recovery(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);sha=atomic_checkpoint(root/"current.pt",self.state())
            (root/"evaluated-000004.pt.partial").write_bytes(b"torn temporary snapshot")
            (root/"metrics.json.partial").write_bytes(b"torn metrics")
            m=publish_evaluated_checkpoint(root,sha)
            self.assertEqual(m,self.verify_publication(root,sha,4))
            before={p.name:p.stat().st_mtime_ns for p in root.iterdir()}
            self.assertEqual(m,publish_evaluated_checkpoint(root,sha))
            self.assertEqual(before,{p.name:p.stat().st_mtime_ns for p in root.iterdir()})

    def test_crash_after_snapshot_before_metrics_and_corrupt_final_snapshot(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);sha=atomic_checkpoint(root/"current.pt",self.state())
            snap=root/"evaluated-000004.pt"
            atomic_bytes(snap,(root/"current.pt").read_bytes(),sha)
            self.assertFalse((root/"metrics.json").exists())
            publish_evaluated_checkpoint(root,sha)
            self.verify_publication(root,sha,4)
            # Reproduce direct-copy interruption leaving a corrupt final file;
            # metrics can also be stale despite a valid current checkpoint.
            snap.write_bytes(b"torn final snapshot")
            (root/"metrics.json").write_bytes(b"stale")
            publish_evaluated_checkpoint(root,sha)
            self.verify_publication(root,sha,4)

    def test_nonmultiple_final_evaluation_and_wrong_sha(self):
        self.assertTrue(evaluated_due(5,5,2));self.assertTrue(evaluated_due(4,5,2))
        self.assertFalse(evaluated_due(3,5,2));self.assertFalse(evaluated_due(6,5,2))
        self.assertFalse(evaluated_due(0,5,2))
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);sha=atomic_checkpoint(root/"current.pt",self.state(step=5))
            with self.assertRaisesRegex(ValueError,"SHA mismatch"):
                publish_evaluated_checkpoint(root,"0"*64)
            self.assertFalse((root/"evaluated-000005.pt").exists())
            self.assertFalse((root/"metrics.json").exists())
            publish_evaluated_checkpoint(root,sha)
            self.verify_publication(root,sha,5)

    def test_unevaluated_state_does_not_publish_and_rename_interruption(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);sha=atomic_checkpoint(root/"current.pt",self.state(evaluated=False))
            with self.assertRaisesRegex(ValueError,"latest evaluation"):
                publish_evaluated_checkpoint(root,sha)
            self.assertFalse((root/"metrics.json").exists())
            # Interruption immediately before rename cannot expose a partial final.
            output=root/"fixture.bin";output.write_bytes(b"previous")
            expected=old.digest(b"new complete bytes")
            with patch.object(Path,"replace",side_effect=OSError("simulated interruption")):
                with self.assertRaisesRegex(OSError,"simulated interruption"):
                    atomic_bytes(output,b"new complete bytes",expected)
            self.assertEqual(output.read_bytes(),b"previous")
            self.assertTrue((root/"fixture.bin.partial").exists())
            atomic_bytes(output,b"new complete bytes",expected)
            self.assertEqual(old.sha(output),expected)


if __name__=="__main__":unittest.main()
