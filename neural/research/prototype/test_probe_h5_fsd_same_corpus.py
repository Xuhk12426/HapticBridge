"""Synthetic/metadata fixture checks only; no actual WAV or fit."""
import unittest
import numpy as np
import torch
from subband import Head
from train_expanded_curriculum import analyse
from probe_h5_fsd_same_corpus import trace,frame_support,match,permute,DIM
class H5Fixtures(unittest.TestCase):
 def test_real_head_shape_and_no_future(self):
  torch.set_num_threads(1);torch.manual_seed(4)
  head=Head(48,1,phase=True,signed=True,frequency_layout="ordered").eval()
  x=np.random.default_rng(4).normal(0,.01,(2,4096)).astype(np.float32)
  ids=[8,12];z=analyse(torch.from_numpy(x[None]))
  f,r=trace(head,z,ids);self.assertTrue(all(v.shape==(2,DIM) for v in f.values()));self.assertEqual(r.shape,(2,))
  y=x.copy();y[:,12*128-384+512:]*=3
  g,s=trace(head,analyse(torch.from_numpy(y[None])),ids)
  for k in f:np.testing.assert_allclose(f[k],g[k],atol=1e-8)
  np.testing.assert_allclose(r,s,atol=1e-8);self.assertFalse(head.out._forward_pre_hooks)
 def test_frame_anchor_and_zero_mask(self):
  x=np.ones((2,4096),np.float32)*.01;energy=np.ones(40)
  q=frame_support(x,960,1920,(0,4096),energy);self.assertTrue(q)
  for r in q:self.assertTrue(r["frame"]*128-384<1920 and r["frame"]*128-384+512>960)
  energy[q[0]["frame"]]=0
  self.assertEqual(len(frame_support(x,960,1920,(0,4096),energy)),len(q)-1)
 def test_both_roles_shared_uploader_folds_and_null(self):
  rows=[]
  for j in range(3):
   for role in ("speech","effects"):
    for i in range(2):
     ident=f"{j}/{role}";rows.append(dict(id=ident,uploader_group=str(j),fold=j,role=role,pair=str(j),stratum=(0,0,1,1),frame=i))
  labels={r["id"]:r["role"] for r in rows}
  self.assertEqual(len(match(rows,labels,True)),len(rows))
  q=permute(rows,labels,1)
  for j in range(3):self.assertEqual({q[f"{j}/{s}"] for s in ("speech","effects")},{"speech","effects"})
  rows=[r for r in rows if not (r["fold"]==1 and r["role"]=="speech")]
  self.assertTrue(all(r["fold"]!=1 for r in match(rows,labels,True)))
