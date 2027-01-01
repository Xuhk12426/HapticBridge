"""Pure numerical/metadata fixture checks; no source decode or neural training."""
import unittest
from pathlib import Path
import numpy as np
from on_demand_curriculum import Source,SourceBank
from audit_n1_residual_mechanism import make_plan,projections,per_hop,one_projection,matched_hop_summary
from probe_train_history import create_plan

def row(role,i,split="train"):
    return Source(f"{split}-{role}-{i}",Path("not-read"),role,split,
        (f"{split}-{role}-{i}",),"%064x"%(i+(1000 if role=="speech" else 2000)+(10000 if split!="train" else 0)),
        48000,96000,1,0,96000,False,{"provenance":{"scope":"fixture"}})
class AuditTests(unittest.TestCase):
    def test_projection_signed_and_silent(self):
        x=np.array([[1.,2.],[0.,0.],[1.,0.]])
        y=np.array([[-.5,-1.],[.1,.2],[.6,.8]])
        p=projections(x,y)
        np.testing.assert_allclose(p["signed_gain"],[-.5,0.,.6])
        np.testing.assert_allclose(p["orthogonal_energy"],[0.,.05,.64])
        self.assertEqual(p["support"].tolist(),[True,False,True])
        self.assertIsNone(one_projection(x[1],y[1])["signed_gain"])
    def test_stereo_hop_alignment(self):
        x=np.ones((2,720),dtype=np.float32)*.01;y=x.copy();y[:,240:480]*=.25
        p=per_hop(x,y,240,720)
        np.testing.assert_allclose(p["signed_gain"],[.25,1.])
        np.testing.assert_allclose(p["energy_ratio"],[.0625,1.])
    def test_h3_exclusion_no_decode(self):
        rows=[row(r,i) for r in ("speech","effects") for i in range(70)]+[row("speech",2,"dev")]
        bank=SourceBank(rows,[{"sha256":"fixture"}],0,1024)
        h3=create_plan(bank);p=make_plan(bank,h3,{"by_source":[],"by_original_recording":[]})
        self.assertEqual(p["count_per_role"],6)
        self.assertFalse({x["group"] for x in h3["rows"]}&{x["group"] for x in p["rows"]})
        self.assertTrue(all(x["id"].startswith("train-") for x in p["rows"]))
        self.assertEqual(bank.decode_count,0)
    def test_hop_matching_support(self):
        rows=[]
        for role in ("speech","effects"):
            for i in range(2):
                rows.append({"role":role,"group":f"{role}-{i}","hop":0,"active_input":True,
                     "quiet_input":True,"corpus":role,"stratum":(0,0,1,1,1),
                     "arms":{"test":{k:float(role=="effects") for k in
                        ("signed_gain","orthogonal_relative","energy_ratio","output_rms")}}})
        m=matched_hop_summary(rows,["test"])
        self.assertEqual(m["matched_input_hops"],4)
        self.assertEqual(m["common_support_family_macro"]["test"]["gain_gap_fx_minus_speech"],1.)
if __name__=="__main__":unittest.main()
