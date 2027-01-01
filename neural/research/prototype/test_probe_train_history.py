"""Lightweight pure metadata and nonmusic numerical geometry tests only."""
import unittest
from pathlib import Path
import numpy as np
from on_demand_curriculum import Source,SourceBank
from probe_train_history import create_plan, frames, feature, summary_feature, SHORT,LONG, matched,donorize,compare,descriptive_donor_compare

def row(role,i,split="train",family=None,raw=None):
    return Source(f"{split}-{role}-{i}",Path("not-read"),role,split,
        (family or f"{split}-{role}-{i}",),raw or ("%064x"%(i+(1000 if role=="speech" else 2000)+(10000 if split!="train" else 0))),
        48000,96000,1,0,96000,False,{"provenance":{"scope":"metadata fixture"}})

class ProbeTests(unittest.TestCase):
    def test_plan_group_splits_no_dev(self):
        rows=[row(r,i) for r in ("speech","effects") for i in range(10)]
        rows += [row("speech",20,family="train-speech-0"),row("speech",21,"dev")]
        bank=SourceBank(rows,[{"sha256":"fixture"}],0,1024)
        a=create_plan(bank); b=create_plan(bank)
        self.assertEqual(a,b)
        self.assertEqual(a["available_groups"],{"speech":10,"effects":10})
        self.assertEqual(len(a["rows"]),20)
        self.assertTrue(all(x["id"].startswith("train-") for x in a["rows"]))
        self.assertEqual(len({x["group"] for x in a["rows"]}),20)
        self.assertEqual(bank.decode_count,0)
    def test_frame_no_future_and_history_silence(self):
        rng=np.random.default_rng(24)
        x=np.zeros((2,48000),np.float32); x[:,10000:35000]=rng.normal(0,.02,(2,25000))
        s,r,real,a,i=frames(x,12000,40080,(10000,35000))
        self.assertTrue((i*128+512>12000).all());self.assertTrue((i*128<40080).all())
        k=next(int(j) for j in i if j*128>15000)
        self.assertTrue(a[k-np.asarray(LONG)].all())
        y=x.copy();y[:,k*128+512:]=.4
        q,*_=frames(y,12000,40080,(10000,35000))
        self.assertTrue(np.array_equal(feature(s,k,SHORT),feature(q,k,SHORT)))
        self.assertTrue(np.array_equal(feature(s,k,LONG),feature(q,k,LONG)))
        self.assertEqual(feature(s,k,SHORT).shape,feature(s,k,LONG).shape)
        self.assertEqual(summary_feature(s,a,k,4).shape,summary_feature(s,a,k,32).shape)
        self.assertFalse(a[0]);self.assertEqual(real[0],0)
    def test_unrelated_blind_same_geometry(self):
        x=[]
        for r in ("speech","effects"):
            for i in range(3):
                group=f"{r}-{i}";v=np.arange(6).reshape(3,2)
                x.append({"role":r,"group":group,"id":group,"partition":"probe","primary":True,
                          "stratum":(1,),"frame":i,"current_recent":v,"older_taps":np.full((2,2),i)})
        z=donorize(matched(x,"probe"))
        self.assertEqual(len(z),6)
        self.assertTrue(all(a["group"]!=a["donor_group"] for a in z))
        self.assertTrue(all(np.array_equal(a["unrelated"][:6],a["current_recent"].ravel()) for a in z))
        self.assertTrue(all(a["alt_donor_group"] not in (a["donor_group"],a["group"]) for a in z))
        y=np.asarray([a["role"]=="speech" for a in z])
        d=descriptive_donor_compare(z,~y,y,"donor_group")
        self.assertIsNone(d["confidence95"])
        self.assertEqual(d["delta"],1.)
        self.assertLess(d["target_donor_connected_components"],len(z))
    def test_confidence_no_difference_is_not_positive(self):
        a={(r,str(i)):0.5 for r in ("speech","effects") for i in range(3)}
        z=compare(a,a)
        self.assertEqual(z["delta"],0)
        self.assertEqual(z["status"],"no_positive_information_at_this_resolution")
if __name__=="__main__": unittest.main()
