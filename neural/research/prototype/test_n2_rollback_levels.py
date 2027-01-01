"""Model-free plan/selection/accounting fixtures; no training or real media decode."""
import copy
from pathlib import Path
import unittest
from unittest.mock import patch
import numpy as np

from on_demand_curriculum import Source, SourceBank, GeneratorConfig, digest
from n2_level_plan import build_plan, private_plan_bytes
from n2_shared_level_sampler import N2SharedLevelGenerator
from train_n2_rollback_levels import actual_balance_receipt


def fixture():
    rows=[];qa={}
    for role in ("music","effects"):
        for l,rms in enumerate((-30.,-20.)):
            for occ in (.5,.9):
                for i in range(3):
                    ident=f"{role}-{l}-{occ}-{i}"
                    rows.append((ident,role,rms,occ))
        if role=="effects":rows.append(("quiet-tail",role,-55.,.1))
        else:rows.append(("rare-low-music",role,-40.,.5))
    sources=[]
    for ident,role,rms,occ in rows:
        sha=digest(ident.encode())
        sources.append(Source(ident,Path("/unopened/"+ident),role,"train",(ident,),sha,
                              48000,48000,1,0,48000,False,{"provenance":{"collection":"fixture"}}))
        qa[ident]={"windows":[{"native_scored_rms_dbfs":rms,"post_gain_scored_rms_dbfs":rms-12.,
                              "active_scored_fraction":occ} for _ in range(8)]}
    held=Source("held",Path("/never-open"),"music","dev",("held",),"8"*64,48000,48000,1,0,48000,False,
                {"provenance":{"collection":"fixture"}})
    bank=SourceBank([*sources,held],[],cache_bytes=0,max_file_bytes=1)
    return bank,qa


class N2RollbackPlanTests(unittest.TestCase):
    def setUp(self):
        self.bank,self.qa=fixture()
        self.plan=build_plan(self.bank,self.qa,"fixture",{"windows":8})
        self.cfg=GeneratorConfig(context_seconds=(.4,.4),score_seconds=(.5,.5))

    def test_common_support_no_forced_quiet_or_sparse(self):
        p=self.plan
        self.assertTrue(p.receipt["shared_arm_viable"])
        self.assertEqual(set(p.strata),{("-35..-25",".25..75"),("-35..-25",">=.75"),
                                       ("-25..-15",".25..75"),("-25..-15",">=.75")})
        self.assertEqual(p.receipt["unconditional_arm_quiet_and_sparse"]["effects"]["quiet_native_median_lt45"]["recordings"],1)
        self.assertTrue(all("raw:"+digest(b"quiet-tail") not in recs for recs in p.assignments["effects"].values()))
        self.assertEqual(digest(private_plan_bytes(p)),p.plan_sha256)
        with self.assertRaisesRegex(ValueError,"full eligible"):
            build_plan(self.bank,{k:v for k,v in self.qa.items() if k!="quiet-tail"},"fixture",{})

    def test_sparse_joint_occupancy_merges_level(self):
        q=copy.deepcopy(self.qa)
        for k,v in q.items():
            if k.startswith("music-0-0.9"):
                for w in v["windows"]:w["active_scored_fraction"]=.5
        p=build_plan(self.bank,q,"fixture",{})
        # Only one supported occupancy group in this level: merge rather than
        # forcing effects and music into that one activity stratum.
        self.assertIn(("-35..-25",None),p.strata)

    def test_same_target_both_roles_and_deterministic_decks(self):
        a=N2SharedLevelGenerator(self.bank,self.plan,79,self.cfg)
        b=N2SharedLevelGenerator(self.bank,self.plan,79,self.cfg)
        for i in range(20):
            x=a.select_shared("effects",i);y=a.select_shared("music",i)
            self.assertEqual(x[1:3],y[1:3])
            self.assertEqual(x,b.select_shared("effects",i))
            self.assertEqual(x[0].role,"effects");self.assertEqual(y[0].role,"music")
        # The unconditional mixed arm's complete family deck retains tails;
        # no claim every tail appears in short budgets.
        r=[a.ordinary.deck_bank.sample_family("train","effects",i,79)[0].id for i in range(40)]
        self.assertIn("quiet-tail",r)

    def test_natural_geometry_miss_fallback_same_source_and_receipt(self):
        def decode(row):
            self.assertEqual(row.split,"train")
            # Deliberately quiet synthetic engineering fixture so common native
            # level is missed; no force-match or source replacement is allowed.
            a=np.full((2,48000),.001,np.float32)
            self.bank.decoded_hashes[row.id]=digest(a.tobytes())
            return a
        with patch.object(self.bank,"decode",side_effect=decode):
            g=N2SharedLevelGenerator(self.bank,self.plan,79,self.cfg)
            history=[]
            for index in (0,1):
                samples=[]
                for role in ("music","effects"):
                    s=g.sample(1,"train",index,roles=(role,))
                    m=s.metadata;d=m["selection_deck"]
                    self.assertTrue(.0<m["sources"][0]["source_gain"]<=1.0)
                    self.assertTrue(np.array_equal(s.targets.sum(0),s.mixture))
                    if index==1:
                        expected=g.select_shared(role,0)[0].id
                        self.assertEqual(m["sources"][0]["id"],expected)
                        self.assertFalse(d["matched_native_stratum"])
                        self.assertEqual(d["candidate_natural_placements_attempted"],2)
                        self.assertEqual(d["selected_candidate"],0)
                    samples.append({"role":role,"score_seconds":(s.score_stop-s.score_start)/48000,"metadata":m})
                history.append({"step":index+1,"exposure":samples})
            r=actual_balance_receipt(history,self.bank,self.plan,previous_step=1)
            for role in ("effects","music"):
                self.assertEqual(r[role]["successful_draws"],2)
                self.assertEqual(r[role]["shared_draws"],1)
                self.assertEqual(r[role]["matched_native_strata"],0)
                self.assertEqual(sum(r[role]["target_vs_achieved_strata"].values()),1)
                self.assertIn("common_mastering_gain",r[role])
                self.assertEqual(r[role]["reference_local_step"],1)
                self.assertLessEqual(r[role]["new_independent_components_since_reference"],1)


if __name__=="__main__":unittest.main()
