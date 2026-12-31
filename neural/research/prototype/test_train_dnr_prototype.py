"""Numerical, nonmusical method tests; no Torch, dataset or training."""
import argparse
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import types
import sys

import numpy as np
import train_dnr_prototype as p


class TrainerMethodTests(unittest.TestCase):
    def fixture(self, bg=0., cancel=False):
        n=960*4
        fg=np.zeros(n,dtype=np.float32);fg[960:2880]=.006
        back=np.zeros(n,dtype=np.float32);back[960:2880]=bg
        dx=np.full(n,.07,dtype=np.float32)
        mx=np.zeros(n,dtype=np.float32);mx[960:2880]=-.07 if cancel else .05
        t=np.repeat(np.stack((dx,mx,fg+back))[:,None,:],2,axis=1)
        x=t.sum(axis=0)
        events=[{"source_id":"physical-fixture","start_seconds":.02,"end_seconds":.06}]
        speech=[{"source_id":"dx","speaker_family":"speaker-fixture","start_seconds":0.,"end_seconds":.08}]
        music=[{"source_id":"mx","artist":"artist-fixture","album":"album-fixture","start_seconds":.02,"end_seconds":.06}]
        cut={"min_foreground_rms":.001,"min_nuisance_rms":.01,"max_foreground_to_nuisance_db":-6.,"max_background_rms":1e-4}
        return t,x,fg,back,events,speech,music,cut

    def calc(self, pred, fixture):
        t,x,fg,bg,ev,dx,mx,cut=fixture
        return p.metrics(pred,t,x,context=0,foreground=fg,background=bg,events=ev,cutoffs=cut,speech_events=dx,music_events=mx)

    def test_loud_background_cannot_certify_quiet_foreground(self):
        fixture=self.fixture(bg=.2);t,x,fg,bg,*_=fixture
        pred=t.copy();pred[2]-=fg[None,:]
        result=self.calc(pred,fixture)
        self.assertEqual(result["quiet_count"],0)
        self.assertEqual(result["quiet_strata"]["speech_and_music"]["count"],0)
        self.assertEqual(result["quiet_aggregate_strata"]["speech_and_music"]["count"],2)
        self.assertEqual(result["foreground_events"][0]["attributable_fg_windows"],0)

    def test_nuisance_cancellation_does_not_hide_both_roles(self):
        fixture=self.fixture(cancel=True);t,x,*_=fixture
        result=self.calc(t,fixture)
        self.assertEqual(result["quiet_strata"]["speech_and_music"]["count"],2)
        self.assertEqual(result["quiet_strata"]["speech_only"]["count"],0)
        self.assertEqual(result["quiet_strata"]["speech_and_music"]["error_sum"],0.)
        self.assertEqual(result["nuisance_events"]["speech"][0]["family"],"speaker-fixture")
        self.assertEqual(result["nuisance_events"]["music"][0]["family"],"artist-fixture")
        self.assertEqual(result["nuisance_absent_strata"]["speech_only"]["count"],2)

    def test_silence_not_success(self):
        fixture=self.fixture();t,x,*_=fixture
        initial=p.combine([self.calc(t*.1,fixture)])
        zero=p.combine([self.calc(t*0,fixture)])
        ok,checks=p.progress_gate(initial,zero,"full")
        self.assertFalse(ok);self.assertFalse(checks["beats_silence"])

    def test_fixed_schedule_and_pair_no_arbitrary_gain(self):
        record={"split":"train","scene":"000001","fg_events":[{"start_seconds":.1,"end_seconds":.2}]}
        self.assertEqual(p.schedule(record,7,2,4),p.schedule(record,7,2,4))
        self.assertTrue(all(i%240==0 and 0<=i<=p.FRAMES-p.SPAN for i in p.schedule(record,7,2,4)))
        scene=np.zeros((4,p.SPAN),np.float32);scene[1]=.75;scene[3]=.5
        self.assertIsNone(p.example(scene,0,"pairs",0)) # no clipping
        scene[1]=.1;pair=p.example(scene,0,"pairs",0)
        self.assertTrue(np.array_equal(pair[0][0],pair[0][1]))
        self.assertTrue(np.all(pair[1][1]==0))
        self.assertTrue(np.allclose(pair[0],.6))

    def test_blocked_family_groups_do_not_count_repeated_scenes(self):
        fixture=self.fixture();t,*_=fixture;m=self.calc(t,fixture)
        rows=[{"scene":"a","metrics":m},{"scene":"b","metrics":m}]
        r={"music_artists":["artist-fixture"],"music_ids":["mx"],"music_albums":["album-fixture"],"speech_families":["speaker-fixture"],"speech_paths":["dx"]}
        report=p.blocked_source_report(rows,{"a":r,"b":r})
        self.assertEqual(len(report["nuisance_connected_components"]),1)
        self.assertEqual(report["physical_families_with_single_fg"],1)
        self.assertEqual(report["quiet_physical_families_by_stratum"]["speech_and_music"],1)

    def test_gate_failure_precedes_torch_or_output(self):
        fake=types.ModuleType("dnr_local_poc")
        def reject(*args):raise ValueError("NO-GO controlled gate")
        fake.require_gate=reject
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"absent"
            args=argparse.Namespace(**{k:Path(tmp)/k for k in ("manifest","integrity","gate","review_evidence","netflix_metadata","hf_metadata","root")},output=out)
            with patch.dict(sys.modules,{"dnr_local_poc":fake}):
                with self.assertRaisesRegex(ValueError,"NO-GO controlled gate"):p.run(args)
            self.assertFalse(out.exists())

    def test_gate_anchored_bins_and_concurrent_exclusion(self):
        n=4000;scene=np.zeros((6,n),np.float32)
        scene[1]=.08;scene[2]=.05;scene[4,111:2031]=.004;scene[3]=scene[4];scene[0]=scene[1:4].sum(axis=0)
        target=np.repeat(scene[1:4,None,:],2,axis=1)
        ev={"source_id":"fg1","start_sample":111,"end_sample":2031,"start_seconds":111/48000,"end_seconds":2031/48000}
        role={"source_id":"n1","start_sample":0,"end_sample":n,"start_seconds":0.,"end_seconds":n/48000}
        record={"fg_events":[ev],"speech_events":[role],"music_events":[role]}
        def energy(j,a,b):return float(np.sqrt(np.mean(scene[j,a:b].astype(np.float64)**2)))
        bins=[[energy(j,a,a+960) for j in (4,1,2,5)] for a in (111,1071)]
        win={"source_id":"fg1","start_sample":111,"end_sample":2031,"individual_fg_attributable":True,"simultaneous_20ms_rms_bins":bins}
        verified={"foreground_windows":[win],"occupancy_windows":[]}
        cut={"min_foreground_rms":.001,"min_nuisance_rms":.01,"max_foreground_to_nuisance_db":-6.,"max_background_rms":.0001}
        physical,nuisance,eligible,pure=p.event_anchored_metrics(target,scene,record,verified,cut)
        self.assertEqual([e["start"] for e in eligible],[111,1071]);self.assertEqual(eligible[0]["speech_ids"],["n1"]);self.assertEqual(eligible[0]["music_ids"],["n1"]);self.assertEqual(physical[0]["quiet"]["speech_and_music"]["count"],2)
        self.assertEqual(physical[0]["quiet"]["speech_and_music"]["error_sum"],0.)
        # An intersecting onset is a marginal membership, not full-bin singleton.
        record["speech_events"]=[{**role,"source_id":"n1","start_sample":211}]
        _,_,partial,_=p.event_anchored_metrics(target,scene,record,verified,cut)
        self.assertFalse(partial[0]["single_speech_full"])
        self.assertTrue(partial[1]["single_speech_full"])
        self.assertTrue(partial[0]["single_music_full"])
        win["individual_fg_attributable"]=False
        physical,_,eligible,_=p.event_anchored_metrics(target,scene,record,verified,cut)
        self.assertFalse(eligible);self.assertEqual(physical[0]["concurrent_foreground_windows"],2)
        bins[0][0]=.1
        with self.assertRaisesRegex(ValueError,"energy bin changed"):p.event_anchored_metrics(target,scene,record,verified,cut)

    def test_actual_renderer_family_memberships_union_and_no_iid(self):
        # Numerical envelopes only; not actual renderer or audio qualification.
        families={"reviewed_foreground_families":{"fg1":"fg","fg2":"fg"},
            "reviewed_speakers":{"dx1":"speaker","dx2":"speaker"},
            "reviewed_music_artists":{"mx":"artist"},"reviewed_music_recordings":{"mx":"recording"}}
        data={"candidate":np.array([.1,.2,.05,.01]),"foreground":np.array([.1,.2,0.,0.]),
              "baseline":np.array([.3,.3,.3,.2]),"clean":np.array([.1,.2,0.,.01])}
        bins=[{"source_id":fg,"role":"speech_and_music","quiet":True,"speech_ids":dx,"music_ids":["mx"],"single_speech_full":len(dx)==1,"single_music_full":True,"start":a,"end":b}
              for fg,dx,a,b in (("fg1",["dx1"],0,480),("fg2",["dx1","dx2"],240,480))]
        pure=[{"source_id":"dx1","role":"speech","start":480,"end":960}]
        metrics=p.renderer_family_measurements(data,bins,pure,families)
        g={(x["axis"],x["family"],x["target"]):x for x in metrics}
        self.assertEqual(g["foreground","fg","quiet_physical"]["eligible_blocks"],2)
        self.assertEqual(g["speech","speaker","quiet_physical"]["eligible_blocks"],2)
        self.assertEqual(g["single_speech","speaker","quiet_physical"]["eligible_blocks"],2)
        self.assertEqual(g["music_recording","recording","quiet_physical"]["eligible_blocks"],2)
        self.assertEqual(g["speech","speaker","pure_nuisance"]["eligible_blocks"],1)
        report=p.renderer_family_report([{"scene":"a","actual_renderer":{"blocked_family_measurements":metrics}},
            {"scene":"b","actual_renderer":{"blocked_family_measurements":metrics}},{"scene":"missing"}])
        self.assertEqual(report["missing_renderer_scenes"],["missing"])
        grouped=next(x for x in report["groups"] if x["axis"]=="foreground" and x["target"]=="quiet_physical")
        self.assertEqual(grouped["eligible_blocks"],4);self.assertTrue(grouped["strict_retention"])
        self.assertEqual(grouped["scenes"],["a","b"])

    def test_exact_local_bytes_and_scope_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/"sample";path.write_bytes(b"numeric-fixture")
            self.assertEqual(p.exact_bytes(p.scoped_path(root,"sample"),15,p.sha(b"numeric-fixture")),b"numeric-fixture")
            with self.assertRaises(ValueError):p.scoped_path(root,"../sample")
            with self.assertRaises(ValueError):p.exact_bytes(path,15,"0"*64)
            if sys.platform!="win32":
                link=root/"alias";link.symlink_to(path)
                with self.assertRaises(ValueError):p.scoped_path(root,"alias")


if __name__=="__main__":unittest.main()
