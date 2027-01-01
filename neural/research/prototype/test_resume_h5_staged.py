"""Recovery-only synthetic fixtures; no actual WAV decoding or readout fitting."""
import unittest,tempfile
from pathlib import Path
import numpy as np
from resume_h5_staged import staged_one,safe,restore_features,save_atomic
from on_demand_curriculum import canonical
class RecoveryFixtures(unittest.TestCase):
 def test_nonzero_draw_is_preserved_and_only_target_collected(self):
  rows=[dict(id=str(i),status="available",role="speech") for i in range(5)]
  calls=[]
  def collector(bank,pl,heads):
   rr=[];cc=[]
   for draw,r in enumerate(pl):
    if r["status"]=="available":calls.append(draw);rr.append(r|{"draw":draw})
    cc.append(r)
   return rr,cc
  rr,c=staged_one(collector,None,rows,None,3)
  self.assertEqual(calls,[3]);self.assertEqual(rr[0]["draw"],3);self.assertEqual(c,rows[3])
 def test_json_float64_roundtrip(self):
  x=np.random.default_rng(2).normal(size=24);v=np.nextafter(1.,2.)
  row={"stratum":(1,2,0,1),"features":{"input":x,"parent/ratio":v}}
  import json
  restored=restore_features(json.loads(canonical(safe([row]))))[0]
  np.testing.assert_array_equal(restored["features"]["input"],x);self.assertEqual(restored["features"]["parent/ratio"],v)
  self.assertEqual(restored["stratum"],row["stratum"])
 def test_checkpoint_exclusive_atomic_save(self):
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/"source.json";obj={"a":[1,2,3]}
   save_atomic(path,obj);self.assertEqual(path.read_bytes(),canonical(obj))
   with self.assertRaises(FileExistsError):save_atomic(path,obj)
if __name__=="__main__":unittest.main()
